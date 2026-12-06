
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database.connection import get_db
from app.table_engine.schema_context import get_database_schema

router = APIRouter(
    prefix="/api/schema",
    tags=["Dynamic Schema"]
)


@router.get("/context")
def schema_context(db: Session = Depends(get_db)):
    return {
        "tables": get_database_schema(db)
    }
