"""Groq LLM provider for fast cloud inference (fallback option)."""

import time
from typing import Optional, List, Dict, Any
import httpx

from .base import LLMProvider, LLMResponse
from app.config import get_settings


class GroqProvider(LLMProvider):
    """Groq provider for fast cloud LLM inference."""
    
    BASE_URL = "https://api.groq.com/openai/v1"
    
    def __init__(
        self,
        api_key: Optional[str] = None,
        model: Optional[str] = None,
    ):
        settings = get_settings()
        self.api_key = api_key or settings.groq_api_key
        self.model = model or settings.groq_model
        
        if not self.api_key:
            raise ValueError("Groq API key is required. Set GROQ_API_KEY in .env")
        
        self._client = httpx.AsyncClient(
            base_url=self.BASE_URL,
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
            },
            timeout=120.0,
        )
    
    @property
    def provider_name(self) -> str:
        return "groq"
    
    @property
    def model_name(self) -> str:
        return self.model
    
    async def generate(
        self,
        prompt: str,
        system_prompt: Optional[str] = None,
        temperature: float = 0.7,
        max_tokens: Optional[int] = None,
    ) -> LLMResponse:
        """Generate a response using Groq API (OpenAI-compatible)."""
        start_time = time.time()
        
        messages = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": prompt})
        
        payload = {
            "model": self.model,
            "messages": messages,
            "temperature": temperature,
        }
        
        if max_tokens:
            payload["max_tokens"] = max_tokens
        
        response = await self._client.post("/chat/completions", json=payload)
        response.raise_for_status()
        
        data = response.json()
        latency_ms = (time.time() - start_time) * 1000
        
        return LLMResponse(
            content=data["choices"][0]["message"]["content"],
            model=self.model,
            provider="groq",
            tokens_used=data.get("usage", {}).get("total_tokens"),
            latency_ms=latency_ms,
            raw_response=data,
        )
    
    async def generate_with_context(
        self,
        prompt: str,
        context: List[Dict[str, str]],
        system_prompt: Optional[str] = None,
        temperature: float = 0.7,
    ) -> LLMResponse:
        """Generate a response with conversation history."""
        start_time = time.time()
        
        messages = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        
        # Add conversation history
        messages.extend(context)
        
        # Add current prompt
        messages.append({"role": "user", "content": prompt})
        
        payload = {
            "model": self.model,
            "messages": messages,
            "temperature": temperature,
        }
        
        response = await self._client.post("/chat/completions", json=payload)
        response.raise_for_status()
        
        data = response.json()
        latency_ms = (time.time() - start_time) * 1000
        
        return LLMResponse(
            content=data["choices"][0]["message"]["content"],
            model=self.model,
            provider="groq",
            tokens_used=data.get("usage", {}).get("total_tokens"),
            latency_ms=latency_ms,
            raw_response=data,
        )
    
    async def health_check(self) -> bool:
        """Check if Groq API is accessible."""
        try:
            # Simple API check with minimal tokens
            response = await self._client.post(
                "/chat/completions",
                json={
                    "model": self.model,
                    "messages": [{"role": "user", "content": "hi"}],
                    "max_tokens": 5,
                }
            )
            return response.status_code == 200
        except Exception:
            return False
    
    async def close(self):
        """Close the HTTP client."""
        await self._client.aclose()
