"""
LLM client implementation supporting Ollama, OpenAI, and Hugging Face.
"""

import json
import requests
from typing import Dict, Any, Optional, List
from .base import LLMClient
from .config import settings


class OllamaClient(LLMClient):
    """Ollama client for local models."""

    def __init__(self, base_url: str = None, model: str = None):
        self.base_url = base_url or settings.ollama_base_url
        self.model = model or settings.primary_model

    def generate(self, prompt: str, **kwargs) -> str:
        """Generate text from prompt."""
        url = f"{self.base_url}/api/generate"
        payload = {
            "model": self.model,
            "prompt": prompt,
            "stream": True,
            "keep_alive": settings.ollama_keep_alive,
            **kwargs
        }

        try:
            with requests.post(
                url,
                json=payload,
                stream=True,
                timeout=(5, settings.ollama_request_timeout)
            ) as response:
                response.raise_for_status()
                chunks = []
                for line in response.iter_lines(decode_unicode=True):
                    if not line:
                        continue
                    try:
                        result = json.loads(line)
                    except json.JSONDecodeError as error:
                        raise RuntimeError("Ollama returned an invalid streaming response.") from error
                    if result.get("error"):
                        raise RuntimeError(f"Ollama generation failed: {result['error']}")
                    chunks.append(result.get("response", ""))
                return "".join(chunks)
        except requests.RequestException as e:
            raise Exception(f"Ollama request failed: {e}")

    def generate_structured(self, prompt: str, schema: Dict) -> Dict:
        """Generate structured output from prompt."""
        # Add JSON format instruction to prompt
        json_prompt = f"""{prompt}

You must respond with valid JSON matching this schema:
{json.dumps(schema, indent=2)}

Respond with ONLY the JSON, no other text."""

        response = self.generate(
            json_prompt,
            format=schema,
            options={
                "temperature": 0,
                "num_ctx": settings.ollama_num_ctx,
                "num_predict": settings.ollama_num_predict,
            }
        )

        try:
            # Try to extract JSON from response
            if "```json" in response:
                response = response.split("```json")[1].split("```")[0].strip()
            elif "```" in response:
                response = response.split("```")[1].split("```")[0].strip()

            return json.loads(response)
        except json.JSONDecodeError as e:
            # Fallback: try to fix common JSON issues
            try:
                # Remove trailing commas, fix quotes, etc.
                cleaned = response.strip()
                if not cleaned.startswith("{"):
                    cleaned = "{" + cleaned
                if not cleaned.endswith("}"):
                    cleaned = cleaned + "}"
                return json.loads(cleaned)
            except json.JSONDecodeError as fallback_error:
                raise ValueError(
                    f"Failed to parse Ollama structured response: {fallback_error}. "
                    f"Response was: {response[:500]!r}"
                ) from e


class OpenAIClient(LLMClient):
    """OpenAI client for cloud models."""

    def __init__(self, api_key: str = None, model: str = None):
        try:
            import openai
            self.client = openai.OpenAI(api_key=api_key or settings.openai_api_key)
        except ImportError:
            raise Exception("OpenAI package not installed. Install with: pip install openai")

        self.model = model or settings.openai_model

    def generate(self, prompt: str, **kwargs) -> str:
        """Generate text from prompt."""
        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[{"role": "user", "content": prompt}],
                **kwargs
            )
            return response.choices[0].message.content
        except Exception as e:
            raise Exception(f"OpenAI request failed: {e}")

    def generate_structured(self, prompt: str, schema: Dict) -> Dict:
        """Generate structured output from prompt."""
        try:
            json_prompt = f"""{prompt}

Return one JSON object that satisfies this schema:
{json.dumps(schema, indent=2)}
"""
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[{"role": "user", "content": json_prompt}],
                response_format={"type": "json_object"},
                temperature=0,
            )
            content = response.choices[0].message.content
            if not content:
                raise ValueError("OpenAI returned an empty structured response.")
            data = json.loads(content)
            if not isinstance(data, dict):
                raise ValueError("OpenAI structured response must be a JSON object.")
            return data
        except Exception as e:
            raise Exception(f"OpenAI structured generation failed: {e}")


