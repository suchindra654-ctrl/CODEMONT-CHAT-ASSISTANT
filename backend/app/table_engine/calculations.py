
from sqlalchemy.orm import Session

from app.table_engine.query_executor import (
    get_table_mapping,
    quote_identifier,
    execute_query
)


def calculate_store_revenue(db: Session, year: int = 2025):

    tables = get_table_mapping(db)

    required_tables = ["orders", "order_items", "stores"]

    missing = [name for name in required_tables if name not in tables]

    if missing:
        raise ValueError(
            f"Required uploaded tables are missing: {missing}"
        )

    orders = quote_identifier(tables["orders"])
    items = quote_identifier(tables["order_items"])
    stores = quote_identifier(tables["stores"])

    # Only validated table names are interpolated.
    # Year is passed as a bound parameter.

    sql = f"""
        SELECT
            s.store_id,
            s.store_name,
            s.store_manager,

            ROUND(
                SUM(
                    oi.quantity
                    * oi.unit_price_inr
                    * (1.0 - oi.discount_pct / 100.0)
                ),
                2
            ) AS total_revenue

        FROM {orders} AS o

        INNER JOIN {items} AS oi
            ON o.order_id = oi.order_id

        INNER JOIN {stores} AS s
            ON o.store_id = s.store_id

        WHERE
            o.order_status = 'Delivered'
            AND o.order_date >= :start_date
            AND o.order_date < :end_date

        GROUP BY
            s.store_id,
            s.store_name,
            s.store_manager

        ORDER BY total_revenue DESC
    """

    params = {
        "start_date": f"{year}-01-01",
        "end_date": f"{year + 1}-01-01"
    }

    result = execute_query(db, sql, params)

    return {
        "year": year,
        "formula": (
            "SUM(quantity * unit_price_inr "
            "* (1 - discount_pct / 100))"
        ),
        "filters": {
            "order_status": "Delivered",
            "start_date": params["start_date"],
            "end_date_exclusive": params["end_date"]
        },
        "source_tables": [
            "orders",
            "order_items",
            "stores"
        ],
        "results": result["rows"],
        "executed_sql": sql,
        "sql_parameters": params
    }
