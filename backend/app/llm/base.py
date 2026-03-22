"""Base LLM provider interface for swappable LLM backends."""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Optional, List, Dict, Any


@dataclass
class LLMResponse:
    """Standard response from LLM provider."""
    content: str
    model: str
    provider: str
    tokens_used: Optional[int] = None
    latency_ms: Optional[float] = None
    raw_response: Optional[Dict[str, Any]] = None


class LLMProvider(ABC):
    """Abstract base class for LLM providers."""
    
    @property
    @abstractmethod
    def provider_name(self) -> str:
        """Return the name of this provider."""
        pass
    
    @property
    @abstractmethod
    def model_name(self) -> str:
        """Return the model being used."""
        pass
    
    @abstractmethod
    async def generate(
        self,
        prompt: str,
        system_prompt: Optional[str] = None,
        temperature: float = 0.7,
        max_tokens: Optional[int] = None,
    ) -> LLMResponse:
        """Generate a response from the LLM.
        
        Args:
            prompt: The user prompt/question
            system_prompt: Optional system instructions
            temperature: Creativity setting (0-1)
            max_tokens: Maximum tokens in response
            
        Returns:
            LLMResponse with the generated content
        """
        pass
    
    @abstractmethod
    async def generate_with_context(
        self,
        prompt: str,
        context: List[Dict[str, str]],
        system_prompt: Optional[str] = None,
        temperature: float = 0.7,
    ) -> LLMResponse:
        """Generate a response with conversation context.
        
        Args:
            prompt: The current user prompt
            context: List of previous messages [{"role": "user/assistant", "content": "..."}]
            system_prompt: Optional system instructions
            temperature: Creativity setting
            
        Returns:
            LLMResponse with the generated content
        """
        pass
    
    @abstractmethod
    async def health_check(self) -> bool:
        """Check if the LLM provider is available.
        
        Returns:
            True if provider is healthy, False otherwise
        """
        pass
