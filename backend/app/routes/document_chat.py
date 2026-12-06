
import logging

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.orm import Session

from app.database.connection import get_db
from app.ingestion.vector_store import search_document_chunks
from app.ingestion.document_answer_generator import (
    generate_document_answer,
)

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/api/documents",
    tags=["Document Question Answering"],
)


class DocumentQuestion(BaseModel):
    question: str = Field(min_length=3, max_length=2000)
    document_id: int | None = Field(default=None, gt=0)

    @field_validator("question")
    @classmethod
    def validate_question(cls, value):
        value = value.strip()

        if len(value) < 3:
            raise ValueError("Question must contain at least 3 characters.")

        return value


@router.post("/ask")
def ask_documents(
    request: DocumentQuestion,
    db: Session = Depends(get_db),
):
    try:
        # 1. Retrieve relevant document chunks.
        retrieved_chunks = search_document_chunks(
            db=db,
            query=request.question,
            top_k=5,
            document_id=request.document_id,
        )

        # 2. Generate grounded answer and citations.
        result = generate_document_answer(
            question=request.question,
            retrieved_chunks=retrieved_chunks,
        )

        # 3. Return source metadata for frontend display.
        sources = []

        seen = set()

        for chunk in retrieved_chunks:
            key = (
                chunk["document_id"],
                chunk["page_number"],
            )

            if key in seen:
                continue

            seen.add(key)

            sources.append({
                "document_id": chunk["document_id"],
                "filename": chunk["filename"],
                "document_date": chunk.get("document_date"),
                "document_version": chunk.get("document_version"),
                "page_number": chunk["page_number"],
                "similarity": chunk["similarity"],
            })

        return {
            "question": request.question,
            "answer": result["answer"],
            "citations": result["citations"],
            "sources": sources,
            "retrieved_chunks": len(retrieved_chunks),
        }

    except ValueError as exc:
        raise HTTPException(
            status_code=400,
            detail=str(exc),
        )

    except Exception:
        logger.exception("Document question answering failed")

        raise HTTPException(
            status_code=500,
            detail="Unable to answer using uploaded documents.",
        )
