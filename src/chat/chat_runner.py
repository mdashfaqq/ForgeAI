"""
Chat runner for executing generated agents.
Provides a CLI interface for interacting with agents.
"""

import re
import sys
from difflib import SequenceMatcher
from pathlib import Path
from typing import Optional
from ..core.models import AgentDefinition
from ..core.document_parser import DocumentParserImpl
from ..core.embedding_client import get_embedding_client
from ..core.llm_client import get_llm_client
from ..tools import registry
from ..core.models import ToolType


class ChatRunner:
    """Runs agents in a chat interface."""

    _OVERVIEW_TERMS = {"company", "document", "hr", "information", "policy"}
    _STOP_WORDS = {
        "a", "an", "and", "are", "as", "at", "be", "can", "could", "do", "does",
        "about", "briefly", "document", "documents", "explain", "for", "from", "give",
        "help", "how", "i", "in", "information", "is", "it", "me", "of", "on",
        "please", "say", "source", "sources", "tell", "that", "the", "this", "to",
        "using", "what", "my", "summarize", "overview",
        "when", "where", "which", "who", "with", "would", "you", "your", "company",
        "hr", "policy",
    }

    def __init__(self, agent_definition: AgentDefinition, document_folder: str):
        self.agent = agent_definition
        self.document_folder = str(Path(document_folder).expanduser().resolve())
        self.parser = DocumentParserImpl()
        self.embedding_client = get_embedding_client()
        self.llm = get_llm_client()

        # Load and index documents
        self.documents = self._load_documents()
        if not self.documents:
            raise ValueError(
                f"No readable source documents found in {self.document_folder}. "
                "Check the selected build's source folder."
            )
        self.chunks = self._chunk_documents()
        self.chunk_embeddings = self._embed_chunks()

    def _load_documents(self):
        """Load documents from folder."""
        documents = []
        folder = Path(self.document_folder)
        if not folder.is_dir():
            raise FileNotFoundError(f"Source document folder not found: {folder}")

        for file_path in sorted(folder.iterdir()):
            if file_path.is_file():
                try:
                    doc = self.parser.parse(str(file_path))
                    documents.append(doc)
                except Exception as e:
                    print(f"Warning: Failed to load {file_path}: {e}")

        return documents

    def _chunk_documents(self):
        """Chunk documents for retrieval."""
        chunks = []
        chunk_size = self.agent.retrieval.chunk_size
        overlap = self.agent.retrieval.chunk_overlap

        for doc in self.documents:
            text = self.parser.extract_text(doc.path)
            doc_chunks = self.parser.chunk(text, chunk_size, overlap)

            for i, chunk in enumerate(doc_chunks):
                chunks.append({
                    "text": chunk,
                    "source": doc.path,
                    "chunk_id": f"{doc.path}_{i}"
                })

        return chunks

    def _embed_chunks(self):
        """Embed all chunks for retrieval."""
        texts = [chunk["text"] for chunk in self.chunks]
        return self.embedding_client.embed_batch(texts)

    @classmethod
    def _query_terms(cls, text: str, include_overview: bool = False) -> set[str]:
        """Return meaningful normalized terms for hybrid lexical retrieval."""
        terms = set()
        for token in re.findall(r"[a-z0-9]+", text.lower()):
            if token == "exaplin":
                token = "explain"
            if len(token) <= 1:
                continue
            if len(token) > 4 and token.endswith("ies"):
                token = token[:-3] + "y"
            elif len(token) > 3 and token.endswith("s") and not token.endswith("ss"):
                token = token[:-1]
            if (
                len(token) > 1
                and (
                    token not in cls._STOP_WORDS
                    or include_overview and token in cls._OVERVIEW_TERMS
                )
            ):
                terms.add(token)
        return terms

    @classmethod
    def _term_matches(cls, query_term: str, chunk_terms: set[str]) -> bool:
        if query_term in chunk_terms:
            return True
        if len(query_term) < 5:
            return False
        return any(
            len(term) >= 5
            and abs(len(query_term) - len(term)) <= 1
            and SequenceMatcher(None, query_term, term).ratio() >= 0.82
            for term in chunk_terms
        )

    def retrieve_batch(self, queries: list, top_k: Optional[int] = None) -> list:
        """
        Retrieve relevant chunks for a list of queries in one batched embedding
        call instead of one embed() call per query.

        Returns a list of retrieval-result lists (same length as queries).
        """
        top_k = top_k or self.agent.retrieval.top_k
        if not self.chunks:
            return [[] for _ in queries]

        from sklearn.metrics.pairwise import cosine_similarity

        # Batch-embed all queries in a single call.
        query_embeddings = self.embedding_client.embed_batch(queries)

        results = []
        for query, q_embed in zip(queries, query_embeddings):
            overview_terms = self._query_terms(query, include_overview=True)
            if overview_terms and overview_terms <= self._OVERVIEW_TERMS:
                sample_size = min(len(self.chunks), max(top_k, min(15, len(self.chunks))))
                if sample_size == 1:
                    indices = [0]
                else:
                    indices = [
                        round(index * (len(self.chunks) - 1) / (sample_size - 1))
                        for index in range(sample_size)
                    ]
                results.append([
                    {"chunk": self.chunks[i], "similarity": 0.0, "lexical_score": 0.0}
                    for i in indices
                ])
                continue

            query_terms = self._query_terms(query)
            similarities = cosine_similarity([q_embed], self.chunk_embeddings)[0]
            ranked = []
            for index, chunk in enumerate(self.chunks):
                chunk_terms = self._query_terms(chunk["text"])
                matched_terms = {
                    term for term in query_terms
                    if self._term_matches(term, chunk_terms)
                }
                lexical_score = len(matched_terms) / len(query_terms) if query_terms else 0.0
                semantic_score = float(similarities[index])
                if (
                    lexical_score < 0.5
                    and semantic_score < self.agent.retrieval.similarity_threshold
                ):
                    continue
                ranked.append((
                    0.65 * lexical_score + 0.35 * max(semantic_score, 0.0),
                    {"chunk": chunk, "similarity": semantic_score, "lexical_score": lexical_score},
                ))
            ranked.sort(key=lambda r: r[0], reverse=True)
            results.append([r for _, r in ranked[:top_k]])

        return results

    def _retrieve(self, query: str, top_k: Optional[int] = None):
        """Retrieve relevant chunks using semantic ranking with lexical recall."""
        top_k = top_k or self.agent.retrieval.top_k
        if not self.chunks:
            return []

        overview_terms = self._query_terms(query, include_overview=True)
        if overview_terms and overview_terms <= self._OVERVIEW_TERMS:
            sample_size = min(len(self.chunks), max(top_k, min(15, len(self.chunks))))
            if sample_size == 1:
                indices = [0]
            else:
                indices = [
                    round(index * (len(self.chunks) - 1) / (sample_size - 1))
                    for index in range(sample_size)
                ]
            return [
                {
                    "chunk": self.chunks[index],
                    "similarity": 0.0,
                    "lexical_score": 0.0,
                }
                for index in indices
            ]

        query_terms = self._query_terms(query)
        query_embedding = self.embedding_client.embed(query)
        from sklearn.metrics.pairwise import cosine_similarity

        similarities = cosine_similarity(
            [query_embedding],
            self.chunk_embeddings
        )[0]
        ranked = []
        for index, chunk in enumerate(self.chunks):
            chunk_terms = self._query_terms(chunk["text"])
            matched_terms = {
                term for term in query_terms
                if self._term_matches(term, chunk_terms)
            }
            lexical_score = len(matched_terms) / len(query_terms) if query_terms else 0.0
            semantic_score = float(similarities[index])

            if (
                lexical_score < 0.5
                and semantic_score < self.agent.retrieval.similarity_threshold
            ):
                continue
            ranked.append((
                0.65 * lexical_score + 0.35 * max(semantic_score, 0.0),
                {
                    "chunk": chunk,
                    "similarity": semantic_score,
                    "lexical_score": lexical_score,
                },
            ))

        ranked.sort(key=lambda result: result[0], reverse=True)
        return [result for _, result in ranked[:top_k]]

    def _execute_tool(self, tool_name: str, **kwargs):
        """Execute a tool."""
        tool_type = ToolType(tool_name)
        tool = registry.get(tool_type)
        return tool.execute(**kwargs)

    def retrieve_only(self, query: str):
        """
        Retrieve relevant chunks for a query without calling the LLM.

        Returns the list of retrieved chunk dicts, or an empty list if nothing
        was found.  Used by Fast Mode evaluation to avoid 20 serial LLM calls.
        """
        return self._retrieve(query)

    def chat(self, query: str, _retrieved=None) -> str:
        """
        Process a user query and return agent response.

        Args:
            query: User's question
            _retrieved: Optional pre-fetched retrieval results (skips a second
                        retrieval call when the caller already has them).

        Returns:
            Agent's response
        """
        # Refuse rather than letting the model fall back to unsupported
        # general knowledge when retrieval finds no source evidence.
        retrieved = _retrieved if _retrieved is not None else self._retrieve(query)
        if not retrieved:
            return (
                "I couldn't find information about that in the selected source documents. "
                "Try asking about a specific topic covered by the documents, or check that "
                "the correct build and source folder are selected."
            )

        context = "Source excerpts (the only allowed factual evidence):\n"
        for item in retrieved:
            source_name = Path(item["chunk"]["source"]).name
            context += f"\n[{source_name}]\n{item['chunk']['text']}\n"

        # Build prompt
        prompt = f"""{self.agent.system_prompt}

{context}

User Question: {query}

Explain the answer in simple, everyday language, as if helping an employee understand the policy. Paraphrase the source instead of copying its sentences or formatting. Briefly explain policy terms when the excerpts make their meaning clear; if not, keep the original term and say the document does not define it. Use short sentences and bullets for multiple rules. Keep all dates, amounts, eligibility conditions, exceptions, and approval requirements accurate.

Use only facts explicitly supported by the source excerpts. Do not add general HR knowledge, assumptions, or examples absent from the excerpts. If the excerpts do not answer the question, say that the selected documents do not provide the information. For a broad question, summarize the relevant supported information across the excerpts. Cite the source filename for each factual section."""

        # Generate response
        response = self.llm.generate(prompt)

        # Add sources if required
        if self.agent.output_contract.include_sources and retrieved:
            sources = list(dict.fromkeys(
                Path(item["chunk"]["source"]).name for item in retrieved
            ))
            response += f"\n\nSources: {', '.join(sources)}"

        return response

    def run_cli(self):
        """Run interactive CLI chat session."""
        print(f"\n{'=' * 80}")
        print(f"Agent: {self.agent.name}")
        print(f"Description: {self.agent.description}")
        print(f"{'=' * 80}")
        print("\nType your questions below. Type 'quit' or 'exit' to end the session.\n")

        while True:
            try:
                query = input("You: ").strip()

                if query.lower() in ['quit', 'exit', 'q']:
                    print("\nGoodbye!")
                    break

                if not query:
                    continue

                print("\nAgent: ", end="", flush=True)
                response = self.chat(query)
                print(response)
                print()

            except KeyboardInterrupt:
                print("\n\nGoodbye!")
                break
            except Exception as e:
                print(f"\nError: {e}\n")


def load_and_run(agent_path: str, document_folder: str):
    """
    Load agent definition and run chat interface.

    Args:
        agent_path: Path to agent definition JSON file
        document_folder: Path to document folder
    """
    import json

    # Load agent definition
    with open(agent_path, 'r', encoding='utf-8') as f:
        agent_data = json.load(f)
    agent = AgentDefinition(**agent_data)

    # Create and run chat runner
    runner = ChatRunner(agent, document_folder)
    runner.run_cli()


if __name__ == "__main__":
    if len(sys.argv) < 3:
        print("Usage: python chat_runner.py <agent_definition.json> <document_folder>")
        sys.exit(1)

    agent_path = sys.argv[1]
    document_folder = sys.argv[2]

    load_and_run(agent_path, document_folder)
