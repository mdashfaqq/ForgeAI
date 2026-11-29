"""
Calculator tool for arithmetic operations.
"""

import re
from typing import Any, Dict
from .base_tool import BaseTool
from ..core.models import RequirementsDocument, ToolType


class CalculatorTool(BaseTool):
    """Tool for performing arithmetic calculations."""

    name = "calculator"
    description = "Perform arithmetic calculations (add, subtract, multiply, divide)"

    def execute(self, expression: str, **kwargs) -> float:
        """
        Execute calculation.

        Args:
            expression: Mathematical expression to evaluate (e.g., "2 + 3 * 4")
        """
        # Sanitize expression to only allow safe characters
        allowed_chars = set('0123456789+-*/().')
        sanitized = ''.join(c for c in expression if c in allowed_chars)

        if not sanitized:
            raise ValueError("Invalid expression")

        try:
            # Evaluate the expression
            result = eval(sanitized)
            return float(result)
        except Exception as e:
            raise ValueError(f"Failed to evaluate expression: {e}")

    def is_applicable(self, requirements: RequirementsDocument) -> bool:
        """Check if tool is applicable to requirements."""
        # Applicable if brief mentions calculations, math, numbers
        keywords = ["calculate", "compute", "math", "add", "subtract", "multiply", "divide",
                    "total", "sum", "average", "percentage", "cost", "price", "budget"]
        brief_lower = requirements.scope.lower() + " " + " ".join(requirements.must_answer_topics).lower()

        return any(keyword in brief_lower for keyword in keywords)

    def _get_parameters(self) -> Dict:
        """Get parameter schema."""
        return {
            "type": "object",
            "properties": {
                "expression": {
                    "type": "string",
                    "description": "Mathematical expression to evaluate (e.g., '2 + 3 * 4')"
                }
            },
            "required": ["expression"]
        }
