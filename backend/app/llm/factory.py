"""Factory for creating LLM providers based on configuration."""

from typing import Optional
from .base import LLMProvider
from .ollama_provider import OllamaProvider
from .groq_provider import GroqProvider
from app.config import get_settings


_provider_instance: Optional[LLMProvider] = None


def get_llm_provider(force_provider: Optional[str] = None) -> LLMProvider:
    """Get the configured LLM provider.
    
    Args:
        force_provider: Override config to use specific provider ("ollama" or "groq")
        
    Returns:
        LLMProvider instance (cached singleton)
    """
    global _provider_instance
    
    settings = get_settings()
    provider_type = force_provider or settings.llm_provider
    
    # Return cached instance if same provider type
    if _provider_instance and _provider_instance.provider_name == provider_type:
        return _provider_instance
    
    # Create new provider
    if provider_type == "ollama":
        _provider_instance = OllamaProvider()
    elif provider_type == "groq":
        _provider_instance = GroqProvider()
    else:
        raise ValueError(f"Unknown LLM provider: {provider_type}. Use 'ollama' or 'groq'")
    
    return _provider_instance


async def switch_provider(provider_type: str) -> LLMProvider:
    """Switch to a different LLM provider at runtime.
    
    Args:
        provider_type: "ollama" or "groq"
        
    Returns:
        New LLMProvider instance
    """
    global _provider_instance
    
    # Close existing provider if any
    if _provider_instance:
        await _provider_instance.close()
        _provider_instance = None
    
    return get_llm_provider(force_provider=provider_type)


async def get_available_providers() -> dict:
    """Check which providers are available.
    
    Returns:
        Dict with provider names and their availability status
    """
    settings = get_settings()
    availability = {}
    
    # Check Ollama
    try:
        ollama = OllamaProvider()
        availability["ollama"] = await ollama.health_check()
        await ollama.close()
    except Exception:
        availability["ollama"] = False
    
    # Check Groq (only if API key is set)
    if settings.groq_api_key:
        try:
            groq = GroqProvider()
            availability["groq"] = await groq.health_check()
            await groq.close()
        except Exception:
            availability["groq"] = False
    else:
        availability["groq"] = False
    
    return availability
