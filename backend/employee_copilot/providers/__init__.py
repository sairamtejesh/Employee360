from django.conf import settings

from .groq_provider import GroqProvider
from .offline_provider import OfflineProvider
from .ollama_provider import OllamaProvider


def get_ai_provider():
    provider = getattr(settings, "AI_PROVIDER", "ollama").strip().lower()
    if provider == "groq":
        return GroqProvider()
    if provider == "ollama":
        return OllamaProvider()
    if provider in {"offline", "free", "local"}:
        return OfflineProvider()
    raise RuntimeError(f"Unsupported AI provider: {provider}")
