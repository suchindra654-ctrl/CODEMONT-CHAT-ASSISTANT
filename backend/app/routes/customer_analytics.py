from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.database.connection import get_db
from app.table_engine.customer_analytics import get_top_customers

router = APIRouter(
    prefix="/api/analytics",
    tags=["Customer Analytics"]
)


@router.get("/top-customers")
def top_customers(
    store_id: str = Query(..., description="Store ID, e.g. S04"),
    year: int = Query(2025, ge=2000, le=2100),
    limit: int = Query(3, ge=1, le=100),
    db: Session = Depends(get_db)
):
    try:
        return get_top_customers(db, store_id, year, limit)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))