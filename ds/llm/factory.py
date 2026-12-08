"""One place that builds chat models, so tests can swap in a fake.

Models are created lazily (on first use), so importing a module never needs a
running Ollama server.
"""
import sys
from functools import lru_cache

from langchain_core.language_models import BaseChatModel

from config.settings import settings
from ds.llm.ollama import OllamaLLM


@lru_cache
def get_llm(purpose: str = "default") -> BaseChatModel:
    """Return the chat model for a purpose: "default" or "email"."""
    if settings.current_llm not in ("", "ollama"):
        print(f"Warning: LLM '{settings.current_llm}' not implemented. Falling back to Ollama.", file=sys.stderr)

    model_name = (
        settings.ollama_email_model_name if purpose == "email" else settings.ollama_model_name
    )
    return OllamaLLM(
        model_name=model_name,
        temperature=settings.ollama_temperature,
        base_url=settings.ollama_base_url,
    ).model
