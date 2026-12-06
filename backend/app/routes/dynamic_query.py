
import logging
import sqlglot
from sqlglot import exp

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.database.connection import get_db
from app.table_engine.query_executor import (
    get_table_mapping,
    execute_query
)
from app.table_engine.dynamic_sql_generator import generate_sql
from app.table_engine.sql_validator import validate_sql
from app.table_engine.answer_generator import generate_answer


logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/api/query",
    tags=["Dynamic AI Query"]
)


class QueryRequest(BaseModel):
    question: str = Field(min_length=3, max_length=2000)


@router.post("/ask")
def ask_database(
    request: QueryRequest,
    db: Session = Depends(get_db)
):
    try:
        # 1. Generate SQL using Gemini.
        generated = generate_sql(db, request.question)

        if not generated.get("answerable"):
            return {
                "question": request.question,
                "answerable": False,
                "reason": generated.get("reason")
            }

        # 2. Get uploaded database tables.
        table_mapping = get_table_mapping(db)
        allowed_tables = set(table_mapping.values())

        # 3. Validate SQL.
        safe_sql = validate_sql(
            generated["sql"],
            allowed_tables
        )

        # 4. Execute SQL.
        result = execute_query(db, safe_sql)

        # 5. Extract actual table names.
        parsed_sql = sqlglot.parse_one(
            safe_sql,
            read="sqlite"
        )

        actual_tables = sorted({
            table.name
            for table in parsed_sql.find_all(exp.Table)
        })

        # 6. Generate natural-language answer.
        answer = generate_answer(
            question=request.question,
            explanation=generated.get("explanation", ""),
            sql=safe_sql,
            tables=actual_tables,
            result=result
        )

        # 7. Return answer and evidence.
        return {
            "question": request.question,
            "answerable": True,
            "answer": answer,
            "evidence": {
                "sql": safe_sql,
                "source_tables": actual_tables,
                "query_result": result
            }
        }

    except ValueError as exc:
        logger.exception("Validation or query error")
        raise HTTPException(
            status_code=400,
            detail=str(exc)
        )

    except Exception as exc:
        logger.exception("Dynamic query processing failed")
        raise HTTPException(
            status_code=500,
            detail="Internal error while processing the query."
        )
