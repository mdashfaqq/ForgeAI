"""
CSV Lookup tool for querying CSV files.
"""

import csv
import os
from typing import Any, Dict, List
from .base_tool import BaseTool
from ..core.models import RequirementsDocument, ToolType


class CSVLookupTool(BaseTool):
    """Tool for looking up data in CSV files."""

    name = "csv_lookup"
    description = "Look up data in CSV files by querying columns and values"

    def __init__(self, csv_path: str = None):
        super().__init__()
        self.csv_path = csv_path
        self.data = []
        self.headers = []
        if csv_path and os.path.exists(csv_path):
            self._load_csv(csv_path)

    def _load_csv(self, csv_path: str):
        """Load CSV file."""
        with open(csv_path, 'r', encoding='utf-8') as f:
            reader = csv.DictReader(f)
            self.headers = reader.fieldnames or []
            self.data = list(reader)

    def execute(self, query: str, column: str = None, value: Any = None, **kwargs) -> List[Dict]:
        """
        Execute CSV lookup.

        Args:
            query: Natural language query describing what to find
            column: Optional specific column to search
            value: Optional specific value to match
        """
        if not self.data:
            return []

        # If column and value provided, do exact match
        if column and value is not None:
            results = [row for row in self.data if str(row.get(column, "")) == str(value)]
            return results

        # Otherwise, do simple keyword search across all columns
        query_lower = query.lower()
        results = []
        for row in self.data:
            row_text = " ".join(str(v) for v in row.values()).lower()
            if query_lower in row_text:
                results.append(row)

        return results

    def is_applicable(self, requirements: RequirementsDocument) -> bool:
        """Check if tool is applicable to requirements."""
        # Applicable if brief mentions data lookup, tables, or structured data
        keywords = ["lookup", "search", "find", "data", "table", "catalog", "inventory", "list"]
        brief_lower = requirements.scope.lower() + " " + " ".join(requirements.must_answer_topics).lower()

        return any(keyword in brief_lower for keyword in keywords)

    def _get_parameters(self) -> Dict:
        """Get parameter schema."""
        return {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "Natural language query describing what to find"
                },
                "column": {
                    "type": "string",
                    "description": "Optional specific column to search"
                },
                "value": {
                    "type": "string",
                    "description": "Optional specific value to match"
                }
            },
            "required": ["query"]
        }
