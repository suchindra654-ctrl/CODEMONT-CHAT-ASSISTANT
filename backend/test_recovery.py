
import shutil
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import uuid4

from app.core.config import settings
from app.database.connection import SessionLocal
from app.database.models import Document


db = SessionLocal()

try:
    # Find an existing valid document.
    source = db.query(Document).filter_by(id=5).first()

    if source is None:
        raise ValueError("Source document ID 5 was not found.")

    document_dir = Path(settings.UPLOAD_DIR) / "documents"

    source_path = document_dir / source.stored_filename

    if not source_path.is_file():
        raise FileNotFoundError(
            f"Source document file not found: {source_path}"
        )

    # Create a separate copy of the original file.
    test_filename = f"recovery_test_{uuid4().hex}.txt"
    test_path = document_dir / test_filename

    shutil.copy2(source_path, test_path)

    # Create a deliberately stale processing record.
    stale_time = (
        datetime.now(timezone.utc) - timedelta(minutes=20)
    )

    test_document = Document(
        original_filename="recovery_test.txt",
        stored_filename=test_filename,
        file_type="txt",
        file_size=test_path.stat().st_size,
        document_version=source.document_version,
        document_date=source.document_date,
        uploaded_at=stale_time,
        status="processing",
    )

    db.add(test_document)
    db.commit()
    db.refresh(test_document)

    print("\n========== RECOVERY TEST RECORD ==========")
    print("Document ID:", test_document.id)
    print("Filename:", test_document.original_filename)
    print("Status:", test_document.status)
    print("Uploaded at:", test_document.uploaded_at)
    print("File exists:", test_path.exists())
    print("\nTest record created successfully.")

except Exception:
    db.rollback()
    raise

finally:
    db.close()
