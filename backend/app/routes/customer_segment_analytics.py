
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database.connection import get_db
from app.table_engine.customer_segment_analytics import (
    get_bengaluru_platinum_laptop_buyers
)

router = APIRouter(
    prefix="/api/analytics",
    tags=["Customer Segment Analytics"]
)


@router.get("/bengaluru-platinum-laptop-buyers")
def bengaluru_platinum_laptop_buyers(
    db: Session = Depends(get_db)
):
    try:
        return get_bengaluru_platinum_laptop_buyers(db)

    except ValueError as exc:
        raise HTTPException(
            status_code=400,
            detail=str(exc)
        )
