
import logging
import re
from pathlib import Path
from uuid import uuid4

from fastapi import APIRouter, UploadFile, File, Depends, HTTPException
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.database.connection import get_db, engine
from app.database.models import UploadedFile
from app.ingestion.csv_processor import process_csv
from app.core.config import settings
from app.table_engine.query_executor import quote_identifier


logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/api/upload",
    tags=["File Upload"]
)

ALLOWED_EXTENSIONS = {".csv"}


def _csv_source_path(stored_filename: str) -> Path:
    upload_dir = Path(settings.UPLOAD_DIR).resolve()
    filename = Path(stored_filename or "")
    if not filename.name or filename.name != stored_filename:
        raise HTTPException(status_code=500, detail="Stored CSV path is invalid.")
    source_path = (upload_dir / filename.name).resolve()
    if source_path.parent != upload_dir:
        raise HTTPException(status_code=500, detail="Stored CSV path is invalid.")
    return source_path


def remove_database_table(table_name: str):
    """Remove a partially created SQL table safely."""

    if not re.fullmatch(r"[a-zA-Z0-9_]+", table_name):
        raise ValueError("Invalid generated table name.")

    with engine.begin() as connection:
        connection.exec_driver_sql(
            f'DROP TABLE IF EXISTS "{table_name}"'
        )


@router.post("/csv")
async def upload_csv(
    files: list[UploadFile] = File(...),
    db: Session = Depends(get_db)
):
    upload_dir = Path(settings.UPLOAD_DIR)
    upload_dir.mkdir(parents=True, exist_ok=True)

    results = []

    for file in files:
        raw_filename = file.filename or "uploaded.csv"

        # Normalize Windows and Unix path separators
        original_name = raw_filename.replace("\\", "/").rsplit("/", 1)[-1]

        extension = Path(original_name).suffix.lower()

        if not original_name or extension not in ALLOWED_EXTENSIONS:
            results.append({
                "filename": original_name,
                "status": "failed",
                "error": "Only CSV files are supported."
            })
            continue

        content = await file.read(settings.MAX_FILE_SIZE + 1)

        if not content:
            results.append({
                "filename": original_name,
                "status": "failed",
                "error": "Empty file."
            })
            continue

        if len(content) > settings.MAX_FILE_SIZE:
            results.append({
                "filename": original_name,
                "status": "failed",
                "error": "File exceeds maximum size."
            })
            continue

        stored_filename = None
        table_name = None
        file_path = None
        table_creation_attempted = False

        try:
            # Validate and process CSV
            df, report = process_csv(content)

            # Generate safe, unique names
            stem = Path(original_name).stem.lower()

            stem = re.sub(
                r"[^a-z0-9_]+",
                "_",
                stem
            ).strip("_")

            stem = stem or "uploaded"

            # Ensure generated SQL table name starts with a letter
            if not stem[0].isalpha():
                stem = f"csv_{stem}"

            unique_id = uuid4().hex[:12]

            stored_filename = f"{unique_id}_{stem}.csv"
            table_name = f"{stem}_{unique_id}"

            file_path = upload_dir / stored_filename

            # Save original CSV
            file_path.write_bytes(content)

            # Create database table
            table_creation_attempted = True

            df.to_sql(
                name=table_name,
                con=engine,
                if_exists="fail",
                index=False
            )

            # Save upload metadata
            record = UploadedFile(
                original_filename=original_name,
                stored_filename=stored_filename,
                file_type="csv",
                table_name=table_name,
                row_count=len(df),
                column_count=len(df.columns),
                file_size=len(content),
                status="completed"
            )

            db.add(record)
            db.commit()
            db.refresh(record)

            results.append({
                "file_id": record.id,
                "filename": original_name,
                "table_name": table_name,
                "status": "completed",
                "report": report
            })

        except Exception:
            logger.exception(
                "CSV upload failed for file: %s",
                original_name
            )

            db.rollback()

            # Remove metadata if it was committed before a later failure
            if table_name:
                try:
                    existing_record = (
                        db.query(UploadedFile)
                        .filter_by(table_name=table_name)
                        .first()
                    )

                    if existing_record:
                        db.delete(existing_record)
                        db.commit()

                except Exception:
                    db.rollback()
                    logger.exception(
                        "Failed to clean upload metadata: %s",
                        table_name
                    )

            # Remove partially created database table
            if table_name and table_creation_attempted:
                try:
                    remove_database_table(table_name)
                except Exception:
                    logger.exception(
                        "Failed to clean database table: %s",
                        table_name
                    )

            # Remove saved file
            if file_path and file_path.exists():
                try:
                    file_path.unlink()
                except OSError:
                    logger.exception(
                        "Failed to remove uploaded file: %s",
                        file_path
                    )

            results.append({
                "filename": original_name,
                "status": "failed",
                "error": "CSV processing or database storage failed."
            })

    return {
        "message": "CSV ingestion completed",
        "results": results
    }


@router.get("/files")
def get_uploaded_files(
    db: Session = Depends(get_db)
):
    files = (
        db.query(UploadedFile)
        .order_by(UploadedFile.uploaded_at.desc())
        .all()
    )

    return [
        {
            "id": file.id,
            "filename": file.original_filename,
            "table_name": file.table_name,
            "rows": file.row_count,
            "columns": file.column_count,
            "status": file.status,
            "source_available": _csv_source_path(file.stored_filename).is_file(),
        }
        for file in files
    ]


@router.delete("/files/{file_id}")
def delete_csv_upload(
    file_id: int,
    db: Session = Depends(get_db),
):
    """Remove the original CSV, its imported table, and upload metadata."""
    record = db.query(UploadedFile).filter_by(id=file_id).first()
    if not record:
        raise HTTPException(status_code=404, detail="Uploaded CSV not found.")

    source_path = _csv_source_path(record.stored_filename)
    table_name = record.table_name
    shared_table = (
        db.query(UploadedFile.id)
        .filter(UploadedFile.table_name == table_name, UploadedFile.id != file_id)
        .first()
    )
    try:
        if not shared_table:
            db.execute(text(f"DROP TABLE IF EXISTS {quote_identifier(table_name)}"))
        db.delete(record)
        db.commit()
    except Exception as error:
        db.rollback()
        logger.exception("Could not delete CSV upload id=%s", file_id)
        raise HTTPException(status_code=500, detail="Could not remove the CSV dataset.") from error

    try:
        if source_path.exists() and not source_path.is_file():
            logger.warning("Stored CSV path is not a file: %s", source_path)
        else:
            source_path.unlink(missing_ok=True)
    except OSError:
        logger.exception("Dataset deleted but original CSV cleanup failed, id=%s", file_id)

    return {
        "message": "CSV file and its imported dataset were removed.",
        "file_id": file_id,
        "table_name": table_name,
        "data_retained": False,
    }
