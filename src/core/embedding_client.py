"""
Embedding client implementation supporting local and cloud models.
"""

import requests
from typing import List
from .base import EmbeddingClient
from .config import settings


class OllamaEmbeddingClient(EmbeddingClient):
    """Ollama client for embeddings."""

    def __init__(self, base_url: str = None, model: str = None):
        self.base_url = base_url or settings.ollama_base_url
        self.model = model or settings.embedding_model

    def embed(self, text: str) -> list:
        """Generate embedding for text."""
        url = f"{self.base_url}/api/embeddings"
        payload = {
            "model": self.model,
            "prompt": text
        }

        try:
            response = requests.post(url, json=payload, timeout=60)
            response.raise_for_status()
            result = response.json()
            return result.get("embedding", [])
        except requests.RequestException as e:
            raise Exception(f"Ollama embedding request failed: {e}")

    def embed_batch(self, texts: list) -> list:
        """Generate embeddings for batch of texts."""
        return [self.embed(text) for text in texts]


class SentenceTransformerClient(EmbeddingClient):
    """SentenceTransformers client for local embeddings."""

    def __init__(self, model_name: str = None):
        try:
            from sentence_transformers import SentenceTransformer
            self.model = SentenceTransformer(model_name or settings.embedding_model)
        except ImportError:
            raise Exception("sentence-transformers not installed. Install with: pip install sentence-transformers")

    def embed(self, text: str) -> list:
        """Generate embedding for text."""
        return self.model.encode(text).tolist()

    def embed_batch(self, texts: list) -> list:
        """Generate embeddings for batch of texts."""
        return self.model.encode(texts).tolist()


def get_embedding_client() -> EmbeddingClient:
    """Get appropriate embedding client based on configuration."""
    # Try SentenceTransformers first (fast, local)
    try:
        return SentenceTransformerClient()
    except:
        pass

    # Fallback to Ollama
    try:
        return OllamaEmbeddingClient()
    except:
        pass

    raise Exception("No embedding client available. Please install sentence-transformers or configure Ollama.")
