
from app.table_engine.query_executor import (
    get_table_mapping,
    quote_identifier,
    execute_query
)


def get_refunds_by_region(db):
    tables = get_table_mapping(db)

    required = ["returns", "order_items", "orders", "stores"]
    missing = [name for name in required if name not in tables]

    if missing:
        raise ValueError(f"Missing required tables: {missing}")

    returns = quote_identifier(tables["returns"])
    items = quote_identifier(tables["order_items"])
    orders = quote_identifier(tables["orders"])
    stores = quote_identifier(tables["stores"])

    sql = f"""
        SELECT
            s.region,
            COUNT(r.return_id) AS total_returns,
            ROUND(SUM(r.refund_amount_inr), 2) AS total_refund_inr
        FROM {returns} AS r
        INNER JOIN {items} AS oi
            ON r.order_item_id = oi.order_item_id
        INNER JOIN {orders} AS o
            ON oi.order_id = o.order_id
        INNER JOIN {stores} AS s
            ON o.store_id = s.store_id
        GROUP BY s.region
        ORDER BY total_refund_inr DESC
    """

    result = execute_query(db, sql)

    return {
        "metric": "Total refunds by region",
        "formula": "SUM(returns.refund_amount_inr)",
        "results": result["rows"],
        "source_tables": [
            "returns",
            "order_items",
            "orders",
            "stores"
        ],
        "executed_sql": sql
    }
