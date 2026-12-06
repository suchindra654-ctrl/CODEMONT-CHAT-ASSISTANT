
import sqlglot
from sqlglot import exp


MAX_ROWS = 2000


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


def validate_sql(sql: str, allowed_tables: set):
    """
    Validate a read-only SQL query against an uploaded-table allowlist.

    Supports:
    - SELECT
    - UNION
    - Common Table Expressions (CTEs)
    - Joins and subqueries

    Rejects:
    - Multiple statements
    - Write operations
    - Unauthorized tables
    - Schema-qualified references
    - Invalid or excessive LIMIT values
    """

    if not sql or not sql.strip():
        raise ValueError("SQL query is empty.")

    try:
        statements = sqlglot.parse(sql, read="sqlite")
    except Exception:
        raise ValueError("Invalid SQL syntax.")

    if len(statements) != 1 or statements[0] is None:
        raise ValueError("Only one SQL statement is permitted.")

    tree = statements[0]

    if not isinstance(tree, (exp.Select, exp.Union)):
        raise ValueError("Only SELECT queries are permitted.")

    # Reject write and administrative operations.
    for node in tree.walk():
        if isinstance(node, FORBIDDEN_EXPRESSIONS):
            raise ValueError("Unsafe SQL operation detected.")

    # Identify CTE names.
    cte_names = {
        cte.alias_or_name.lower()
        for cte in tree.find_all(exp.CTE)
    }

    allowed = {
        str(name).lower()
        for name in allowed_tables
    }

    referenced_tables = set()

    for table in tree.find_all(exp.Table):

        table_name = table.name.lower()

        # Reject schema-qualified and cross-database references.
        if table.db or table.catalog:
            raise ValueError(
                "Schema-qualified or cross-database references "
                "are not permitted."
            )

        # CTE names are not physical uploaded tables.
        if table_name in cte_names:
            continue

        referenced_tables.add(table_name)

    if not referenced_tables:
        raise ValueError(
            "Query must reference an uploaded table."
        )

    unauthorized_tables = referenced_tables - allowed

    if unauthorized_tables:
        raise ValueError(
            "Query references unauthorized tables: "
            f"{sorted(unauthorized_tables)}"
        )

    # Enforce a maximum result limit.
    limit_node = tree.args.get("limit")

    if limit_node is None:
        tree = tree.limit(MAX_ROWS)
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

        if requested_limit > MAX_ROWS:
            limit_node.set(
                "expression",
                exp.Literal.number(MAX_ROWS)
            )

    return tree.sql(dialect="sqlite")
