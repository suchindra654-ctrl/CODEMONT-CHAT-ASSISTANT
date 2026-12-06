
import re
import sqlite3
import time

import sqlglot
from sqlglot import exp

from sqlalchemy import text
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.database.models import UploadedFile
from app.database.connection import engine


MAX_ROWS = 2000
MAX_QUERY_SECONDS = 5
SQLITE_PROGRESS_STEPS = 1000

FORBIDDEN_EXPRESSIONS = (
    exp.Insert,
    exp.Update,
    exp.Delete,
    exp.Drop,
    exp.Alter,
    exp.Create,
    exp.Command,
    exp.Transaction,
)


def get_table_mapping(db: Session):
    """
    Return logical table names mapped to their physical uploaded tables.

    If the same filename was uploaded multiple times, use the latest upload.
    """

    files = (
        db.query(UploadedFile)
        .filter_by(status="completed")
        .order_by(UploadedFile.uploaded_at.desc(), UploadedFile.id.desc())
        .all()
    )

    mapping = {}

    for file in files:
        logical_name = file.original_filename.rsplit(".", 1)[0].lower()

        # The first occurrence is the latest upload.
        mapping.setdefault(logical_name, file.table_name)

    return mapping


def quote_identifier(identifier: str):
    """Safely quote a SQL identifier."""

    if not isinstance(identifier, str) or not re.fullmatch(
        r"[a-zA-Z_][a-zA-Z0-9_]*",
        identifier
    ):
        raise ValueError("Invalid SQL identifier.")

    return engine.dialect.identifier_preparer.quote(identifier)



def _parse_and_validate(db: Session, sql: str):
    """Parse SQL, validate uploaded tables and resolve logical names."""

    if not sql or not sql.strip():
        raise ValueError("SQL query cannot be empty.")

    try:
        statements = sqlglot.parse(sql, read="sqlite")
    except Exception:
        raise ValueError("Invalid SQL syntax.")

    if len(statements) != 1 or statements[0] is None:
        raise ValueError("Only one SQL statement is permitted.")

    tree = statements[0]

    if not isinstance(tree, (exp.Select, exp.Union)):
        raise ValueError("Only SELECT queries are permitted.")

    for node in tree.walk():
        if isinstance(node, FORBIDDEN_EXPRESSIONS):
            raise ValueError("Unsafe SQL operation detected.")

        if (
            isinstance(node, exp.Func)
            and node.name.lower() in {"load_extension", "readfile", "writefile"}
        ):
            raise ValueError("Unsafe SQL function detected.")

    # Identify CTE names.
    cte_names = {
        cte.alias_or_name.lower()
        for cte in tree.find_all(exp.CTE)
    }

    table_mapping = get_table_mapping(db)

    # Logical name -> physical SQLite table name.
    logical_mapping = {
        logical.lower(): physical
        for logical, physical in table_mapping.items()
    }

    # Also permit direct physical table references.
    physical_mapping = {
        physical.lower(): physical
        for physical in table_mapping.values()
    }

    allowed_mapping = {
        **logical_mapping,
        **physical_mapping
    }

    referenced_tables = set()

    for table in tree.find_all(exp.Table):

        table_name = table.name.lower()

        # Reject schema-qualified and cross-database references.
        if table.db or table.catalog:
            raise ValueError(
                "Schema-qualified or cross-database table references "
                "are not permitted."
            )

        # CTE references are not uploaded database tables.
        if table_name in cte_names:
            continue

        if table_name not in allowed_mapping:
            raise ValueError(
                f"Query references a table that was not uploaded: "
                f"{table_name}"
            )

        referenced_tables.add(table_name)

        # Replace logical table names with actual SQLite table names.
        physical_name = allowed_mapping[table_name]

        table.set(
            "this",
            exp.to_identifier(physical_name)
        )

    if not referenced_tables:
        raise ValueError(
            "Query must reference an uploaded table."
        )

    # Fetch one sentinel row so the executor can report truncation.
    limit_node = tree.args.get("limit")
    sql_row_cap = MAX_ROWS + 1

    if limit_node is None:
        tree = tree.limit(sql_row_cap)
    else:
        try:
            limit_expression = limit_node.expression

            if not isinstance(limit_expression, exp.Literal):
                raise ValueError

            if not limit_expression.is_number:
                raise ValueError

            requested_limit = int(limit_expression.this)

            if requested_limit < 0:
                raise ValueError

        except (AttributeError, TypeError, ValueError):
            raise ValueError(
                "LIMIT must be a non-negative numeric literal."
            )

        if requested_limit > sql_row_cap:
            limit_node.set(
                "expression",
                exp.Literal.number(sql_row_cap)
            )

    return tree



