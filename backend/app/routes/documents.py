
import logging
import re

from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from fastapi import (
    APIRouter,
    UploadFile,
    File,
    Depends,
    HTTPException,
)

from sqlalchemy.orm import Session

from app.database.connection import get_db
from app.database.models import Document, DocumentChunk
from app.ingestion.document_processor import extract_document_text
from app.ingestion.vector_store import store_document_chunks
from app.core.config import settings


logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/api/documents",
    tags=["Document Management"],
)

ALLOWED_EXTENSIONS = {".pdf", ".docx", ".txt"}


def _document_source_path(stored_filename: str) -> Path:
    document_dir = (Path(settings.UPLOAD_DIR) / "documents").resolve()
    filename = Path(stored_filename or "")
    if not filename.name or filename.name != stored_filename:
        raise HTTPException(status_code=500, detail="Stored document path is invalid.")
    source_path = (document_dir / filename.name).resolve()
    if source_path.parent != document_dir:
        raise HTTPException(status_code=500, detail="Stored document path is invalid.")
    return source_path


def extract_document_metadata(filename, sections):
    """Extract document date and version from filename and content."""

    document_date = None
    document_version = None

    document_text = "\n".join(
        section.get("text", "")
        for section in sections
        if isinstance(section, dict)
        and isinstance(section.get("text"), str)
    )

    date_pattern = re.compile(
        r"(?:document\s+date|effective\s+date|"
        r"publication\s+date|published\s+date)"
        r"\s*[:\-]\s*(\d{4}-\d{2}-\d{2})",
        re.IGNORECASE,
    )

    date_match = date_pattern.search(document_text)

    if date_match:
        try:
            parsed_date = datetime.strptime(
                date_match.group(1),
                "%Y-%m-%d",
            )
            document_date = parsed_date.replace(
                tzinfo=timezone.utc
            )
        except ValueError:
            document_date = None

    if document_date is None:
        filename_match = re.search(
            r"(?<!\d)(\d{4}-\d{2}-\d{2})(?!\d)",
            filename,
        )

        if filename_match:
            try:
                parsed_date = datetime.strptime(
                    filename_match.group(1),
                    "%Y-%m-%d",
                )
                document_date = parsed_date.replace(
                    tzinfo=timezone.utc
                )
            except ValueError:
                document_date = None

    version_pattern = re.compile(
        r"\bversion\s*[:\-]\s*"
        r"([A-Za-z0-9]+(?:[._-][A-Za-z0-9]+)*)",
        re.IGNORECASE,
    )

    version_match = version_pattern.search(document_text)

    if version_match:
        document_version = version_match.group(1)

    return {
        "document_date": document_date,
        "document_version": document_version,
    }


