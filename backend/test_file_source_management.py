import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from fastapi import HTTPException

from app.database.models import Document, DocumentChunk, UploadedFile
from app.routes import documents, upload


class FakeQuery:
    def __init__(self, database, model):
        self.database = database
        self.model = model

    def filter_by(self, **_filters):
        return self

    def filter(self, *_filters):
        return self

    def first(self):
        count = self.database.first_calls.get(self.model, 0)
        self.database.first_calls[self.model] = count + 1
        if self.model is UploadedFile and count:
            return None  # No other upload points at this table.
        return self.database.records.get(self.model)

    def delete(self, **_kwargs):
        self.database.deleted_rows.append(self.model)


class FakeDatabase:
    def __init__(self, records):
        self.records = records
        self.first_calls = {}
        self.deleted_rows = []
        self.deleted_records = []
        self.statements = []
        self.committed = False

    def query(self, model):
        return FakeQuery(self, model)

    def execute(self, statement):
        self.statements.append(str(statement))

    def delete(self, record):
        self.deleted_records.append(record)

    def commit(self):
        self.committed = True

    def rollback(self):
        self.committed = False


class FileSourceManagementTests(unittest.TestCase):
    def test_csv_deletion_removes_table_metadata_and_original_file(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "sales.csv"
            source.write_text("region,revenue\nNorth,12\n", encoding="utf-8")
            record = SimpleNamespace(
                id=7,
                stored_filename=source.name,
                table_name="sales_7",
            )
            db = FakeDatabase({UploadedFile: record})

            with patch.object(upload.settings, "UPLOAD_DIR", directory):
                result = upload.delete_csv_upload(7, db)

            self.assertFalse(source.exists())
            self.assertEqual(db.statements, ["DROP TABLE IF EXISTS sales_7"])
            self.assertEqual(db.deleted_records, [record])
            self.assertTrue(db.committed)
            self.assertFalse(result["data_retained"])

    def test_document_deletion_removes_chunks_metadata_and_original_file(self):
        with tempfile.TemporaryDirectory() as directory:
            document_dir = Path(directory) / "documents"
            document_dir.mkdir()
            source = document_dir / "guide.txt"
            source.write_text("Indexed passage.", encoding="utf-8")
            record = SimpleNamespace(id=9, stored_filename=source.name)
            db = FakeDatabase({Document: record})

            with patch.object(documents.settings, "UPLOAD_DIR", directory):
                result = documents.delete_document(9, db)

            self.assertFalse(source.exists())
            self.assertIn(DocumentChunk, db.deleted_rows)
            self.assertEqual(db.deleted_records, [record])
            self.assertTrue(db.committed)
            self.assertFalse(result["content_retained"])

    def test_missing_file_id_does_not_touch_files_or_database(self):
        db = FakeDatabase({})
        with self.assertRaises(HTTPException) as error:
            upload.delete_csv_upload(99, db)

        self.assertEqual(error.exception.status_code, 404)
        self.assertEqual(db.statements, [])
        self.assertEqual(db.deleted_records, [])


if __name__ == "__main__":
    unittest.main()
