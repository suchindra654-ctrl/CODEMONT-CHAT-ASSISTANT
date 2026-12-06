
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.database.connection import get_db
from app.table_engine.calculations import calculate_store_revenue

router = APIRouter(
    prefix="/api/analytics",
    tags=["Analytics"]
)


@router.get("/store-revenue")
def get_store_revenue(
    year: int = Query(default=2025, ge=2000, le=2100),
    db: Session = Depends(get_db)
):

    try:
        result = calculate_store_revenue(db, year)

        if not result["results"]:
            raise HTTPException(
                status_code=404,
                detail="No matching delivered orders found"
            )

        return {
            "question": (
                f"Which store had the highest revenue in {year}?"
            ),
            "winner": result["results"][0],
            "all_stores": result["results"],
            "evidence": {
                "formula": result["formula"],
                "filters": result["filters"],
                "source_tables": result["source_tables"],
                "executed_sql": result["executed_sql"],
                "sql_parameters": result["sql_parameters"]
            }
        }

    except HTTPException:
        raise

    except ValueError as e:
        raise HTTPException(
            status_code=400,
            detail=str(e)
        )

    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Analytics calculation failed: {str(e)}"
        )