@router.post("/upload")
async def upload_documents(
    files: list[UploadFile] = File(...),
    db: Session = Depends(get_db),
):
    document_dir = Path(settings.UPLOAD_DIR) / "documents"
    document_dir.mkdir(parents=True, exist_ok=True)

    results = []

    for file in files:
        original_name = Path(file.filename or "").name
        extension = Path(original_name).suffix.lower()

        record_id = None
        file_path = None

        try:
            if extension not in ALLOWED_EXTENSIONS:
                results.append({
                    "filename": original_name,
                    "status": "failed",
                    "error": "Only PDF, DOCX and TXT files are supported.",
                })
                continue

            content = await file.read(
                settings.MAX_FILE_SIZE + 1
            )

            if not content:
                results.append({
                    "filename": original_name,
                    "status": "failed",
                    "error": "Empty file.",
                })
                continue

            if len(content) > settings.MAX_FILE_SIZE:
                results.append({
                    "filename": original_name,
                    "status": "failed",
                    "error": "File exceeds maximum size.",
                })
                continue

            # Save the original file first.
            stored_filename = f"{uuid4().hex}_{original_name}"
            file_path = document_dir / stored_filename
            file_path.write_bytes(content)

            # Create a processing record before extraction.
            record = Document(
                original_filename=original_name,
                stored_filename=stored_filename,
                file_type=extension.lstrip("."),
                file_size=len(content),
                status="processing",
            )

            db.add(record)
            db.commit()
            db.refresh(record)

            record_id = record.id

            # Extract document text.
            sections = extract_document_text(
                content,
                original_name,
            )

            # Extract document metadata.
            metadata = extract_document_metadata(
                original_name,
                sections,
            )

            record.document_date = metadata["document_date"]
            record.document_version = metadata["document_version"]
            db.commit()

            # Generate and store chunks and embeddings.
            chunk_count = store_document_chunks(
                db=db,
                document_id=record.id,
                sections=sections,
            )

            # Mark document as completed.
            record.status = "completed"
            db.commit()

            results.append({
                "document_id": record.id,
                "filename": original_name,
                "document_date": (
                    record.document_date.isoformat()
                    if record.document_date
                    else None
                ),
                "document_version": record.document_version,
                "status": "completed",
                "chunks_created": chunk_count,
                "message": "Document processed successfully.",
            })

        except Exception:
            logger.exception(
                "Document processing failed: %s",
                original_name,
            )

            db.rollback()

            if record_id is not None:
                try:
                    # Keep the document record and original file.
                    # Remove incomplete chunks so retry is safe.
                    db.query(DocumentChunk).filter_by(
                        document_id=record_id
                    ).delete(synchronize_session=False)

                    failed_record = db.query(Document).filter_by(
                        id=record_id
                    ).first()

                    if failed_record:
                        failed_record.status = "failed"

                    db.commit()

                except Exception:
                    db.rollback()
                    logger.exception(
                        "Could not mark document %s as failed",
                        record_id,
                    )

                results.append({
                    "document_id": record_id,
                    "filename": original_name,
                    "status": "failed",
                    "error": (
                        "Document processing failed. "
                        "The original file has been retained."
                    ),
                })

            else:
                # No database record was created.
                # Remove an orphaned file if one was saved.
                if file_path and file_path.exists():
                    try:
                        file_path.unlink()
                    except OSError:
                        logger.exception(
                            "Could not remove orphaned file: %s",
                            file_path,
                        )

                results.append({
                    "filename": original_name,
                    "status": "failed",
                    "error": "Document could not be saved or processed.",
                })

        finally:
            await file.close()

    return {
        "message": "Document ingestion completed.",
        "results": results,
    }


@router.get("/")
def list_documents(db: Session = Depends(get_db)):
    documents = db.query(Document).order_by(
        Document.uploaded_at.desc()
    ).all()

    return [
        {
            "id": document.id,
            "filename": document.original_filename,
            "file_type": document.file_type,
            "file_size": document.file_size,
            "version": document.document_version,
            "document_date": (
                document.document_date.isoformat()
                if document.document_date
                else None
            ),
            "status": document.status,
            "source_available": _document_source_path(document.stored_filename).is_file(),
        }
        for document in documents
    ]


@router.delete("/{document_id}")
def delete_document(
    document_id: int,
    db: Session = Depends(get_db),
):
    """Remove the original document, indexed chunks, and metadata."""
    record = db.query(Document).filter_by(id=document_id).first()
    if not record:
        raise HTTPException(status_code=404, detail="Document not found.")

    source_path = _document_source_path(record.stored_filename)
    try:
        db.query(DocumentChunk).filter_by(document_id=document_id).delete(
            synchronize_session=False
        )
        db.delete(record)
        db.commit()
    except Exception as error:
        db.rollback()
        logger.exception("Could not delete document id=%s", document_id)
        raise HTTPException(status_code=500, detail="Could not remove the document and its indexed content.") from error

    try:
        if source_path.exists() and not source_path.is_file():
            logger.warning("Stored document path is not a file: %s", source_path)
        else:
            source_path.unlink(missing_ok=True)
    except OSError:
        logger.exception("Document data deleted but source cleanup failed, id=%s", document_id)

    return {
        "message": "Document and its indexed content were removed.",
        "document_id": document_id,
        "content_retained": False,
    }


@router.get("/{document_id}")
def get_document(
    document_id: int,
    db: Session = Depends(get_db),
):
    document = db.query(Document).filter_by(
        id=document_id
    ).first()

    if not document:
        raise HTTPException(
            status_code=404,
            detail="Document not found.",
        )

    chunk_count = db.query(DocumentChunk).filter_by(
        document_id=document_id
    ).count()

    return {
        "id": document.id,
        "filename": document.original_filename,
        "file_type": document.file_type,
        "file_size": document.file_size,
        "version": document.document_version,
        "document_date": (
            document.document_date.isoformat()
            if document.document_date
            else None
        ),
        "status": document.status,
        "chunk_count": chunk_count,
        "uploaded_at": document.uploaded_at,
        "source_available": _document_source_path(document.stored_filename).is_file(),
    }
