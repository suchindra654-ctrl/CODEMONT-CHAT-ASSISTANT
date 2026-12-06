import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path

from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from app.database.models import Base, UploadedFile
from app.table_engine import query_executor
from app.table_engine.query_executor import execute_query, validate_read_query
from app.table_engine import dynamic_sql_generator, relationship_discovery
from app.table_engine.relationship_discovery import discover_relationships
from app.table_engine.schema_context import get_relationship_context


class SQLExecutorRegressionTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.engine = create_engine(
            f"sqlite:///{Path(self.temp_dir.name) / 'sql-tests.db'}"
        )
        Base.metadata.create_all(self.engine)

        with self.engine.begin() as connection:
            connection.execute(text(
                "CREATE TABLE sample_table (id INTEGER, value TEXT)"
            ))
            connection.execute(text(
                "INSERT INTO sample_table VALUES (1, 'one'), (2, 'two')"
            ))

        self.db = Session(self.engine)
        self.db.add(UploadedFile(
            original_filename="sample.csv",
            stored_filename="sample.csv",
            file_type="csv",
            table_name="sample_table",
            row_count=2,
            column_count=2,
            file_size=20,
            status="completed",
        ))
        self.db.commit()

    def tearDown(self):
        self.db.close()
        self.engine.dispose()
        self.temp_dir.cleanup()

    def test_select_and_cte_are_supported(self):
        result = execute_query(
            self.db,
            "WITH selected AS (SELECT id FROM sample_table) "
            "SELECT id FROM selected ORDER BY id",
        )
        self.assertEqual(result["rows"], [{"id": 1}, {"id": 2}])
        self.assertEqual(result["max_rows"], query_executor.MAX_ROWS)

    def test_unuploaded_tables_and_multiple_statements_are_rejected(self):
        for sql in (
            "SELECT * FROM private_table",
            "SELECT * FROM sample_table; SELECT 1",
        ):
            with self.subTest(sql=sql), self.assertRaises(ValueError):
                execute_query(self.db, sql)

    def test_write_ctes_and_dangerous_functions_are_rejected(self):
        with self.assertRaises(ValueError):
            execute_query(
                self.db,
                "WITH changed AS (DELETE FROM sample_table RETURNING id) "
                "SELECT id FROM changed",
            )

        with self.assertRaisesRegex(ValueError, "Unsafe SQL function"):
            execute_query(
                self.db,
                "SELECT load_extension('anything') FROM sample_table",
            )

    def test_query_deadline_clears_connection_guards(self):
        original_limit = query_executor.MAX_QUERY_SECONDS
        query_executor.MAX_QUERY_SECONDS = 0.01
        query = """
            WITH RECURSIVE counter(value) AS (
                SELECT 1 FROM sample_table
                UNION ALL
                SELECT value + 1 FROM counter WHERE value < 100000000
            )
            SELECT SUM(value) AS total FROM counter
        """

        try:
            with self.assertRaisesRegex(ValueError, "execution time limit"):
                execute_query(self.db, query)
        finally:
            query_executor.MAX_QUERY_SECONDS = original_limit

        result = execute_query(
            self.db,
            "SELECT COUNT(*) AS count FROM sample_table",
        )
        self.assertEqual(result["rows"], [{"count": 2}])

        raw_connection = self.db.connection().connection.driver_connection
        self.assertEqual(raw_connection.execute("PRAGMA query_only").fetchone()[0], 0)
        raw_connection.execute(
            "INSERT INTO sample_table VALUES (3, 'three')"
        )
        self.db.commit()

    def test_row_limit_is_clamped_and_truncation_reported(self):
        validated = validate_read_query(
            self.db,
            "SELECT id FROM sample_table LIMIT 100000",
        )
        self.assertIn(f"LIMIT {query_executor.MAX_ROWS + 1}", validated.sql())

        self.db.execute(text(
            "WITH RECURSIVE numbers(value) AS ("
            "SELECT 3 UNION ALL SELECT value + 1 FROM numbers "
            f"WHERE value < {query_executor.MAX_ROWS + 2}) "
            "INSERT INTO sample_table SELECT value, 'row' FROM numbers"
        ))
        self.db.commit()

        result = execute_query(
            self.db,
            "SELECT id FROM sample_table ORDER BY id",
        )
        self.assertEqual(result["row_count"], query_executor.MAX_ROWS)
        self.assertTrue(result["truncated"])


    def test_relationship_discovery_has_execution_deadline(self):
        self.db.execute(text("CREATE TABLE second_table (id INTEGER)"))
        self.db.add(UploadedFile(
            original_filename="second.csv",
            stored_filename="second.csv",
            file_type="csv",
            table_name="second_table",
            row_count=10000,
            column_count=1,
            file_size=20,
            status="completed",
        ))
        self.db.commit()
        self.db.execute(text(
            "WITH RECURSIVE numbers(value) AS ("
            "SELECT 1 UNION ALL SELECT value + 1 FROM numbers "
            "WHERE value < 10000) "
            "INSERT INTO second_table SELECT 1 FROM numbers"
        ))
        self.db.execute(text(
            "WITH RECURSIVE numbers(value) AS ("
            "SELECT 1 UNION ALL SELECT value + 1 FROM numbers "
            "WHERE value < 10000) "
            "INSERT INTO sample_table SELECT value, 'duplicate' FROM numbers"
        ))
        self.db.commit()

        original_limit = relationship_discovery.MAX_RELATIONSHIP_DISCOVERY_SECONDS
        relationship_discovery.MAX_RELATIONSHIP_DISCOVERY_SECONDS = 0.0
        try:
            with self.assertRaisesRegex(ValueError, "execution time limit"):
                discover_relationships(self.db)
        finally:
            relationship_discovery.MAX_RELATIONSHIP_DISCOVERY_SECONDS = original_limit

        raw_connection = self.db.connection().connection.driver_connection
        self.assertEqual(raw_connection.execute("PRAGMA query_only").fetchone()[0], 0)



    def test_multi_hop_related_table_join_returns_correct_customer_spend(self):
        related_tables = (
            (
                "customers_data",
                "CREATE TABLE customers_data ("
                "customer_id TEXT PRIMARY KEY, customer_name TEXT)",
            ),
            (
                "orders_data",
                "CREATE TABLE orders_data ("
                "order_id TEXT PRIMARY KEY, customer_id TEXT)",
            ),
            (
                "order_items_data",
                "CREATE TABLE order_items_data ("
                "order_item_id TEXT PRIMARY KEY, order_id TEXT, net_amount REAL)",
            ),
        )
        for physical_name, create_sql in related_tables:
            self.db.execute(text(create_sql))
            self.db.add(UploadedFile(
                original_filename=f"{physical_name.removesuffix('_data')}.csv",
                stored_filename=f"{physical_name}.csv",
                file_type="csv",
                table_name=physical_name,
                row_count=0,
                column_count=0,
                file_size=20,
                status="completed",
            ))
        self.db.commit()
        self.db.execute(text(
            "INSERT INTO customers_data VALUES "
            "('C1', 'Asha'), ('C2', 'Dev')"
        ))
        self.db.execute(text(
            "INSERT INTO orders_data VALUES "
            "('O1', 'C1'), ('O2', 'C1'), ('O3', 'C2')"
        ))
        self.db.execute(text(
            "INSERT INTO order_items_data VALUES "
            "('I1', 'O1', 100.0), ('I2', 'O1', 25.0), "
            "('I3', 'O2', 50.0), ('I4', 'O3', 70.0)"
        ))
        self.db.commit()

        relationships = get_relationship_context(self.db)
        edges = {
            (edge["parent_table"], edge["parent_column"],
             edge["child_table"], edge["child_column"])
            for edge in relationships
        }
        self.assertIn(
            ("customers", "customer_id", "orders", "customer_id"),
            edges,
        )
        self.assertIn(
            ("orders", "order_id", "order_items", "order_id"),
            edges,
        )

        result = execute_query(
            self.db,
            "SELECT c.customer_name, SUM(oi.net_amount) AS total_spend "
            "FROM customers AS c "
            "JOIN orders AS o ON o.customer_id = c.customer_id "
            "JOIN order_items AS oi ON oi.order_id = o.order_id "
            "GROUP BY c.customer_id, c.customer_name "
            "ORDER BY total_spend DESC",
        )
        self.assertEqual(result["rows"], [
            {"customer_name": "Asha", "total_spend": 175.0},
            {"customer_name": "Dev", "total_spend": 70.0},
        ])

    def test_sql_generation_prompt_requires_complete_multi_table_answers(self):
        schema = [{
            "table_name": "stores",
            "database_table_name": "stores_upload",
            "columns": [{"name": "store_id"}, {"name": "store_manager"}],
        }]
        relationship = [{
            "parent_table": "stores",
            "parent_column": "store_id",
            "child_table": "orders",
            "child_column": "store_id",
            "confidence": 1.0,
        }]
        response = (
            '{"sql":"SELECT store_manager FROM stores",'
            '"explanation":"manager","tables_used":["stores_upload"],'
            '"answerable":true,"reason":null}'
        )
        with patch.object(
            dynamic_sql_generator, "get_database_schema", return_value=schema
        ), patch.object(
            dynamic_sql_generator,
            "get_relationship_context",
            return_value=relationship,
        ), patch.object(
            dynamic_sql_generator, "get_business_rules", return_value=""
        ), patch.object(
            dynamic_sql_generator,
            "generate_gemini_response",
            return_value=response,
        ) as generate:
            generated = dynamic_sql_generator.generate_sql(
                object(),
                "Which store had the highest revenue and who manages it?",
            )

        self.assertTrue(generated["answerable"])
        prompt = generate.call_args.args[0]
        self.assertIn("a valid path may contain several joins", prompt)
        self.assertIn("Include all requested output", prompt)
        self.assertIn("avoid fan-out", prompt)
        self.assertIn('"parent_column": "store_id"', prompt)


if __name__ == "__main__":
    unittest.main()
