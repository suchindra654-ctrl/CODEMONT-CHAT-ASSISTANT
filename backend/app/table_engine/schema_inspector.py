
from sqlalchemy import inspect

from app.database.models import UploadedFile
from app.table_engine.query_executor import get_table_mapping
from app.table_engine.relationship_discovery import discover_relationships


def inspect_database(db):
    """
    Dynamically inspect uploaded database tables and discover
    possible relationships without predefined table names.
    """

    inspector = inspect(db.get_bind())

    # Get uploaded logical table names and physical SQL table names
    table_mapping = get_table_mapping(db)

    schemas = {}

    for logical_name, actual_name in table_mapping.items():

        if not inspector.has_table(actual_name):
            continue

        columns = inspector.get_columns(actual_name)

        primary_keys = inspector.get_pk_constraint(actual_name)

        schemas[logical_name] = {
            "sql_table_name": actual_name,
            "columns": [
                {
                    "name": column["name"],
                    "type": str(column["type"]),
                    "nullable": column["nullable"]
                }
                for column in columns
            ],
            "primary_keys": primary_keys.get(
                "constrained_columns", []
            ) or []
        }

    # Discover relationships dynamically
    discovery_result = discover_relationships(db)

    relationships = []

    for candidate in discovery_result.get("relationships", []):

        first_table = candidate["first_table"]
        second_table = candidate["second_table"]

        likely_parent = candidate.get("likely_parent")
        likely_child = candidate.get("likely_child")

        # Preserve the original relationship evidence
        relationship = dict(candidate)

        if likely_parent and likely_child:

            if likely_parent == first_table:
                parent_key = candidate["first_column"]
                child_key = candidate["second_column"]
            else:
                parent_key = candidate["second_column"]
                child_key = candidate["first_column"]

            relationship.update({
                "parent": likely_parent,
                "child": likely_child,
                "parent_key": parent_key,
                "child_key": child_key,
                "parent_sql_table": table_mapping.get(likely_parent),
                "child_sql_table": table_mapping.get(likely_child),
                "relationship": "one-to-many",
                "direction_confirmed": True
            })

        else:
            relationship.update({
                "parent": None,
                "child": None,
                "parent_key": None,
                "child_key": None,
                "relationship": "uncertain",
                "direction_confirmed": False
            })

        relationships.append(relationship)

    return {
        "tables": schemas,
        "relationships": relationships,
        "relationship_discovery": {
            "tables_inspected": discovery_result.get(
                "tables_inspected", 0
            ),
            "candidate_count": discovery_result.get(
                "candidate_count", 0
            )
        }
    }
