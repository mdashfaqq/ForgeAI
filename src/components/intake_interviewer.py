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
from ..core.topic_utils import derive_document_topics


class IntakeInterviewer(ComponentBase):
    """Interviews the requester to gather requirements."""

    def __init__(self, max_questions: int = 5):
        super().__init__()
        self.max_questions = max_questions
        self.llm = get_llm_client()
        self.parser = DocumentParserImpl()

    def execute(
        self,
        brief: Brief,
        interactive: bool = True,
        clarifying_questions: Optional[List[Dict[str, str]]] = None,
    ) -> RequirementsDocument:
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
        for item in clarifying_questions or []:
            prompt += (
                f"\n\nRequester clarification question: {item['question']}"
                f"\nRequester answer: {item['answer']}"
            )

        if interactive:
            # Interactive mode: ask questions
            requirements = self._conduct_interview(prompt, brief, documents)
        else:
            # Non-interactive: generate directly from brief
            requirements = self._generate_requirements(prompt)

        if not requirements.must_answer_topics:
            requirements.must_answer_topics = derive_document_topics(
                [document.path for document in documents],
                self.parser,
            )
        if not requirements.must_answer_topics:
            raise ValueError(
                "Intake could not identify answerable topics from the brief or "
                "document titles/headings. Clarify the requested topics or provide "
                "documents with descriptive headings."
            )
        if clarifying_questions:
            requirements.clarifying_questions = (
                clarifying_questions + requirements.clarifying_questions
            )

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
            try:
                headings = self.parser.extract_headings(
                    self.parser.extract_text(doc.path),
                    limit=8,
                )
            except Exception as error:
                print(f"Warning: Could not inspect headings in {doc.path}: {error}")
            else:
                if headings:
                    summary += f"  Headings: {', '.join(headings)}\n"

        return summary

    def _load_prompt(self, prompt_file: str) -> str:
        """Load prompt from file."""
        prompt_path = Path(__file__).parent.parent.parent / "prompts" / prompt_file
        with open(prompt_path, 'r', encoding='utf-8') as f:
            return f.read()

    def _conduct_interview(
        self,
        prompt: str,
        brief: Brief,
        documents: List[DocumentInfo],
    ) -> RequirementsDocument:
        """Conduct interactive interview."""
        clarifying_questions = []

        if self.max_questions > 0 and self._brief_is_vague(brief.text):
            suggestions = derive_document_topics(
                [document.path for document in documents],
                self.parser,
                limit=6,
            )
            if suggestions:
                question = (
                    "Which topics should the agent cover? The source documents suggest "
                    f"{', '.join(suggestions)}. Should it cover all of these, or only some?"
                )
            else:
                question = "Which specific topics or tasks should the agent handle?"
            print(f"\nQuestion 1/{self.max_questions}: {question}")
            answer = input("Your answer: ")
            clarifying_questions.append({"question": question, "answer": answer})
            prompt += f"\n\nQ: {question}\nA: {answer}"

        for i in range(len(clarifying_questions), self.max_questions):
            # Get LLM response
            response = self.llm.generate(prompt + "\n\nYour response:")

            # Check if it's a question or final requirements
            if self._is_final_requirements(response):
                # Parse and return
                return self._parse_requirements(response, clarifying_questions)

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
        return self._parse_requirements(response, clarifying_questions)

    @staticmethod
    def _brief_is_vague(brief: str) -> bool:
        generic_words = {
            "a", "an", "agent", "assistant", "based", "build", "create",
            "chat", "chatbot", "company", "document", "documents", "for",
            "from", "help", "hr", "make", "of", "on", "please", "policy",
            "policies", "provided", "source", "the", "with",
        }
        specific_words = [
            word for word in brief.lower().split()
            if word.strip(".,!?;:()[]{}\"'") not in generic_words
        ]
        return len(specific_words) < 2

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

    def _parse_requirements(
        self,
        response: str,
        clarifying_questions: Optional[List[Dict[str, str]]] = None,
    ) -> RequirementsDocument:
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
        if clarifying_questions is not None:
            data["clarifying_questions"] = clarifying_questions
        return RequirementsDocument(**data)
