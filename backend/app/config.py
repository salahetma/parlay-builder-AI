"""Application configuration using pydantic-settings."""

from pydantic_settings import BaseSettings
from functools import lru_cache


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""
    
    # API Keys
    odds_api_key: str = ""
    
    # LLM Configuration
    llm_provider: str = "ollama"  # "ollama" or "groq"
    
    # Ollama settings
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "deepseek-r1:8b"
    
    # Groq settings
    groq_api_key: str = ""
    groq_model: str = "llama-3.3-70b-versatile"
    
    # Multi-model consensus settings
    # Using Groq models verified to work as of Jan 2026
    consensus_models: list[str] = [
        "llama-3.3-70b-versatile",      # Best quality, confirmed working
        "llama-3.1-8b-instant",          # Fast, confirmed working  
        "llama-3.2-90b-vision-preview",  # Large model
        "llama-3.2-11b-vision-preview",  # Medium vision model
        "llama-3.2-3b-preview",          # Small fast model
        "llama-3.2-1b-preview",          # Smallest, fastest
    ]
    decision_model: str = "llama-3.3-70b-versatile"  # Model to review similar legs
    consensus_threshold: int = 3  # Minimum agreement (out of 6) to include parlay
    consensus_timeout: int = 90  # Timeout per model in seconds
    
    # Database
    database_url: str = "sqlite+aiosqlite:///./parlay_builder.db"
    
    # Data refresh intervals (minutes)
    odds_refresh_interval: int = 60
    stats_refresh_interval: int = 360
    
    # Logging
    log_level: str = "INFO"  # DEBUG, INFO, WARNING, ERROR, CRITICAL
    
    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"


@lru_cache()
def get_settings() -> Settings:
    """Get cached settings instance."""
    return Settings()
