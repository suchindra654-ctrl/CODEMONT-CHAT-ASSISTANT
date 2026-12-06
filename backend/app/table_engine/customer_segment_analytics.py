
from app.table_engine.query_executor import (
    get_table_mapping,
    quote_identifier,
    execute_query
)


def get_bengaluru_platinum_laptop_buyers(db):
    tables = get_table_mapping(db)

    required = [
        "customers",
        "orders",
        "order_items",
        "products"
    ]

    missing = [name for name in required if name not in tables]

    if missing:
        raise ValueError(f"Missing required tables: {missing}")

    customers = quote_identifier(tables["customers"])
    orders = quote_identifier(tables["orders"])
    items = quote_identifier(tables["order_items"])
    products = quote_identifier(tables["products"])

    sql = f"""
        SELECT DISTINCT
            c.customer_id,
            c.full_name,
            c.home_city,
            c.loyalty_tier
        FROM {customers} AS c
        INNER JOIN {orders} AS o
            ON c.customer_id = o.customer_id
        INNER JOIN {items} AS oi
            ON o.order_id = oi.order_id
        INNER JOIN {products} AS p
            ON oi.product_id = p.product_id
        WHERE LOWER(TRIM(c.loyalty_tier)) = 'platinum'
          AND LOWER(TRIM(c.home_city)) = 'bengaluru'
          AND LOWER(TRIM(p.category)) IN ('laptop', 'laptops')
          AND o.order_status = 'Delivered'
          AND o.order_date >= :start_date
          AND o.order_date < :end_date
        ORDER BY c.full_name
    """

    params = {
        "start_date": "2026-01-01",
        "end_date": "2026-04-01"
    }

    result = execute_query(db, sql, params)

    return {
        "period": "Q1 2026",
        "criteria": {
            "loyalty_tier": "Platinum",
            "home_city": "Bengaluru",
            "product_category": "Laptop",
            "order_status": "Delivered"
        },
        "total_customers": len(result["rows"]),
        "customers": result["rows"],
        "source_tables": [
            "customers",
            "orders",
            "order_items",
            "products"
        ],
        "executed_sql": sql,
        "sql_parameters": params
    }
