
from app.database.connection import SessionLocal
from app.table_engine.query_executor import execute_query

db = SessionLocal()

test_queries = {
    "DELETE": "DELETE FROM customers_e30c1b51",
    "DROP": "DROP TABLE customers_e30c1b51",
    "PRAGMA": "PRAGMA table_info(customers_e30c1b51)",
    "UNKNOWN TABLE": "SELECT * FROM unknown_table"
}

try:
    for name, sql in test_queries.items():
        print(f"\nTesting: {name}")

        try:
            result = execute_query(db, sql)
            print("UNEXPECTEDLY ALLOWED:", result)

        except Exception as exc:
            print("BLOCKED:", str(exc))

finally:
    db.close()
