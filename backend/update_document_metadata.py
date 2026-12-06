
from pathlib import Path

from app.database.connection import SessionLocal
from app.database.models import Document
from app.core.config import settings
from app.ingestion.document_processor import extract_document_text
from app.routes.documents import extract_document_metadata


document_dir = Path(settings.UPLOAD_DIR) / "documents"

db = SessionLocal()

try:
    documents = (
        db.query(Document)
        .filter(Document.status == "completed")
        .order_by(Document.id)
        .all()
    )

    updated_count = 0

    for document in documents:
        file_path = document_dir / document.stored_filename

        if not file_path.exists():
            print(
                f"SKIPPED: {document.original_filename} "
                "- original file not found."
            )
            continue

        content = file_path.read_bytes()

        sections = extract_document_text(
            content,
            document.original_filename,
        )

        metadata = extract_document_metadata(
            document.original_filename,
            sections,
        )

        changed = False

        # Preserve existing metadata.
        if (
            document.document_date is None
            and metadata["document_date"] is not None
        ):
            document.document_date = metadata["document_date"]
            changed = True

        if (
            document.document_version is None
            and metadata["document_version"] is not None
        ):
            document.document_version = metadata["document_version"]
            changed = True

        if changed:
            updated_count += 1

        print(
            f"ID: {document.id} | "
            f"File: {document.original_filename} | "
            f"Date: {document.document_date} | "
            f"Version: {document.document_version}"
        )

    db.commit()

    print("\nMetadata update completed.")
    print("Documents updated:", updated_count)

except Exception:
    db.rollback()
    raise

finally:
    db.close()
