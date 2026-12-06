
import sqlite3
import time

from sqlalchemy import text, inspect
from sqlalchemy.exc import OperationalError

from app.table_engine.query_executor import (
    get_table_mapping,
    quote_identifier
)


MAX_RELATIONSHIP_DISCOVERY_SECONDS = 10
SQLITE_PROGRESS_STEPS = 1000


def discover_relationships(db):
    """Discover relationships within a bounded SQLite execution window."""

    if db.get_bind().dialect.name != "sqlite":
        return _discover_relationships(db)

    raw_connection = db.connection().connection.driver_connection
    deadline = time.monotonic() + MAX_RELATIONSHIP_DISCOVERY_SECONDS
    raw_connection.set_progress_handler(
        lambda: int(time.monotonic() >= deadline),
        SQLITE_PROGRESS_STEPS
    )

    try:
        return _discover_relationships(db)
    except (sqlite3.OperationalError, OperationalError) as exc:
        error_message = str(getattr(exc, "orig", exc)).lower()
        if "interrupted" in error_message:
            raise ValueError(
                "Relationship discovery exceeded the execution time limit."
            ) from exc
        raise
    finally:
        raw_connection.set_progress_handler(None, 0)


def _discover_relationships(db):
    """
    Discover possible relationships between uploaded tables.

    Uses matching column names, uniqueness and actual value overlap.
    Results are candidates, not guaranteed foreign keys.
    """

    inspector = inspect(db.get_bind())
    table_mapping = get_table_mapping(db)

    table_columns = {}

    # Discover columns dynamically.
    for logical_name, physical_name in table_mapping.items():
        if not inspector.has_table(physical_name):
            continue

        columns = inspector.get_columns(physical_name)

        table_columns[logical_name] = {
            column["name"].lower(): column["name"]
            for column in columns
        }

    candidates = []
    table_names = list(table_columns.keys())

    # Compare matching columns across tables.
    for i, first_table in enumerate(table_names):
        for second_table in table_names[i + 1:]:

            first_columns = table_columns[first_table]
            second_columns = table_columns[second_table]

            common_columns = (
                set(first_columns.keys())
                & set(second_columns.keys())
            )

            for common_column in common_columns:

                first_col = first_columns[common_column]
                second_col = second_columns[common_column]

                first_physical = table_mapping[first_table]
                second_physical = table_mapping[second_table]

                t1 = quote_identifier(first_physical)
                t2 = quote_identifier(second_physical)

                c1 = quote_identifier(first_col)
                c2 = quote_identifier(second_col)

                sql = f"""
                    SELECT
                        (SELECT COUNT(DISTINCT {c1})
                         FROM {t1}
                         WHERE {c1} IS NOT NULL)
                            AS first_distinct,

                        (SELECT COUNT({c1})
                         FROM {t1}
                         WHERE {c1} IS NOT NULL)
                            AS first_non_null,

                        (SELECT COUNT(DISTINCT {c2})
                         FROM {t2}
                         WHERE {c2} IS NOT NULL)
                            AS second_distinct,

                        (SELECT COUNT({c2})
                         FROM {t2}
                         WHERE {c2} IS NOT NULL)
                            AS second_non_null,

                        (SELECT COUNT(DISTINCT a.{c1})
                         FROM {t1} AS a
                         INNER JOIN {t2} AS b
                         ON a.{c1} = b.{c2})
                            AS matched_values
                """

                result = db.execute(text(sql)).mappings().one()

                first_distinct = result["first_distinct"]
                first_non_null = result["first_non_null"]
                second_distinct = result["second_distinct"]
                second_non_null = result["second_non_null"]
                matched = result["matched_values"]

                if not first_non_null or not second_non_null:
                    continue

                if not matched or not first_distinct or not second_distinct:
                    continue

                first_overlap = matched / first_distinct
                second_overlap = matched / second_distinct

                first_unique = first_distinct == first_non_null
                second_unique = second_distinct == second_non_null

                relationship = {
                    "first_table": first_table,
                    "second_table": second_table,
                    "first_column": first_col,
                    "second_column": second_col,
                    "matched_distinct_values": matched,
                    "first_overlap": round(first_overlap, 4),
                    "second_overlap": round(second_overlap, 4),
                    "first_column_unique": first_unique,
                    "second_column_unique": second_unique,
                    "likely_parent": None,
                    "likely_child": None
                }

                # Infer likely parent and child.
                if first_unique and not second_unique:
                    relationship["likely_parent"] = first_table
                    relationship["likely_child"] = second_table
                    relationship["confidence"] = round(
                        second_overlap, 4
                    )

                elif second_unique and not first_unique:
                    relationship["likely_parent"] = second_table
                    relationship["likely_child"] = first_table
                    relationship["confidence"] = round(
                        first_overlap, 4
                    )

                elif first_unique and second_unique:

                    if second_overlap >= 0.98 and first_overlap < 0.98:
                        relationship["likely_parent"] = first_table
                        relationship["likely_child"] = second_table
                        relationship["confidence"] = round(
                            second_overlap, 4
                        )

                    elif first_overlap >= 0.98 and second_overlap < 0.98:
                        relationship["likely_parent"] = second_table
                        relationship["likely_child"] = first_table
                        relationship["confidence"] = round(
                            first_overlap, 4
                        )

                    else:
                        relationship["confidence"] = round(
                            min(first_overlap, second_overlap), 4
                        )
                        relationship["note"] = (
                            "Both columns are unique; direction cannot "
                            "be established from value overlap alone."
                        )

                else:
                    relationship["confidence"] = round(
                        min(first_overlap, second_overlap), 4
                    )
                    relationship["note"] = (
                        "Neither column is unique; relationship "
                        "direction is uncertain."
                    )

                candidates.append(relationship)

    candidates.sort(
        key=lambda item: item["confidence"],
        reverse=True
    )

    return {
        "tables_inspected": len(table_columns),
        "candidate_count": len(candidates),
        "relationships": candidates
    }
