"""
Document parser supporting PDF, CSV, and TXT files.
"""

import os
import re
from typing import List
from pathlib import Path
from .base import DocumentParser
from .models import DocumentInfo


class DocumentParserImpl(DocumentParser):
    """Implementation of document parser."""

    def parse(self, file_path: str) -> DocumentInfo:
        """Parse document and extract info."""
        path = Path(file_path)
        if not path.exists():
            raise FileNotFoundError(f"Document not found: {file_path}")

        file_type = path.suffix.lower().lstrip('.')
        size_bytes = path.stat().st_size

        info = DocumentInfo(
            path=str(path.absolute()),
            type=file_type,
            size_bytes=size_bytes
        )

        # Extract type-specific info
        if file_type == 'pdf':
            info.page_count = self._get_pdf_page_count(file_path)
        elif file_type == 'csv':
            info.metadata['row_count'] = self._get_csv_row_count(file_path)

        # Extract text and analyze
        text = self.extract_text(file_path)
        info.key_topics = self._extract_key_topics(text)

        return info

    def extract_text(self, file_path: str) -> str:
        """Extract raw text from document."""
        file_type = Path(file_path).suffix.lower().lstrip('.')

        if file_type == 'pdf':
            return self._extract_pdf_text(file_path)
        elif file_type == 'csv':
            return self._extract_csv_text(file_path)
        elif file_type in ['txt', 'md']:
            return self._extract_txt_text(file_path)
        else:
            raise ValueError(f"Unsupported file type: {file_type}")

    def chunk(self, text: str, chunk_size: int, overlap: int) -> List[str]:
        """Chunk text into pieces."""
        if chunk_size <= 0:
            raise ValueError("chunk_size must be positive")
        if overlap >= chunk_size:
            raise ValueError("overlap must be less than chunk_size")

        chunks = []
        start = 0
        text_len = len(text)

        while start < text_len:
            end = start + chunk_size
            chunk = text[start:end]

            # Try to break at sentence boundary
            if end < text_len:
                # Look for sentence ending
                sentence_end = chunk.rfind('.')
                if sentence_end > chunk_size // 2:  # Only if it's not too early
                    chunk = chunk[:sentence_end + 1]
                    end = start + sentence_end + 1

            chunks.append(chunk.strip())
            start = end - overlap

        return [c for c in chunks if c]

    @staticmethod
    def extract_headings(text: str, limit: int = 30) -> List[str]:
        """Extract concise headings from common plain-text and PDF layouts."""
        headings = []
        seen = set()
        for line in text.splitlines():
            candidate = re.sub(r"^\s*(?:[-*•]\s*)?(?:\d+(?:\.\d+)*[.)]?\s+)?", "", line).strip()
            candidate = re.sub(r"\s+", " ", candidate)
            words = candidate.split()
            if not candidate or len(candidate) > 90 or len(words) > 10:
                continue
            numbered = re.match(r"^\s*(?:[-*•]\s*)?\d+(?:\.\d+)*[.)]?\s+", line)
            is_heading = (
                candidate.isupper()
                or line.strip().endswith(":") and len(words) <= 6
                or bool(numbered)
            )
            if not is_heading:
                continue
            normalized = candidate.lower()
            if normalized not in seen:
                seen.add(normalized)
                headings.append(candidate)
                if len(headings) >= limit:
                    break
        return headings

    def _get_pdf_page_count(self, file_path: str) -> int:
        """Get PDF page count."""
        try:
            import pypdf
            with open(file_path, 'rb') as f:
                reader = pypdf.PdfReader(f)
                return len(reader.pages)
        except ImportError:
            return 0
        except Exception:
            return 0

    def _get_csv_row_count(self, file_path: str) -> int:
        """Get CSV row count."""
        try:
            import csv
            with open(file_path, 'r', encoding='utf-8') as f:
                reader = csv.reader(f)
                return sum(1 for _ in reader)
        except Exception:
            return 0

    def _extract_pdf_text(self, file_path: str) -> str:
        """Extract text from PDF."""
        try:
            import pypdf
            text = ""
            with open(file_path, 'rb') as f:
                reader = pypdf.PdfReader(f)
                for page in reader.pages:
                    text += page.extract_text() + "\n"
            return text
        except ImportError:
            raise Exception("pypdf not installed. Install with: pip install pypdf")
        except Exception as e:
            raise Exception(f"Failed to extract PDF text: {e}")

    def _extract_csv_text(self, file_path: str) -> str:
        """Extract text from CSV."""
        try:
            import csv
            text = ""
            with open(file_path, 'r', encoding='utf-8') as f:
                reader = csv.reader(f)
                for row in reader:
                    text += " | ".join(row) + "\n"
            return text
        except Exception as e:
            raise Exception(f"Failed to extract CSV text: {e}")

    def _extract_txt_text(self, file_path: str) -> str:
        """Extract text from TXT."""
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                return f.read()
        except Exception as e:
            raise Exception(f"Failed to extract TXT text: {e}")

    def _extract_key_topics(self, text: str) -> List[str]:
        """Extract key topics from text using simple heuristics."""
        topics = []

        # Look for capitalized phrases (potential topics)
        words = text.split()
        for i in range(len(words) - 1):
            if words[i][0].isupper() and words[i+1][0].isupper():
                phrase = f"{words[i]} {words[i+1]}"
                if len(phrase) > 5 and phrase not in topics:
                    topics.append(phrase)

        # Look for common patterns
        patterns = [
            r'\b(policy|procedure|guideline|rule|regulation)\b',
            r'\b(process|workflow|method|approach)\b',
            r'\b(requirement|specification|standard)\b'
        ]

        for pattern in patterns:
            matches = re.findall(pattern, text, re.IGNORECASE)
            for match in matches:
                if match.lower() not in [t.lower() for t in topics]:
                    topics.append(match)

        return topics[:10]  # Return top 10
