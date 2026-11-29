"""
Agent Generator component for creating agent definitions.
"""

from typing import List, Dict
from ..core.base import ComponentBase
from ..core.models import RequirementsDocument, DocumentInfo, AgentDefinition
from ..core.llm_client import get_llm_client
from ..core.document_parser import DocumentParserImpl
from ..tools import registry
from ..core.models import ToolType


class AgentGenerator(ComponentBase):
    """Generates agent definitions from requirements."""

    def __init__(self):
        super().__init__()
        self.llm = get_llm_client()
        self.parser = DocumentParserImpl()

    def execute(
        self,
        requirements: RequirementsDocument,
        documents: List[DocumentInfo]
    ) -> AgentDefinition:
        """
        Execute agent generation.

        Args:
            requirements: Requirements document
            documents: List of parsed documents

        Returns:
            AgentDefinition
        """
        # Generate document context
        document_context = self._generate_document_context(documents)

        # Load prompt
        prompt = self._load_prompt("agent_generator.txt")
        prompt = prompt.format(
            requirements=requirements.model_dump_json(indent=2),
            document_context=document_context
        )

        # Generate the definition as schema-constrained JSON so the model
        # cannot prepend explanatory text that breaks parsing.
        agent_data = self.llm.generate_structured(
            prompt,
            AgentDefinition.model_json_schema()
        )
        agent_def = AgentDefinition.model_validate(agent_data)

        # Validate and fix tool selection
        agent_def = self._validate_tool_selection(agent_def, requirements)

        return agent_def

    def _generate_document_context(self, documents: List[DocumentInfo]) -> str:
        """Generate context about documents."""
        if not documents:
            return "No documents available."

        context = f"Document Context:\n"
        context += f"Total documents: {len(documents)}\n\n"

        for doc in documents:
            context += f"Document: {doc.path}\n"
            context += f"  Type: {doc.type}\n"
            context += f"  Size: {doc.size_bytes} bytes\n"
            if doc.page_count:
                context += f"  Pages: {doc.page_count}\n"
            if doc.key_topics:
                context += f"  Key Topics: {', '.join(doc.key_topics)}\n"
            context += "\n"

        return context

    def _load_prompt(self, prompt_file: str) -> str:
        """Load prompt from file."""
        from pathlib import Path
        prompt_path = Path(__file__).parent.parent.parent / "prompts" / prompt_file
        with open(prompt_path, 'r', encoding='utf-8') as f:
            return f.read()

    def _parse_agent_definition(self, response: str) -> AgentDefinition:
        """Parse agent definition from LLM response."""
        import json

        # Extract JSON
        if "```json" in response:
            response = response.split("```json")[1].split("```")[0].strip()
        elif "```" in response:
            response = response.split("```")[1].split("```")[0].strip()

        start = response.find("{")
        end = response.rfind("}") + 1
        json_str = response[start:end]

        data = json.loads(json_str)

        # Convert tool strings to ToolType enums
        if "tools" in data:
            data["tools"] = [ToolType(t) for t in data["tools"]]

        return AgentDefinition(**data)

    def _validate_tool_selection(
        self,
        agent_def: AgentDefinition,
        requirements: RequirementsDocument
    ) -> AgentDefinition:
        """Validate and fix tool selection."""
        # Get applicable tools based on requirements
        applicable_tools = registry.get_applicable_tools(requirements)

        # Ensure only applicable tools are included
        valid_tools = [t for t in agent_def.tools if t in applicable_tools]

        # If LLM didn't select needed tools, add them
        for tool in applicable_tools:
            if tool not in valid_tools:
                valid_tools.append(tool)

        agent_def.tools = valid_tools

        return agent_def
