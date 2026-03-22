"""Ollama LLM provider for local DeepSeek inference."""

import logging
import time
from typing import Optional, List, Dict, Any
import httpx

from .base import LLMProvider, LLMResponse
from app.config import get_settings

logger = logging.getLogger(__name__)


class OllamaProvider(LLMProvider):
    """Ollama provider for running local LLMs like DeepSeek."""
    
    def __init__(
        self,
        base_url: Optional[str] = None,
        model: Optional[str] = None,
    ):
        settings = get_settings()
        self.base_url = base_url or settings.ollama_base_url
        self.model = model or settings.ollama_model
        self._client = httpx.AsyncClient(base_url=self.base_url, timeout=600.0)  # 10 min timeout for slow models
    
    @property
    def provider_name(self) -> str:
        return "ollama"
    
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
        """Generate a response using Ollama API."""
        logger.info(f"🤖 Generating response with Ollama ({self.model})")
        logger.debug(f"Prompt length: {len(prompt)} chars, Temperature: {temperature}")
        
        start_time = time.time()
        
        messages = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": prompt})
        
        payload = {
            "model": self.model,
            "messages": messages,
            "stream": False,
            "options": {
                "temperature": temperature,
            }
        }
        
        if max_tokens:
            payload["options"]["num_predict"] = max_tokens
        
        try:
            response = await self._client.post("/api/chat", json=payload)
            response.raise_for_status()
            
            data = response.json()
            latency_ms = (time.time() - start_time) * 1000
            
            logger.info(f"✅ Ollama response received in {latency_ms:.0f}ms ({data.get('eval_count', 0)} tokens)")
            
            return LLMResponse(
                content=data["message"]["content"],
                model=self.model,
                provider="ollama",
                tokens_used=data.get("eval_count"),
                latency_ms=latency_ms,
                raw_response=data,
            )
        except httpx.HTTPError as e:
            logger.error(f"❌ Ollama HTTP error: {str(e)}")
            raise
        except Exception as e:
            logger.error(f"❌ Ollama generation error: {str(e)}")
            raise
    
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
            "stream": False,
            "options": {
                "temperature": temperature,
            }
        }
        
        response = await self._client.post("/api/chat", json=payload)
        response.raise_for_status()
        
        data = response.json()
        latency_ms = (time.time() - start_time) * 1000
        
        return LLMResponse(
            content=data["message"]["content"],
            model=self.model,
            provider="ollama",
            tokens_used=data.get("eval_count"),
            latency_ms=latency_ms,
            raw_response=data,
        )
    
    async def health_check(self) -> bool:
        """Check if Ollama is running and model is available."""
        try:
            # Check if Ollama is running
            response = await self._client.get("/api/tags")
            if response.status_code != 200:
                return False
            
            # Check if our model is available
            data = response.json()
            available_models = [m["name"] for m in data.get("models", [])]
            
            # Check for exact match or partial match (model:tag format)
            model_base = self.model.split(":")[0]
            return any(
                self.model in m or model_base in m 
                for m in available_models
            )
        except Exception:
            return False
    
    async def pull_model(self) -> bool:
        """Pull the model if not available."""
        try:
            payload = {"name": self.model, "stream": False}
            response = await self._client.post("/api/pull", json=payload, timeout=600.0)
            return response.status_code == 200
        except Exception:
            return False
    
    async def close(self):
        """Close the HTTP client."""
        await self._client.aclose()
