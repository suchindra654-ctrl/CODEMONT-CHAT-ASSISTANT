
from sqlalchemy import text

from app.table_engine.relationship_discovery import discover_relationships
from app.table_engine.query_executor import (
    get_table_mapping,
    quote_identifier,
)


MIN_RELATIONSHIP_CONFIDENCE = 0.98


def validate_database(db):
    """
    Dynamically validate discovered parent-child relationships.

    Checks:
    - Null parent keys
    - Duplicate parent keys
    - Null child keys
    - Orphan foreign keys

    Uses SQL aggregation instead of loading complete tables into Pandas.
    """

    table_mapping = get_table_mapping(db)

    discovery = discover_relationships(db)

    results = []
    skipped_relationships = []

    for relation in discovery.get("relationships", []):

        parent = relation.get("likely_parent")
        child = relation.get("likely_child")

        confidence = relation.get("confidence", 0)

        # Skip relationships whose direction is uncertain
        if not parent or not child:
            skipped_relationships.append({
                "first_table": relation.get("first_table"),
                "second_table": relation.get("second_table"),
                "reason": "Parent-child direction is uncertain."
            })
            continue

        # Skip low-confidence relationship candidates
        if confidence < MIN_RELATIONSHIP_CONFIDENCE:
            skipped_relationships.append({
                "parent": parent,
                "child": child,
                "confidence": confidence,
                "reason": "Relationship confidence is below threshold."
            })
            continue

        parent_table = table_mapping.get(parent)
        child_table = table_mapping.get(child)

        if not parent_table or not child_table:
            skipped_relationships.append({
                "parent": parent,
                "child": child,
                "reason": "Uploaded table mapping is unavailable."
            })
            continue

        if parent == relation.get("first_table"):
            parent_key = relation["first_column"]
            child_key = relation["second_column"]
        else:
            parent_key = relation["second_column"]
            child_key = relation["first_column"]

        # Quote identifiers to prevent SQL identifier injection
        p_table = quote_identifier(parent_table)
        c_table = quote_identifier(child_table)
        p_key = quote_identifier(parent_key)
        c_key = quote_identifier(child_key)

        # Validate that the discovered columns still exist
        from sqlalchemy import inspect

        inspector = inspect(db.get_bind())

        if not inspector.has_table(parent_table):
            continue

        if not inspector.has_table(child_table):
            continue

        parent_columns = {
            column["name"]
            for column in inspector.get_columns(parent_table)
        }

        child_columns = {
            column["name"]
            for column in inspector.get_columns(child_table)
        }

        if parent_key not in parent_columns or child_key not in child_columns:
            skipped_relationships.append({
                "parent": parent,
                "child": child,
                "reason": "Relationship columns no longer exist."
            })
            continue

        # Execute validation using SQL aggregation
        validation_sql = text(f"""
            SELECT
                (
                    SELECT COUNT(*)
                    FROM {p_table}
                    WHERE {p_key} IS NULL
                ) AS parent_nulls,

                (
                    SELECT COUNT(*) - COUNT(DISTINCT {p_key})
                    FROM {p_table}
                    WHERE {p_key} IS NOT NULL
                ) AS parent_duplicates,

                (
                    SELECT COUNT(*)
                    FROM {c_table}
                    WHERE {c_key} IS NULL
                ) AS child_nulls,

                (
                    SELECT COUNT(*)
                    FROM {c_table} AS child
                    WHERE child.{c_key} IS NOT NULL
                    AND NOT EXISTS (
                        SELECT 1
                        FROM {p_table} AS parent
                        WHERE parent.{p_key} = child.{c_key}
                    )
                ) AS orphan_foreign_keys
        """)

        counts = db.execute(validation_sql).mappings().one()

        parent_nulls = int(counts["parent_nulls"])
        parent_duplicates = int(counts["parent_duplicates"])
        child_nulls = int(counts["child_nulls"])
        orphan_count = int(counts["orphan_foreign_keys"])

        valid = (
            parent_nulls == 0
            and parent_duplicates == 0
            and orphan_count == 0
        )

        results.append({
            "relationship": f"{parent} -> {child}",
            "parent_key": parent_key,
            "child_key": child_key,
            "confidence": confidence,
            "parent_nulls": parent_nulls,
            "parent_duplicates": parent_duplicates,
            "child_nulls": child_nulls,
            "orphan_foreign_keys": orphan_count,
            "valid": valid
        })

    return {
        "total_relationships_checked": len(results),
        "valid_relationships": sum(
            1 for result in results if result["valid"]
        ),
        "invalid_relationships": sum(
            1 for result in results if not result["valid"]
        ),
        "skipped_relationships": skipped_relationships,
        "results": results
    }
