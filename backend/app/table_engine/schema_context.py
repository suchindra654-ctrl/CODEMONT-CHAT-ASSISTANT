
from sqlalchemy import inspect

from app.table_engine.query_executor import get_table_mapping


def get_database_schema(db):
    """
    Discover uploaded database tables and their columns dynamically.
    """

    inspector = inspect(db.get_bind())
    table_mapping = get_table_mapping(db)

    schema = []

    for logical_name, physical_name in table_mapping.items():

        if not inspector.has_table(physical_name):
            continue

        columns = inspector.get_columns(physical_name)

        column_details = []

        for column in columns:
            column_details.append({
                "name": column["name"],
                "type": str(column["type"]),
                "nullable": column.get("nullable", True)
            })

        primary_keys = inspector.get_pk_constraint(
            physical_name
        ).get("constrained_columns", [])

        schema.append({
            "table_name": logical_name,
            "database_table_name": physical_name,
            "columns": column_details,
            "primary_keys": primary_keys
        })

    return schema

from app.table_engine.relationship_discovery import (
    discover_relationships
)


def get_relationship_context(db):
    """
    Return high-confidence inferred relationships
    in a format suitable for the Gemini SQL prompt.
    """

    discovery = discover_relationships(db)

    verified_candidates = []

    for relationship in discovery["relationships"]:

        parent = relationship.get("likely_parent")
        child = relationship.get("likely_child")
        confidence = relationship.get("confidence", 0)

        if (
            parent
            and child
            and confidence >= 0.98
        ):
            verified_candidates.append({
                "parent_table": parent,
                "parent_column": relationship["first_column"]
                    if parent == relationship["first_table"]
                    else relationship["second_column"],
                "child_table": child,
                "child_column": relationship["second_column"]
                    if child == relationship["second_table"]
                    else relationship["first_column"],
                "confidence": confidence
            })

    return verified_candidates