def validate_read_query(db: Session, sql: str):
    """
    Validate a query independently before execution.

    Supports SELECT, UNION and CTE queries.
    """

    return _parse_and_validate(db, sql)


def sqlite_read_only_authorizer(
    action,
    arg1,
    arg2,
    database_name,
    trigger_name
):
    """
    SQLite authorizer that permits read-only operations.
    """

    allowed_actions = {
        sqlite3.SQLITE_SELECT,
        sqlite3.SQLITE_READ,
        sqlite3.SQLITE_FUNCTION,
    }

    if hasattr(sqlite3, "SQLITE_RECURSIVE"):
        allowed_actions.add(sqlite3.SQLITE_RECURSIVE)

    if action not in allowed_actions:
        return sqlite3.SQLITE_DENY

    if action == sqlite3.SQLITE_FUNCTION:
        function_name = (arg2 or "").lower()

        blocked_functions = {
            "load_extension",
            "readfile",
            "writefile",
        }

        if function_name in blocked_functions:
            return sqlite3.SQLITE_DENY

    return sqlite3.SQLITE_OK


def execute_query(db: Session, sql: str, params=None):
    """
    Execute a validated read-only SQL query.

    Security:
    - One SELECT/UNION statement only
    - Uploaded-table allowlist
    - CTE support
    - SQL-level result limit
    - SQLite query_only mode
    - SQLite authorizer
    - Maximum 2,000 returned rows
    """

    # 1. Validate and normalize the SQL.
    validated_tree = validate_read_query(db, sql)

    safe_sql = validated_tree.sql(dialect="sqlite")

    # 2. This executor currently supports SQLite only.
    if db.get_bind().dialect.name != "sqlite":
        raise RuntimeError(
            "Read-only query execution is currently configured for SQLite only."
        )

    # 3. Get the underlying SQLite connection.
    connection = db.connection()
    raw_connection = connection.connection.driver_connection

    authorizer_enabled = False
    progress_handler_enabled = False
    query_only_changed = False

    try:
        # 4. Preserve the existing query_only setting.
        previous_query_only = raw_connection.execute(
            "PRAGMA query_only"
        ).fetchone()[0]

        if not previous_query_only:
            raw_connection.execute("PRAGMA query_only = ON")
            query_only_changed = True

        # Bound CPU time as well as returned rows. SQLite invokes the
        # progress handler periodically while running virtual-machine steps.
        deadline = time.monotonic() + MAX_QUERY_SECONDS
        raw_connection.set_progress_handler(
            lambda: int(time.monotonic() >= deadline),
            SQLITE_PROGRESS_STEPS
        )
        progress_handler_enabled = True

        # 6. Enable SQLite read-only authorizer.
        raw_connection.set_authorizer(
            sqlite_read_only_authorizer
        )
        authorizer_enabled = True

        # 7. Execute the normalized and validated query.
        result = connection.execute(
            text(safe_sql),
            params or {}
        )

        columns = list(result.keys())

        # Fetch one extra row to detect truncation.
        fetched_rows = result.fetchmany(MAX_ROWS + 1)

        truncated = len(fetched_rows) > MAX_ROWS
        fetched_rows = fetched_rows[:MAX_ROWS]

        rows = [
            dict(zip(columns, row))
            for row in fetched_rows
        ]

        return {
            "columns": columns,
            "rows": rows,
            "row_count": len(rows),
            "truncated": truncated,
            "max_rows": MAX_ROWS,
        }

    except (sqlite3.OperationalError, OperationalError) as exc:
        error_message = str(getattr(exc, "orig", exc)).lower()
        if "interrupted" in error_message:
            raise ValueError(
                "Query exceeded the execution time limit."
            ) from exc
        raise

    finally:
        # Always remove the authorizer before restoring connection settings.
        if authorizer_enabled:
            raw_connection.set_authorizer(None)

        if progress_handler_enabled:
            raw_connection.set_progress_handler(None, 0)

        if query_only_changed:
            raw_connection.execute("PRAGMA query_only = OFF")
