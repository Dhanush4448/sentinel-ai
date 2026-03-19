from __future__ import annotations

from langchain_google_genai import ChatGoogleGenerativeAI

from core.config.settings import Settings


def build_gemini_chat(settings: Settings) -> ChatGoogleGenerativeAI:
    """
    Build the Gemini chat model (Gemini 1.5 Flash by default).
    """

    if not settings.gemini_api_key:
        raise ValueError("Missing GEMINI_API_KEY in environment.")

    return ChatGoogleGenerativeAI(
        model=settings.gemini_model,
        google_api_key=settings.gemini_api_key,
        temperature=0.1,
    )

