"""Helpers for identifying answerable topics from source documents."""

import re
from pathlib import Path


_META_TOPIC_LABELS = {
    "company policies",
    "company policy",
    "document",
    "documents",
    "document folder",
    "provided document",
    "provided documents",
    "source document",
    "source documents",
    "the document",
    "the documents",
    "the provided document",
    "the provided documents",
    "the source document",
    "the source documents",
    "general policies",
    "general policy",
    "policy documents",
    "hr policies",
    "human resources policies",
    "provided files",
    "source files",
}
_GENERIC_TOPIC_WORDS = {
    "about", "company", "document", "documents", "file", "files", "folder",
    "for", "from", "hr", "human", "in", "information", "of", "on", "policy",
    "policies", "provided", "resources", "source", "the",
}
_TITLE_BOILERPLATE = {
    "company", "document", "documents", "file", "files", "for", "hr",
    "of", "policy", "policies", "shore", "source", "staff", "the",
}


def is_meta_topic(value: str) -> bool:
    """Return whether a topic only describes the source rather than its subject."""
    normalized = " ".join(re.findall(r"[a-z0-9]+", value.lower()))
    words = normalized.split()
    singularized = " ".join(
        word[:-3] + "y" if len(word) > 4 and word.endswith("ies")
        else word[:-1] if len(word) > 3 and word.endswith("s") and not word.endswith("ss")
        else word
        for word in words
    )
    return (
        normalized in _META_TOPIC_LABELS
        or singularized in _META_TOPIC_LABELS
        or bool(words) and all(word in _GENERIC_TOPIC_WORDS for word in words)
    )


def derive_document_topics(paths, parser, limit: int = 12):
    """Derive concise domain topics from document names and section headings."""
    documents = []
    for path in paths:
        stem = Path(path).stem.replace("_", " ").replace("-", " ")
        title_words = [
            word.lower()
            for word in re.findall(r"[A-Za-z0-9]+", stem)
            if word.lower() not in _TITLE_BOILERPLATE
        ]
        title = " ".join(title_words).strip()
        headings = []
        try:
            headings = parser.extract_headings(parser.extract_text(path))
        except Exception as error:
            print(f"Warning: Could not inspect headings in {path}: {error}")
        documents.append((title, headings))

    topics = []
    seen = set()

    def add_topic(value):
        words = re.findall(r"[a-z0-9]+", value.lower())
        normalized = " ".join(
            word for word in words if word not in _TITLE_BOILERPLATE
        )
        if not normalized or is_meta_topic(normalized) or normalized in seen:
            return
        seen.add(normalized)
        topics.append(normalized)

    for title, _ in documents:
        add_topic(title)

    max_headings = max((len(headings) for _, headings in documents), default=0)
    for heading_index in range(max_headings):
        for _, headings in documents:
            if heading_index < len(headings):
                add_topic(headings[heading_index])
                if len(topics) >= limit:
                    return topics

    return topics[:limit]
