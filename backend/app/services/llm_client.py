from functools import lru_cache

from langchain_google_genai import ChatGoogleGenerativeAI

from app.config import settings


class MissingAPIKeyError(RuntimeError):
    """Raised when an LLM-backed operation is requested without credentials."""


@lru_cache(maxsize=1)
def get_llm():
    if not settings.GOOGLE_API_KEY:
        raise MissingAPIKeyError(
            "GOOGLE_API_KEY is not configured. Add it to backend/.env."
        )

    return ChatGoogleGenerativeAI(
        model=settings.GEMINI_MODEL,
        google_api_key=settings.GOOGLE_API_KEY
    )
