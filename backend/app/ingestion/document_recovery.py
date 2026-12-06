
import logging

from datetime import datetime, timedelta, timezone
from pathlib import Path

from app.core.config import settings
from app.database.connection import SessionLocal
from app.database.models import Document, DocumentChunk
from app.ingestion.document_processor import extract_document_text
from app.ingestion.vector_store import store_document_chunks
from app.routes.documents import extract_document_metadata


logger = logging.getLogger(__name__)

STALE_AFTER_MINUTES = 10


def recover_stuck_documents():
    """
    Recover documents that have remained in processing
    for longer than the configured stale period.
    """

    db = SessionLocal()

    try:
        cutoff = (
            datetime.now(timezone.utc).replace(tzinfo=None)
            - timedelta(minutes=STALE_AFTER_MINUTES)
        )

        documents = (
            db.query(Document)
            .filter(
                Document.status == "processing",
                Document.uploaded_at <= cutoff,
            )
            .all()
        )

        if not documents:
            logger.info("No stuck documents found.")
            return

        document_dir = Path(settings.UPLOAD_DIR) / "documents"

        for document in documents:
            document_id = document.id

            try:
                file_path = document_dir / document.stored_filename

                if not file_path.is_file():
                    raise FileNotFoundError(
                        f"Original file not found: {file_path}"
                    )

                content = file_path.read_bytes()

                if not content:
                    raise ValueError("Original document is empty.")

                sections = extract_document_text(
                    content,
                    document.original_filename,
                )

                metadata = extract_document_metadata(
                    document.original_filename,
                    sections,
                )

                # Regenerate chunks and embeddings.
                chunk_count = store_document_chunks(
                    db=db,
                    document_id=document_id,
                    sections=sections,
                )

                if chunk_count <= 0:
                    raise ValueError(
                        "No chunks were generated during recovery."
                    )

                # Refresh the document after chunk storage.
                db.refresh(document)

                document.document_date = metadata["document_date"]
                document.document_version = metadata["document_version"]
                document.status = "completed"

                db.commit()

                logger.info(
                    "Recovered document %s with %s chunks.",
                    document_id,
                    chunk_count,
                )

            except Exception:
                logger.exception(
                    "Recovery failed for document %s",
                    document_id,
                )

                db.rollback()

                try:
                    # Remove incomplete or invalid chunks.
                    db.query(DocumentChunk).filter_by(
                        document_id=document_id
                    ).delete(synchronize_session=False)

                    failed_document = (
                        db.query(Document)
                        .filter_by(id=document_id)
                        .first()
                    )

                    if failed_document:
                        failed_document.status = "failed"

                    db.commit()

                except Exception:
                    db.rollback()

                    logger.exception(
                        "Could not mark document %s as failed.",
                        document_id,
                    )

    finally:
        db.close()
