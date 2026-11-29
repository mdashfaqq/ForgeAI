"""
Configuration for ForgeAI system.
"""

from pydantic_settings import BaseSettings, SettingsConfigDict
from typing import Literal, Optional
import os
from dotenv import load_dotenv

# Load .env file explicitly
load_dotenv()


class Settings(BaseSettings):
    """Application settings."""

    # Model settings
    llm_provider: Literal["auto", "ollama", "huggingface", "openai"] = "auto"
    primary_model: str = "mistralai/Mistral-7B-Instruct-v0.2"
    judge_model: str = "mistralai/Mistral-7B-Instruct-v0.2"
    embedding_model: str = "all-MiniLM-L6-v2"

    # Hugging Face settings (free, no local setup)
    huggingface_api_token: Optional[str] = None

    # Ollama settings (for local models)
    ollama_base_url: str = "http://localhost:11434"
    ollama_request_timeout: int = 600
    ollama_num_ctx: int = 4096
    ollama_num_predict: int = 2048
    ollama_keep_alive: str = "10m"

    # OpenAI settings (fallback)
    openai_api_key: Optional[str] = None
    openai_model: str = "gpt-4o-mini"

    # Evaluation settings
    max_iterations: int = 3
    fast_eval_case_count: int = 20
    min_test_cases: int = 20
    judge_count: int = 3
    confidence_threshold: float = 0.7

    # Retrieval settings
    default_chunk_size: int = 512
    default_chunk_overlap: int = 50
    default_top_k: int = 5

    # Budget settings (stretch goal)
    max_tokens_per_run: Optional[int] = None
    max_latency_seconds: Optional[int] = None

    # File paths
    data_dir: str = "data"
    artifacts_dir: str = "artifacts"
    prompts_dir: str = "prompts"

    # Tool settings
    enable_tools: bool = True

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore"
    )


# Global settings instance
settings = Settings()
