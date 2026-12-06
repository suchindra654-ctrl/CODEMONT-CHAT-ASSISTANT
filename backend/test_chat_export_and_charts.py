import unittest
from datetime import datetime, timezone
from types import SimpleNamespace
from io import BytesIO

from pypdf import PdfReader

from app.export.conversation_pdf import create_conversation_pdf
from app.routes.conversations import export_conversation_pdf
from app.table_engine.chart_builder import build_chart_data


class ChatExportAndChartTests(unittest.TestCase):
    def test_export_creates_readable_pdf_with_chat_and_chart(self):
        conversation = SimpleNamespace(
            id=42,
            title="Quarterly sales",
            created_at=datetime(2026, 1, 2, tzinfo=timezone.utc),
        )
        messages = [SimpleNamespace(
            role="assistant",
            content="Sales increased this quarter.",
            created_at=datetime(2026, 1, 3, tzinfo=timezone.utc),
            metadata_json=(
                '{"chart":{"type":"bar","title":"Sales by region",'
                '"data":[{"label":"North","value":12.5}]}}'
            ),
        )]

        pdf = create_conversation_pdf(conversation, messages)
        reader = PdfReader(BytesIO(pdf))
        text = "\n".join(page.extract_text() or "" for page in reader.pages)

        self.assertTrue(pdf.startswith(b"%PDF-1.4"))
        self.assertIn("Quarterly sales", text)
        self.assertIn("Sales increased this quarter.", text)
        self.assertIn("Sales by region", text)
        self.assertIn("North", text)
        self.assertIn("12.50", text)

    def test_export_repeats_page_header_and_footer(self):
        conversation = SimpleNamespace(id=43, title="Long conversation", created_at=None)
        message = SimpleNamespace(
            role="assistant",
            content="This paragraph verifies readable pagination. " * 900,
            created_at=None,
            metadata_json=None,
        )

        reader = PdfReader(BytesIO(create_conversation_pdf(conversation, [message])))

        self.assertGreater(len(reader.pages), 1)
        for page_number, page in enumerate(reader.pages, start=1):
            text = page.extract_text() or ""
            self.assertIn("CODEMONK", text)
            self.assertIn(f"Page {page_number}", text)

    def test_export_endpoint_returns_a_pdf_attachment(self):
        conversation = SimpleNamespace(
            id=42,
            title="Quarterly sales",
            created_at=datetime(2026, 1, 2, tzinfo=timezone.utc),
        )
        message = SimpleNamespace(
            id=1,
            conversation_id=42,
            role="user",
            content="Show quarterly sales",
            metadata_json=None,
            created_at=datetime(2026, 1, 3, tzinfo=timezone.utc),
        )

        class Query:
            def __init__(self, model):
                self.model = model

            def filter(self, *_args):
                return self

            def order_by(self, *_args):
                return self

            def first(self):
                return conversation

            def all(self):
                return [message]

        class Database:
            def query(self, model):
                return Query(model)

        response = export_conversation_pdf(42, Database())

        self.assertEqual(response.media_type, "application/pdf")
        self.assertIn(
            'filename="conversation_42.pdf"',
            response.headers["content-disposition"],
        )
        self.assertIsNotNone(response.body_iterator)

    def test_chart_builder_uses_sql_rows_and_supported_types(self):
        result = {"columns": ["region", "revenue"], "rows": [
            {"region": "North", "revenue": 12.345},
            {"region": "South", "revenue": 8},
        ]}
        chart = build_chart_data(result, {
            "type": "bar",
            "x_column": "region",
            "y_column": "revenue",
            "title": "Revenue by region",
        })

        self.assertEqual(chart["data"], [
            {"label": "North", "value": 12.35},
            {"label": "South", "value": 8.0},
        ])
        self.assertIsNone(build_chart_data(result, {
            "type": "unsupported",
            "x_column": "region",
            "y_column": "revenue",
        }))


if __name__ == "__main__":
    unittest.main()
