"""
HTTP API tool for calling public APIs.
"""

import requests
from typing import Any, Dict
from .base_tool import BaseTool
from ..core.models import RequirementsDocument, ToolType


class HTTPAPITool(BaseTool):
    """Tool for making HTTP requests to public APIs."""

    name = "http_api"
    description = "Make HTTP requests to public APIs (e.g., weather, data services)"

    def __init__(self):
        super().__init__()
        # Predefined API endpoints
        self.api_endpoints = {
            "weather": {
                "url": "https://api.open-meteo.com/v1/forecast",
                "description": "Get weather forecast (open-meteo, no API key required)"
            }
        }

    def execute(self, api_name: str, params: Dict = None, **kwargs) -> Dict:
        """
        Execute HTTP API call.

        Args:
            api_name: Name of the API to call (e.g., "weather")
            params: Query parameters for the API
        """
        if api_name not in self.api_endpoints:
            raise ValueError(f"Unknown API: {api_name}. Available: {list(self.api_endpoints.keys())}")

        endpoint = self.api_endpoints[api_name]
        url = endpoint["url"]
        params = params or {}

        try:
            response = requests.get(url, params=params, timeout=10)
            response.raise_for_status()
            return response.json()
        except requests.RequestException as e:
            raise Exception(f"API request failed: {e}")

    def is_applicable(self, requirements: RequirementsDocument) -> bool:
        """Check if tool is applicable to requirements."""
        # Applicable if brief mentions external data, weather, APIs
        keywords = ["weather", "forecast", "temperature", "api", "external data",
                    "real-time", "current", "live"]
        brief_lower = requirements.scope.lower() + " " + " ".join(requirements.must_answer_topics).lower()

        return any(keyword in brief_lower for keyword in keywords)

    def _get_parameters(self) -> Dict:
        """Get parameter schema."""
        return {
            "type": "object",
            "properties": {
                "api_name": {
                    "type": "string",
                    "description": f"Name of API to call. Available: {list(self.api_endpoints.keys())}",
                    "enum": list(self.api_endpoints.keys())
                },
                "params": {
                    "type": "object",
                    "description": "Query parameters for the API",
                    "additionalProperties": True
                }
            },
            "required": ["api_name"]
        }
