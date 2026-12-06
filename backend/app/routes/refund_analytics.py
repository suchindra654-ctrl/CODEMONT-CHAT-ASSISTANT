
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database.connection import get_db
from app.table_engine.refund_analytics import get_refunds_by_region

router = APIRouter(
    prefix="/api/analytics",
    tags=["Refund Analytics"]
)


@router.get("/refunds-by-region")
def refunds_by_region(db: Session = Depends(get_db)):
    try:
        return get_refunds_by_region(db)

    except ValueError as exc:
        raise HTTPException(
            status_code=400,
            detail=str(exc)
        )
