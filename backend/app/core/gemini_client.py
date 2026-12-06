
import os
import time
import logging
from functools import lru_cache

from dotenv import load_dotenv
from google import genai

load_dotenv()

logger = logging.getLogger(__name__)


@lru_cache
def get_gemini_client():
    api_key = os.getenv("GEMINI_API_KEY")

    if not api_key:
        raise RuntimeError("GEMINI_API_KEY is missing.")

    return genai.Client(api_key=api_key)


def generate_gemini_response(prompt: str) -> str:
    client = get_gemini_client()

    model = os.getenv(
        "GEMINI_MODEL",
        "gemini-3.5-flash-lite"
    )

    max_attempts = 3

    for attempt in range(max_attempts):
        try:
            response = client.models.generate_content(
                model=model,
                contents=prompt
            )

            if not response.text:
                raise RuntimeError("Gemini returned an empty response.")

            return response.text

        except Exception as exc:
            error_message = str(exc)

            temporary_error = (
                "503" in error_message
                or "UNAVAILABLE" in error_message
                or "429" in error_message
                or "RESOURCE_EXHAUSTED" in error_message
            )

            if not temporary_error or attempt == max_attempts - 1:
                raise

            wait_time = 2 ** attempt

            logger.warning(
                "Gemini temporarily unavailable. "
                "Retrying in %s seconds.",
                wait_time
            )

            time.sleep(wait_time)

    raise RuntimeError("Gemini request failed after retries.")
