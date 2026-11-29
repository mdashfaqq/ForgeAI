"""
Current Date tool for getting the current date and time.
"""

from datetime import datetime, timezone
from typing import Any, Dict
from .base_tool import BaseTool
from ..core.models import RequirementsDocument, ToolType


class CurrentDateTool(BaseTool):
    """Tool for getting the current date and time."""

    name = "current_date"
    description = "Get the current date and time"

    def execute(self, format: str = "iso", timezone_str: str = "UTC", **kwargs) -> str:
        """
        Execute date retrieval.

        Args:
            format: Output format (iso, date, time, datetime)
            timezone_str: Timezone (e.g., UTC, America/New_York)
        """
        try:
            # Get current time
            if timezone_str == "UTC":
                now = datetime.now(timezone.utc)
            else:
                # For simplicity, just use UTC for now
                # Could extend with pytz for timezone support
                now = datetime.now(timezone.utc)

            # Format output
            if format == "iso":
                return now.isoformat()
            elif format == "date":
                return now.strftime("%Y-%m-%d")
            elif format == "time":
                return now.strftime("%H:%M:%S")
            elif format == "datetime":
                return now.strftime("%Y-%m-%d %H:%M:%S")
            else:
                return now.isoformat()

        except Exception as e:
            raise Exception(f"Failed to get current date: {e}")

    def is_applicable(self, requirements: RequirementsDocument) -> bool:
        """Check if tool is applicable to requirements."""
        # Applicable if brief mentions dates, time, deadlines, current information
        keywords = ["date", "time", "today", "now", "current", "deadline", "schedule",
                    "calendar", "upcoming", "expiry", "valid until"]
        brief_lower = requirements.scope.lower() + " " + " ".join(requirements.must_answer_topics).lower()

        return any(keyword in brief_lower for keyword in keywords)

    def _get_parameters(self) -> Dict:
        """Get parameter schema."""
        return {
            "type": "object",
            "properties": {
                "format": {
                    "type": "string",
                    "description": "Output format",
                    "enum": ["iso", "date", "time", "datetime"],
                    "default": "iso"
                },
                "timezone_str": {
                    "type": "string",
                    "description": "Timezone",
                    "default": "UTC"
                }
            },
            "required": []
        }
