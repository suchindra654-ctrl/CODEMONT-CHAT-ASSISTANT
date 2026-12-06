
from app.table_engine.query_executor import (
    get_table_mapping,
    quote_identifier,
    execute_query
)


def get_return_analytics(db):
    tables = get_table_mapping(db)

    required = ["returns", "order_items", "products"]

    missing = [name for name in required if name not in tables]
    if missing:
        raise ValueError(f"Missing required tables: {missing}")

    returns = quote_identifier(tables["returns"])
    items = quote_identifier(tables["order_items"])
    products = quote_identifier(tables["products"])

    product_sql = f"""
        SELECT
            p.product_id,
            p.product_name,
            p.category,
            COUNT(r.return_id) AS return_count,
            ROUND(SUM(r.refund_amount_inr), 2) AS total_refund_inr
        FROM {returns} AS r
        INNER JOIN {items} AS oi
            ON r.order_item_id = oi.order_item_id
        INNER JOIN {products} AS p
            ON oi.product_id = p.product_id
        GROUP BY
            p.product_id,
            p.product_name,
            p.category
        ORDER BY return_count DESC, total_refund_inr DESC
        LIMIT 1
    """

    reason_sql = f"""
        SELECT
            return_reason,
            COUNT(*) AS return_count
        FROM {returns}
        GROUP BY return_reason
        ORDER BY return_count DESC
        LIMIT 1
    """

    most_returned_product = execute_query(db, product_sql)
    most_common_reason = execute_query(db, reason_sql)

    return {
        "most_returned_product": (
            most_returned_product["rows"][0]
            if most_returned_product["rows"] else None
        ),
        "most_common_return_reason": (
            most_common_reason["rows"][0]
            if most_common_reason["rows"] else None
        ),
        "source_tables": [
            "returns",
            "order_items",
            "products"
        ],
        "executed_sql": {
            "product_query": product_sql,
            "reason_query": reason_sql
        }
    }
