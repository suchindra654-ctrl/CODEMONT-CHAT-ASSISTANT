import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from fastapi import HTTPException

from app.routes import documents, upload


class FakeDatabase:
    def __init__(self, record):
        self.record = record

    def query(self, _model):
        return self

    def filter_by(self, **_filters):
        return self

    def first(self):
        return self.record

    def delete(self, *_args, **_kwargs):
        raise AssertionError("File-only removal must not delete database content")


class FileSourceManagementTests(unittest.TestCase):
    def test_csv_source_removal_keeps_imported_table_metadata(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "sales.csv"
            source.write_text("region,revenue\nNorth,12\n", encoding="utf-8")
            record = SimpleNamespace(id=7, stored_filename=source.name, table_name="sales_7")
            imported_rows = [{"region": "North", "revenue": 12}]

            with patch.object(upload.settings, "UPLOAD_DIR", directory):
                result = upload.remove_csv_source_file(7, FakeDatabase(record))

            self.assertFalse(source.exists())
            self.assertEqual(record.table_name, "sales_7")
            self.assertEqual(imported_rows, [{"region": "North", "revenue": 12}])
            self.assertTrue(result["data_retained"])

    def test_document_source_removal_keeps_indexed_content(self):
        with tempfile.TemporaryDirectory() as directory:
            document_dir = Path(directory) / "documents"
            document_dir.mkdir()
            source = document_dir / "guide.txt"
            source.write_text("Keep this indexed passage.", encoding="utf-8")
            record = SimpleNamespace(id=9, stored_filename=source.name)
            indexed_chunks = ["Keep this indexed passage."]

            with patch.object(documents.settings, "UPLOAD_DIR", directory):
                result = documents.remove_document_source_file(9, FakeDatabase(record))

            self.assertFalse(source.exists())
            self.assertEqual(indexed_chunks, ["Keep this indexed passage."])
            self.assertTrue(result["content_retained"])

    def test_missing_file_id_does_not_touch_files(self):
        with self.assertRaises(HTTPException) as error:
            upload.remove_csv_source_file(99, FakeDatabase(None))
        self.assertEqual(error.exception.status_code, 404)


if __name__ == "__main__":
    unittest.main()
