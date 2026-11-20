"""AI providers: `none`, `anthropic`, `ollama` (build spec 3 and 7.2)."""

from bububook.ai.base import AIConfigError, AIError, AIProvider
from bububook.core.settings import Settings

__all__ = ["AIConfigError", "AIError", "AIProvider", "build_provider"]


def build_provider(settings: Settings) -> AIProvider:
    """The provider chosen in the settings. Raises AIConfigError when it cannot work."""
    # The SDKs are imported only for the provider that is used.
    if settings.ai_provider == "none":
        from bububook.ai.none_provider import NoneProvider

        return NoneProvider()
    if settings.ai_provider == "anthropic":
        from bububook.ai.anthropic_provider import AnthropicProvider

        return AnthropicProvider(
            api_key=settings.anthropic_api_key.get_secret_value(), model=settings.ai_model
        )
    if settings.ai_provider == "ollama":
        from bububook.ai.ollama_provider import OllamaProvider

        return OllamaProvider(base_url=settings.ollama_base_url, model=settings.ai_model)
    raise AIConfigError("BUBU_AI_PROVIDER harus none, anthropic, atau ollama.")