class HuggingFaceClient(LLMClient):
    """Hugging Face Inference API client."""

    def __init__(self, api_key: str = None, model: str = None):
        try:
            from huggingface_hub import InferenceClient
            self.client = InferenceClient(token=api_key or settings.huggingface_api_token)
        except ImportError:
            raise Exception("huggingface_hub not installed. Install with: pip install huggingface_hub")

        self.model = model or settings.primary_model

    def generate(self, prompt: str, **kwargs) -> str:
        """Generate text from prompt."""
        try:
            response = self.client.chat_completion(
                messages=[{"role": "user", "content": prompt}],
                model=self.model,
                max_tokens=512,
                temperature=0.7,
                **kwargs
            )
            content = response.choices[0].message.content
            if not content:
                raise ValueError("Hugging Face returned an empty completion.")
            return content
        except Exception as e:
            raise RuntimeError(
                f"Hugging Face request failed ({type(e).__name__}): {e!r}"
            ) from e

    def generate_structured(self, prompt: str, schema: Dict) -> Dict:
        """Generate structured output from prompt."""
        # Add JSON format instruction to prompt
        json_prompt = f"""{prompt}

You must respond with valid JSON matching this schema:
{json.dumps(schema, indent=2)}

Respond with ONLY the JSON, no other text."""

        response = self.generate(json_prompt)

        try:
            # Try to extract JSON from response
            if "```json" in response:
                response = response.split("```json")[1].split("```")[0].strip()
            elif "```" in response:
                response = response.split("```")[1].split("```")[0].strip()

            return json.loads(response)
        except json.JSONDecodeError as e:
            # Fallback: try to fix common JSON issues
            try:
                cleaned = response.strip()
                if not cleaned.startswith("{"):
                    cleaned = "{" + cleaned
                if not cleaned.endswith("}"):
                    cleaned = cleaned + "}"
                return json.loads(cleaned)
            except:
                raise Exception(f"Failed to parse JSON response: {e}")


def get_llm_client() -> LLMClient:
    """Get appropriate LLM client based on configuration."""
    provider = settings.llm_provider

    if provider == "ollama":
        try:
            response = requests.get(f"{settings.ollama_base_url}/api/tags", timeout=5)
            response.raise_for_status()
        except requests.RequestException as e:
            raise RuntimeError(
                f"Ollama is selected but unavailable at {settings.ollama_base_url}. "
                "Start Ollama and try again."
            ) from e

        installed_models = {model["name"] for model in response.json().get("models", [])}
        if settings.primary_model not in installed_models:
            raise RuntimeError(
                f"Ollama model '{settings.primary_model}' is not installed. "
                f"Run: ollama pull {settings.primary_model}"
            )
        return OllamaClient()

    if provider == "huggingface":
        if not settings.huggingface_api_token:
            raise RuntimeError("Hugging Face is selected but HUGGINGFACE_API_TOKEN is not configured.")
        return HuggingFaceClient()

    if provider == "openai":
        if not settings.openai_api_key:
            raise RuntimeError("OpenAI is selected but OPENAI_API_KEY is not configured.")
        return OpenAIClient()

    # Try Hugging Face first (free, no local setup)
    if settings.huggingface_api_token:
        try:
            return HuggingFaceClient()
        except:
            pass

    # Try Ollama (local, free)
    try:
        # Check if Ollama is available
        response = requests.get(f"{settings.ollama_base_url}/api/tags", timeout=5)
        if response.status_code == 200:
            return OllamaClient()
    except:
        pass

    # Fallback to OpenAI if API key is available
    if settings.openai_api_key:
        return OpenAIClient()

    raise Exception("No LLM client available. Please configure Hugging Face, Ollama, or OpenAI API key.")
