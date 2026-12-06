
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database.connection import get_db
from app.table_engine.schema_inspector import inspect_database

router = APIRouter(
    prefix="/api/schema",
    tags=["Database Schema"]
)


@router.get("/")
def get_schema(db: Session = Depends(get_db)):

    return inspect_database(db)

from app.table_engine.integrity_validator import validate_database


@router.get("/validate")
def validate_schema(db: Session = Depends(get_db)):

    return validate_database(db)
