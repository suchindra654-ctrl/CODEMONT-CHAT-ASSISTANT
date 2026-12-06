
import json

from app.core.gemini_client import generate_gemini_response
from app.table_engine.schema_context import (
    get_database_schema,
    get_relationship_context
)



def get_business_rules(schema):
    """
    Apply VoltKart-specific rules only when the expected
    table and column structure is detected.
    """

    schema_columns = {
        table.get("table_name", "").lower(): {
            column.get("name", "").lower()
            for column in table.get("columns", [])
        }
        for table in schema
    }

    required_columns = {
        "customers": {"customer_id"},
        "products": {"product_id", "list_price_inr"},
        "orders": {
            "order_id",
            "customer_id",
            "store_id",
            "order_status"
        },
        "order_items": {
            "order_item_id",
            "order_id",
            "product_id",
            "quantity",
            "unit_price_inr",
            "discount_pct"
        },
        "stores": {"store_id"},
        "returns": {"return_id", "order_item_id"}
    }

    # Verify that every required table and column exists.
    for table_name, columns in required_columns.items():

        available_columns = schema_columns.get(table_name)

        if available_columns is None:
            return ""

        if not columns.issubset(available_columns):
            return ""

    return """
VOLTkart DATASET BUSINESS RULES:

1. Revenue formula:

   SUM(
       order_items.quantity
       * order_items.unit_price_inr
       * (1 - order_items.discount_pct / 100.0)
   )

2. Include only orders where:

   orders.order_status = 'Delivered'

3. Use order_items.unit_price_inr for revenue.
   Do not use products.list_price_inr as the transaction price.

4. Apply the delivered-order condition to revenue,
   sales and revenue-ranking calculations.

5. Use discovered relationships for JOIN conditions.

6. These rules apply only to datasets matching the
   expected VoltKart table and column structure.
"""



def generate_sql(db, question: str):

    # 1. Read database schema dynamically.
    schema = get_database_schema(db)

    if not schema:
        raise ValueError("No uploaded database tables found.")

    # 2. Discover relationships dynamically.
    relationships = get_relationship_context(db)

    schema_text = json.dumps(
        schema,
        indent=2
    )

    relationship_text = json.dumps(
        relationships,
        indent=2
    )

    # 3. Get optional business rules.
    business_rules = get_business_rules(schema)

    # 4. Build Gemini prompt.
    prompt = f"""
You are an expert Text-to-SQL assistant.

Your task is to convert the user's natural-language question
into a valid SQLite SELECT query.

DATABASE SCHEMA:
{schema_text}

DISCOVERED TABLE RELATIONSHIPS:
{relationship_text}

OPTIONAL BUSINESS RULES:
{business_rules if business_rules else "No additional business rules supplied. Do not invent business logic."}

USER QUESTION:
{question}

STRICT RULES:

DATABASE RULES:

1. Use only tables and columns present in the supplied schema.
2. Use the actual database_table_name values in SQL.
3. Use logical table names only for understanding the schema.
4. Generate SQLite-compatible SQL.
5. Generate only SELECT queries.
6. Never generate INSERT, UPDATE, DELETE, DROP, ALTER,
   CREATE, ATTACH, DETACH or PRAGMA statements.
7. Never invent tables, columns or database values.

RELATIONSHIP RULES:

8. Use supplied discovered relationships for JOIN conditions.
9. Join tables only when a relationship is provided.
10. Use the exact parent_column and child_column
    specified in relationship metadata.
11. Do not create joins based only on similar-looking names.
12. If a required relationship is missing, do not guess.
13. Build multi-table queries by following one or more supplied
    relationship edges; a valid path may contain several joins.
14. Use the exact join columns and table names from the supplied
    schema and relationship metadata. Do not skip an intermediate
    table in a multi-hop relationship.
15. Before writing SQL, identify every requested entity, attribute,
    filter, date range and metric. Include all requested output
    attributes in the SELECT clause; if the schema cannot provide
    one, mark the question unanswerable instead of omitting it.
16. For exact identifiers named in the question (such as an order ID),
    filter using that exact identifier before inferring related rows.

AGGREGATION RULES:

17. For highest, lowest, top, bottom or ranking questions,
    include both the entity name and calculated metric
    in the SELECT clause.
18. For SUM, COUNT, AVG, MIN or MAX questions,
    return the calculated value in the SELECT clause.
19. Use meaningful aliases for calculated columns.
20. Use GROUP BY correctly when aggregation is required.
21. When joining several one-to-many tables, avoid fan-out: aggregate
    at the requested entity grain before combining independent
    aggregates, or use a distinct key at the correct grain.
22. Do not return only an entity name when the user asks
    for a ranking or aggregated result.

QUERY ACCURACY:

23. Apply date filters only when supported by available columns.
24. Do not assume a date column exists if it is absent.
25. Follow explicitly supplied business rules when applicable.
26. Never invent business rules.
27. If a question cannot be answered using available
    schema and relationships, mark it as unanswerable.
28. Keep the query focused on the user's question.
29. Add a reasonable LIMIT for queries returning multiple rows.
30. Do not use SELECT * unless absolutely necessary.

CHART AND VISUALIZATION SUPPORT:

26. When the user requests a chart, return the grouped or
    aggregated data needed to construct that chart.

27. Include a category/date column and a numeric metric
    column where appropriate.

28. Ensure the SQL returns meaningful aliases for both columns.

29. Do not calculate chart values outside SQL.

30. Apply the same business rules to chart queries as to
    ordinary analytical queries.

OUTPUT RULES:

31. Return only valid JSON.
32. Do not use Markdown code fences.
33. The tables_used list must contain actual physical
    database table names.
34. Set answerable to true only when the query can be
    supported by the available schema and relationships.

RESPONSE FORMAT:

{{
    "sql": "SELECT ...",
    "explanation": "Brief explanation of the query",
    "tables_used": ["physical_table1", "physical_table2"],
    "answerable": true,
    "reason": null
}}

If the question cannot be answered, use:

{{
    "sql": null,
    "explanation": null,
    "tables_used": [],
    "answerable": false,
    "reason": "Explain what information is missing"
}}
"""

    # 5. Generate SQL using Gemini.
    response = generate_gemini_response(prompt)

    # 6. Parse Gemini JSON response.
    try:

        cleaned_response = response.strip()

        if cleaned_response.startswith("```"):

            cleaned_response = cleaned_response.replace(
                "```json", "", 1
            ).replace("```", "").strip()

        result = json.loads(cleaned_response)

    except json.JSONDecodeError:

        raise ValueError(
            "Gemini returned an invalid JSON response."
        )

    # 7. Validate response structure.
    if not isinstance(result, dict):

        raise ValueError(
            "Invalid SQL generation response."
        )

    if not isinstance(result.get("answerable"), bool):

        raise ValueError(
            "Gemini returned an invalid answerable value."
        )

    if not result["answerable"]:
        return result

    if (
        not isinstance(result.get("sql"), str)
        or not result["sql"].strip()
    ):

        raise ValueError(
            "Gemini did not generate SQL."
        )

    if not isinstance(result.get("tables_used"), list):

        raise ValueError(
            "Gemini returned an invalid tables_used value."
        )

    return result
