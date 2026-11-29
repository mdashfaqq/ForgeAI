"""
Base tool class and tool registry.
"""

from abc import ABC, abstractmethod
from typing import Any, Dict, List
from ..core.models import RequirementsDocument, ToolType
from ..core.base import Tool


class BaseTool(Tool):
    """Base implementation for all tools."""

    def __init__(self):
        self.name = self.__class__.__name__
        self.description = self.__doc__ or "No description available"

    @abstractmethod
    def execute(self, **kwargs) -> Any:
        """Execute the tool."""
        pass

    @abstractmethod
    def is_applicable(self, requirements: RequirementsDocument) -> bool:
        """Check if tool is applicable to requirements."""
        pass

    def get_schema(self) -> Dict:
        """Get the input schema for this tool."""
        return {
            "name": self.name,
            "description": self.description,
            "parameters": self._get_parameters()
        }

    def _get_parameters(self) -> Dict:
        """Get parameter schema (override in subclasses)."""
        return {
            "type": "object",
            "properties": {},
            "required": []
        }


class ToolRegistry:
    """Registry for available tools."""

    def __init__(self):
        self._tools: Dict[ToolType, BaseTool] = {}

    def register(self, tool_type: ToolType, tool: BaseTool):
        """Register a tool."""
        self._tools[tool_type] = tool

    def get(self, tool_type: ToolType) -> BaseTool:
        """Get a tool by type."""
        if tool_type not in self._tools:
            raise ValueError(f"Tool not registered: {tool_type}")
        return self._tools[tool_type]

    def get_all(self) -> Dict[ToolType, BaseTool]:
        """Get all registered tools."""
        return self._tools.copy()

    def get_applicable_tools(self, requirements: RequirementsDocument) -> List[ToolType]:
        """Get tools applicable to requirements."""
        applicable = []
        for tool_type, tool in self._tools.items():
            if tool.is_applicable(requirements):
                applicable.append(tool_type)
        return applicable

    def list_tools(self) -> List[Dict]:
        """List all tools with their schemas."""
        return [tool.get_schema() for tool in self._tools.values()]


# Global registry instance
registry = ToolRegistry()
