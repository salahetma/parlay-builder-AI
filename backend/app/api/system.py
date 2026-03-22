"""System API endpoints for health checks and configuration."""

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from typing import Dict

from app.config import get_settings
from app.llm import get_llm_provider, get_available_providers, switch_provider
from app.services import OddsAPIService

router = APIRouter(prefix="/system", tags=["system"])


class HealthResponse(BaseModel):
    """Health check response."""
    status: str
    llm_provider: str
    llm_model: str
    llm_available: bool
    odds_api_configured: bool


class LLMStatusResponse(BaseModel):
    """LLM status response."""
    current_provider: str
    current_model: str
    available_providers: Dict[str, bool]


@router.get("/health", response_model=HealthResponse)
async def health_check():
    """Check system health."""
    settings = get_settings()
    
    # Check LLM availability
    llm_available = False
    try:
        llm = get_llm_provider()
        llm_available = await llm.health_check()
    except Exception:
        pass
    
    return HealthResponse(
        status="healthy" if llm_available else "degraded",
        llm_provider=settings.llm_provider,
        llm_model=settings.ollama_model if settings.llm_provider == "ollama" else settings.groq_model,
        llm_available=llm_available,
        odds_api_configured=bool(settings.odds_api_key),
    )


@router.get("/llm/status", response_model=LLMStatusResponse)
async def get_llm_status():
    """Get LLM provider status."""
    llm = get_llm_provider()
    available = await get_available_providers()
    
    return LLMStatusResponse(
        current_provider=llm.provider_name,
        current_model=llm.model_name,
        available_providers=available,
    )


@router.post("/llm/switch")
async def switch_llm_provider(
    provider: str,
):
    """Switch between LLM providers (ollama/groq).
    
    Use this if local Ollama is too slow and you have Groq API key configured.
    """
    if provider not in ["ollama", "groq"]:
        raise HTTPException(status_code=400, detail="Provider must be 'ollama' or 'groq'")
    
    try:
        new_llm = await switch_provider(provider)
        
        # Test new provider
        is_healthy = await new_llm.health_check()
        
        if not is_healthy:
            raise HTTPException(
                status_code=503,
                detail=f"Provider '{provider}' is not available. Make sure it's running/configured.",
            )
        
        return {
            "message": f"Switched to {provider}",
            "provider": new_llm.provider_name,
            "model": new_llm.model_name,
        }
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/quota")
async def get_api_quota():
    """Get remaining API quota for The-Odds-API."""
    settings = get_settings()
    
    if not settings.odds_api_key:
        return {"error": "Odds API key not configured"}
    
    try:
        service = OddsAPIService()
        # This call doesn't cost quota
        await service.get_sports()
        await service.close()
        
        return {
            "requests_remaining": service.requests_remaining,
            "provider": "the-odds-api",
            "plan": "free" if service.requests_remaining and service.requests_remaining <= 500 else "paid",
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/config")
async def get_config():
    """Get current configuration (safe values only)."""
    settings = get_settings()
    
    return {
        "llm_provider": settings.llm_provider,
        "ollama_model": settings.ollama_model,
        "groq_model": settings.groq_model,
        "ollama_url": settings.ollama_base_url,
        "odds_api_configured": bool(settings.odds_api_key),
        "groq_configured": bool(settings.groq_api_key),
        "refresh_intervals": {
            "odds": settings.odds_refresh_interval,
            "stats": settings.stats_refresh_interval,
        },
    }
