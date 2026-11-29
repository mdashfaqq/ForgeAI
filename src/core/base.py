"""
Base classes and interfaces for ForgeAI components.
"""

from abc import ABC, abstractmethod
from typing import Any, Dict, Optional
from .models import (
    Brief, RequirementsDocument, AgentDefinition,
    EvaluationSet, TestCase, Scorecard, IterationLog,
    GroundabilityReport, DocumentInfo
)


class ComponentBase(ABC):
    """Base class for all ForgeAI components."""

    def __init__(self, config: Optional[Dict[str, Any]] = None):
        self.config = config or {}

    @abstractmethod
    def execute(self, *args, **kwargs) -> Any:
        """Execute the component's main logic."""
        pass


class LLMClient(ABC):
    """Abstract base for LLM clients."""

    @abstractmethod
    def generate(self, prompt: str, **kwargs) -> str:
        """Generate text from prompt."""
        pass

    @abstractmethod
    def generate_structured(self, prompt: str, schema: Dict) -> Dict:
        """Generate structured output from prompt."""
        pass


class EmbeddingClient(ABC):
    """Abstract base for embedding clients."""

    @abstractmethod
    def embed(self, text: str) -> list:
        """Generate embedding for text."""
        pass

    @abstractmethod
    def embed_batch(self, texts: list) -> list:
        """Generate embeddings for batch of texts."""
        pass


class DocumentParser(ABC):
    """Abstract base for document parsers."""

    @abstractmethod
    def parse(self, file_path: str) -> DocumentInfo:
        """Parse document and extract info."""
        pass

    @abstractmethod
    def extract_text(self, file_path: str) -> str:
        """Extract raw text from document."""
        pass

    @abstractmethod
    def chunk(self, text: str, chunk_size: int, overlap: int) -> list:
        """Chunk text into pieces."""
        pass


class Tool(ABC):
    """Abstract base for tools."""

    name: str
    description: str

    @abstractmethod
    def execute(self, **kwargs) -> Any:
        """Execute the tool."""
        pass

    @abstractmethod
    def is_applicable(self, requirements: RequirementsDocument) -> bool:
        """Check if tool is applicable to requirements."""
        pass


class Evaluator(ABC):
    """Abstract base for evaluators."""

    @abstractmethod
    def evaluate(self, test_case: TestCase, agent_definition: AgentDefinition) -> Dict:
        """Evaluate a single test case."""
        pass

    @abstractmethod
    def score(self, results: list) -> Scorecard:
        """Score all evaluation results."""
        pass


class Optimizer(ABC):
    """Abstract base for optimizers."""

    @abstractmethod
    def optimize(self, agent: AgentDefinition, eval_results: list) -> tuple[AgentDefinition, IterationLog]:
        """Optimize agent based on evaluation results."""
        pass
