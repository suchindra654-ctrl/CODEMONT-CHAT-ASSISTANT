
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database.connection import get_db
from app.table_engine.return_analytics import get_return_analytics


router = APIRouter(
    prefix="/api/analytics",
    tags=["Return Analytics"]
)


@router.get("/returns")
def return_analytics(db: Session = Depends(get_db)):
    try:
        return get_return_analytics(db)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
