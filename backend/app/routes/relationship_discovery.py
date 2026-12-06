
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database.connection import get_db
from app.table_engine.relationship_discovery import (
    discover_relationships
)

router = APIRouter(
    prefix="/api/schema",
    tags=["Relationship Discovery"]
)


@router.get("/discover-relationships")
def relationship_discovery(db: Session = Depends(get_db)):
    try:
        return discover_relationships(db)

    except Exception:
        raise HTTPException(
            status_code=500,
            detail="Unable to discover database relationships."
        )
from app.table_engine.schema_context import get_relationship_context


@router.get("/relationship-context")
def relationship_context(db: Session = Depends(get_db)):
    return {
        "relationships": get_relationship_context(db)
    }