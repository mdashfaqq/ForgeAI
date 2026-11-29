"""
Intake Interviewer component for gathering requirements.
"""

import os
from pathlib import Path
from typing import Dict, List, Optional
from ..core.base import ComponentBase
from ..core.models import Brief, RequirementsDocument, DocumentInfo
from ..core.llm_client import get_llm_client
from ..core.document_parser import DocumentParserImpl


class IntakeInterviewer(ComponentBase):
    """Interviews the requester to gather requirements."""

    def __init__(self, max_questions: int = 5):
        super().__init__()
        self.max_questions = max_questions
        self.llm = get_llm_client()
        self.parser = DocumentParserImpl()

    def execute(self, brief: Brief, interactive: bool = True) -> RequirementsDocument:
        """
        Execute intake interview.

        Args:
            brief: User brief
            interactive: Whether to ask questions interactively

        Returns:
            RequirementsDocument
        """
        # Parse documents
        documents = self._parse_document_folder(brief.document_folder)
        document_summary = self._generate_document_summary(documents)

        # Load prompt
        prompt = self._load_prompt("intake_interviewer.txt")
        prompt = prompt.format(
            brief=brief.text,
            document_summary=document_summary
        )

        if interactive:
            # Interactive mode: ask questions
            requirements = self._conduct_interview(prompt, brief)
        else:
            # Non-interactive: generate directly from brief
            requirements = self._generate_requirements(prompt)

        return requirements

    def _parse_document_folder(self, folder_path: str) -> List[DocumentInfo]:
        """Parse all documents in folder."""
        documents = []
        folder = Path(folder_path)

        if not folder.exists():
            raise FileNotFoundError(f"Document folder not found: {folder_path}")

        for file_path in folder.iterdir():
            if file_path.is_file():
                try:
                    doc_info = self.parser.parse(str(file_path))
                    documents.append(doc_info)
                except Exception as e:
                    print(f"Warning: Failed to parse {file_path}: {e}")

        return documents

    def _generate_document_summary(self, documents: List[DocumentInfo]) -> str:
        """Generate summary of documents."""
        if not documents:
            return "No documents found."

        summary = f"Found {len(documents)} documents:\n"
        for doc in documents:
            summary += f"- {doc.path} ({doc.type}, {doc.size_bytes} bytes)\n"
            if doc.key_topics:
                summary += f"  Key topics: {', '.join(doc.key_topics[:5])}\n"

        return summary

    def _load_prompt(self, prompt_file: str) -> str:
        """Load prompt from file."""
        prompt_path = Path(__file__).parent.parent.parent / "prompts" / prompt_file
        with open(prompt_path, 'r', encoding='utf-8') as f:
            return f.read()

    def _conduct_interview(self, prompt: str, brief: Brief) -> RequirementsDocument:
        """Conduct interactive interview."""
        clarifying_questions = []

        for i in range(self.max_questions):
            # Get LLM response
            response = self.llm.generate(prompt + "\n\nYour response:")

            # Check if it's a question or final requirements
            if self._is_final_requirements(response):
                # Parse and return
                return self._parse_requirements(response)

            # It's a question - ask user
            question = self._extract_question(response)
            print(f"\nQuestion {i+1}/{self.max_questions}: {question}")
            answer = input("Your answer: ")

            clarifying_questions.append({
                "question": question,
                "answer": answer
            })

            # Add to prompt for next iteration
            prompt += f"\n\nQ: {question}\nA: {answer}"

        # After max questions, generate final requirements
        final_prompt = prompt + "\n\nPlease generate the final requirements document now."
        response = self.llm.generate(final_prompt)
        return self._parse_requirements(response)

    def _generate_requirements(self, prompt: str) -> RequirementsDocument:
        """Generate requirements without interaction."""
        prompt += (
            "\n\nThis build is non-interactive. Do not ask questions. "
            "Generate the final requirements document now as a JSON object "
            "matching the schema exactly. Return no prose or markdown."
        )
        data = self.llm.generate_structured(
            prompt,
            RequirementsDocument.model_json_schema()
        )
        return RequirementsDocument.model_validate(data)

    def _is_final_requirements(self, response: str) -> bool:
        """Check if response is final requirements."""
        return "{" in response and "}" in response and "scope" in response.lower()

    def _extract_question(self, response: str) -> str:
        """Extract question from LLM response."""
        # Remove JSON if present
        if "{" in response:
            response = response.split("{")[0].strip()
        return response.strip()

    def _parse_requirements(self, response: str) -> RequirementsDocument:
        """Parse requirements from LLM response."""
        import json

        # Extract JSON from response
        if "```json" in response:
            response = response.split("```json")[1].split("```")[0].strip()
        elif "```" in response:
            response = response.split("```")[1].split("```")[0].strip()

        # Find JSON object
        start = response.find("{")
        end = response.rfind("}") + 1
        json_str = response[start:end]

        data = json.loads(json_str)
        return RequirementsDocument(**data)
