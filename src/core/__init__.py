"""Core modules for ForgeAI."""

from .models import *
from .config import settings
from .base import *
from .llm_client import OllamaClient, OpenAIClient, HuggingFaceClient, get_llm_client
from .embedding_client import OllamaEmbeddingClient, SentenceTransformerClient, get_embedding_client

__all__ = [
    # Models
    "RequirementsDocument",
    "AgentDefinition",
    "EvaluationSet",
    "TestCase",
    "Scorecard",
    "IterationLog",
    "QualityReport",
    "GroundabilityReport",
    "DocumentInfo",
    "Brief",
    "FailureType",
    "TestCaseType",
    "ToolType",
    "RetrievalConfig",
    "OutputContract",
    "ExpectedResult",
    "ActualResult",
    "IterationChange",
    # Config
    "settings",
    # Base classes
    "ComponentBase",
    "LLMClient",
    "EmbeddingClient",
    "DocumentParser",
    "Tool",
    "Evaluator",
    "Optimizer",
    # Clients
    "OllamaClient",
    "OpenAIClient",
    "HuggingFaceClient",
    "get_llm_client",
    "OllamaEmbeddingClient",
    "SentenceTransformerClient",
    "get_embedding_client",
]
