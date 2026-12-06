
from fastapi import APIRouter, HTTPException

from app.core.gemini_client import generate_gemini_response

router = APIRouter(
    prefix="/api/llm",
    tags=["LLM Integration"]
)


@router.get("/test")
def test_gemini():

    try:
        response = generate_gemini_response(
            "Reply with exactly: Gemini connection successful."
        )

        return {
            "provider": "Google Gemini",
            "status": "connected",
            "response": response
        }

    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail=f"Gemini connection failed: {str(exc)}"
        )
