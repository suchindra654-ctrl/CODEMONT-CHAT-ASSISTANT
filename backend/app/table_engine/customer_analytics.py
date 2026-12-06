from app.table_engine.query_executor import (
    get_table_mapping,
    quote_identifier
)


def get_top_customers(db, store_id: str, year: int = 2025, limit: int = 3):
    tables = get_table_mapping(db)

    required = ["customers", "orders", "order_items"]

    missing = [name for name in required if name not in tables]
    if missing:
        raise ValueError(f"Missing required tables: {missing}")

    customers = quote_identifier(tables["customers"])
    orders = quote_identifier(tables["orders"])
    items = quote_identifier(tables["order_items"])

    sql = f"""
        SELECT
            c.customer_id,
            c.full_name,
            c.home_city,
            c.loyalty_tier,
            ROUND(
                SUM(
                    oi.quantity
                    * oi.unit_price_inr
                    * (1.0 - oi.discount_pct / 100.0)
                ), 2
            ) AS total_spend
        FROM {customers} AS c
        INNER JOIN {orders} AS o
            ON c.customer_id = o.customer_id
        INNER JOIN {items} AS oi
            ON o.order_id = oi.order_id
        WHERE o.store_id = :store_id
          AND o.order_status = 'Delivered'
          AND o.order_date >= :start_date
          AND o.order_date < :end_date
        GROUP BY
            c.customer_id,
            c.full_name,
            c.home_city,
            c.loyalty_tier
        ORDER BY total_spend DESC
        LIMIT :limit
    """

    params = {
        "store_id": store_id,
        "start_date": f"{year}-01-01",
        "end_date": f"{year + 1}-01-01",
        "limit": limit
    }

    from app.table_engine.query_executor import execute_query

    result = execute_query(db, sql, params)

    return {
        "store_id": store_id,
        "year": year,
        "formula": (
            "SUM(quantity * unit_price_inr * "
            "(1 - discount_pct / 100))"
        ),
        "filters": [
            "Delivered orders only",
            f"Orders from {year}-01-01 to {year}-12-31",
            f"Store ID = {store_id}"
        ],
        "source_tables": [
            "customers",
            "orders",
            "order_items"
        ],
        "top_customers": result["rows"],
        "executed_sql": sql,
        "sql_parameters": params
    }