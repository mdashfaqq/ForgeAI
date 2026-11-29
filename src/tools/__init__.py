"""Tools module for ForgeAI."""

from .base_tool import BaseTool, ToolRegistry, registry
from .csv_lookup_tool import CSVLookupTool
from .calculator_tool import CalculatorTool
from .http_api_tool import HTTPAPITool
from .current_date_tool import CurrentDateTool

from ..core.models import ToolType


def initialize_registry():
    """Initialize the tool registry with all available tools."""
    registry.register(ToolType.CSV_LOOKUP, CSVLookupTool())
    registry.register(ToolType.CALCULATOR, CalculatorTool())
    registry.register(ToolType.HTTP_API, HTTPAPITool())
    registry.register(ToolType.CURRENT_DATE, CurrentDateTool())


# Auto-initialize on import
initialize_registry()


__all__ = [
    "BaseTool",
    "ToolRegistry",
    "registry",
    "CSVLookupTool",
    "CalculatorTool",
    "HTTPAPITool",
    "CurrentDateTool",
    "initialize_registry",
]
