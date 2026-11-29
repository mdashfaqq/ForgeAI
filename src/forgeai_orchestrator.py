"""
Main orchestrator for ForgeAI system.
Coordinates all components to build, test, and optimize agents.
"""

import json
import re
from pathlib import Path
from typing import Callable, Dict, List, Optional
from datetime import datetime

from .core.models import (
    Brief, RequirementsDocument, AgentDefinition, EvaluationSet,
    GroundabilityReport, QualityReport, Scorecard, TestCase, ActualResult,
    RetrievalConfig, OutputContract, ToolType, IterationLog, IterationChange
)
from .core.config import settings
from .core.document_parser import DocumentParserImpl
from .core.topic_utils import derive_document_topics

from .components.intake_interviewer import IntakeInterviewer
from .components.groundability_guard import GroundabilityGuard
from .components.agent_generator import AgentGenerator
from .components.eval_generator import EvalGenerator
from .components.critic_optimizer import CriticOptimizer
from .components.report_generator import ReportGenerator
from .eval.judge import Judge
from .chat.chat_runner import ChatRunner
from .tools import registry


class ForgeAIOrchestrator:
    """Main orchestrator for ForgeAI system."""

    def __init__(self, artifacts_dir: str = None):
        self.artifacts_dir = Path(artifacts_dir or settings.artifacts_dir)
        self.artifacts_dir.mkdir(parents=True, exist_ok=True)

        # Initialize components (lazy initialization for LLM-dependent ones)
        self.interviewer = None
        self.groundability_guard = None
        self.agent_generator = None
        self.eval_generator = EvalGenerator()
        self.optimizer = None
        self.report_generator = ReportGenerator()
        self.judge = Judge()
        self.parser = DocumentParserImpl()

        # Cached ChatRunner: reused across evaluation iterations so documents
        # are not re-loaded, re-chunked, and re-embedded on every pass.
        self._chat_runner: Optional[ChatRunner] = None
        self._chat_runner_key: Optional[tuple] = None  # (agent_id, doc_folder)

    def run(
        self,
        brief_text: str,
        document_folder: str,
        interactive: bool = True,
        output_dir: str = None,
        fast_mode: bool = False,
        progress_callback: Optional[Callable[[str, int], None]] = None,
        clarifying_questions: Optional[List[Dict[str, str]]] = None,
    ) -> QualityReport:
        """
        Run the complete ForgeAI pipeline.

        Args:
            brief_text: User brief
            document_folder: Path to document folder
            interactive: Whether to run interviewer interactively
            output_dir: Optional output directory for artifacts

        Returns:
            QualityReport
        """
        # Create output directory
        output_dir = Path(output_dir or self.artifacts_dir) / f"run_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
        output_dir.mkdir(parents=True, exist_ok=True)

        print(f"ForgeAI pipeline started. Output: {output_dir}")
        print("=" * 80)

        def update_progress(stage: str, progress: int):
            if progress_callback:
                progress_callback(stage, progress)

        # Step 1: Intake Interviewer
        update_progress("Gathering requirements", 5)
        print("\n[1/7] Intake Interviewer - Gathering requirements...")
        brief = Brief(text=brief_text, document_folder=document_folder)
        documents = self._parse_documents(document_folder) if fast_mode else []
        if fast_mode:
            requirements = self._create_fast_requirements(
                brief_text,
                documents,
                clarifying_questions,
            )
        else:
            if not self.interviewer:
                from .components.intake_interviewer import IntakeInterviewer
                self.interviewer = IntakeInterviewer()
            requirements = self.interviewer.execute(
                brief,
                interactive=interactive,
                clarifying_questions=clarifying_questions,
            )
        self._save_artifact(output_dir / "requirements.json", requirements)
        print(f"Requirements generated: {requirements.scope}")

        # Step 2: Parse documents
        update_progress("Parsing documents", 18)
        print("\n[2/7] Parsing documents...")
        if not fast_mode:
            documents = self._parse_documents(document_folder)
        print(f"Parsed {len(documents)} documents")

        # Step 3: Groundability Guard
        update_progress("Checking document coverage", 32)
        print("\n[3/7] Groundability Guard - Checking document coverage...")
        if fast_mode:
            groundability_report = self._create_fast_groundability(requirements, documents)
        else:
            if not self.groundability_guard:
                from .components.groundability_guard import GroundabilityGuard
                self.groundability_guard = GroundabilityGuard()
            groundability_report = self.groundability_guard.execute(requirements, documents)
        self._save_artifact(output_dir / "groundability.json", groundability_report)

        if not groundability_report.is_groundable:
            print(f"\n❌ ABORT: Requirements not groundable")
            print(f"Recommendation: {groundability_report.recommendation}")
            print(f"Unsupported topics: {', '.join(groundability_report.unsupported_topics)}")
            if any(
                "too short" in item["gap"]
                for item in groundability_report.gap_analysis
            ):
                raise ValueError(
                    "The selected source contains too little readable text to build an agent. "
                    "Upload a document or paste the source text."
                )
            raise ValueError(
                "Requirements are not supported by the selected source documents. "
                f"Unsupported topics: {', '.join(groundability_report.unsupported_topics)}."
            )

        print(f"[OK] Groundable (coverage: {groundability_report.coverage_score:.2%})")

        # Step 4: Agent Generator
        update_progress("Designing your agent", 45)
        print("\n[4/7] Agent Generator - Creating agent definition...")
        if fast_mode:
            agent = self._create_fast_agent(requirements, documents)
        else:
            if not self.agent_generator:
                from .components.agent_generator import AgentGenerator
                self.agent_generator = AgentGenerator()
            agent = self.agent_generator.execute(requirements, documents)
        self._save_artifact(output_dir / "agent_definition.json", agent)
        print(f"Agent generated: {agent.name}")

        # Step 5: Eval Generator
        update_progress("Preparing evaluation cases", 58)
        print("\n[5/7] Eval Generator - Creating test set...")
        eval_set = self.eval_generator.execute(
            requirements,
            documents,
            fast_mode=fast_mode
        )
        self._save_artifact(output_dir / "evaluation_set.json", eval_set)
        print(f"Generated {len(eval_set.test_cases)} test cases")

        # Step 6: Run evaluations and, for Full QA, the optimization loop.
        update_progress("Evaluating agent quality", 68)
        print(
            "\n[6/7] Fast Mode Evaluation..."
            if fast_mode
            else "\n[6/7] Evaluation & Optimization Loop..."
        )
        iteration_logs = []
        current_agent = agent
        iteration_limit = max(1, min(3, settings.max_iterations))
        pass_count = 1 if fast_mode else iteration_limit + 1
        evaluation_cases = eval_set.test_cases

        for iteration in range(pass_count):
            print(f"\n  Iteration {iteration + 1}/{pass_count}")

            # Run the generated agent on every case before scoring it.
            eval_results = self._run_evaluations(
                current_agent,
                eval_set,
                documents,
                test_cases=evaluation_cases,
                judge_count=settings.judge_count,
                progress_callback=progress_callback,
                progress_start=68 + int(22 * iteration / pass_count),
                progress_end=68 + int(22 * (iteration + 1) / pass_count),
                fast_mode=fast_mode
            )
            self._save_artifact(
                output_dir / f"evaluation_results_iter{iteration}.json",
                eval_results,
            )
            self._save_artifact(
                output_dir / f"evaluation_set_iter{iteration}.json",
                eval_set,
            )
            scorecard = self.judge.score(eval_results)

            if iteration_logs and iteration_logs[-1].iteration_num == iteration:
                iteration_logs[-1].score_after = scorecard.overall_score
                iteration_logs[-1].failures_after = scorecard.failed

            print(f"  Score: {scorecard.overall_score:.2%} ({scorecard.passed}/{scorecard.total_cases} passed)")

            # Save scorecard
            self._save_artifact(output_dir / f"scorecard_iter{iteration}.json", scorecard)

            # Fast Mode is a single preliminary pass; only Full QA optimizes.
            if fast_mode or iteration >= iteration_limit or (
                iteration > 0 and scorecard.overall_score >= 0.95
            ):
                break

            print(f"  Optimizing...")
            if not self.optimizer:
                from .components.critic_optimizer import CriticOptimizer
                self.optimizer = CriticOptimizer()
            current_agent, iter_log = self.optimizer.optimize(current_agent, eval_results, scorecard)
            iter_log.iteration_num = iteration + 1
            iteration_logs.append(iter_log)

            self._save_artifact(output_dir / f"agent_iter{iteration + 1}.json", current_agent)

        # Final scorecard
        final_scorecard = scorecard

        # Step 7: Report Generator
        update_progress("Creating quality report", 93)
        print("\n[7/7] Report Generator - Creating quality report...")
        report = self.report_generator.execute(
            current_agent, eval_set, final_scorecard, iteration_logs
        )
        report.artifact_path = str(output_dir.resolve())
        self._save_artifact(output_dir / "final_agent_definition.json", current_agent)
        self._save_artifact(output_dir / "iteration_logs.json", iteration_logs)
        self._save_artifact(output_dir / "quality_report.json", report)

        # Save formatted report
        formatted_report = self.report_generator.format_report(report)
        with open(output_dir / "quality_report.txt", 'w', encoding='utf-8') as f:
            f.write(formatted_report)

        print("\n" + "=" * 80)
        print("FORGEAI PIPELINE COMPLETE")
        print("=" * 80)
        print(f"Final Score: {final_scorecard.overall_score:.2%}")
        print(f"Confidence: {report.confidence_level.upper()}")
        print(f"Artifacts saved to: {output_dir}")
        print("\nQuality Report:")
        print(formatted_report)

        return report

    def _parse_documents(self, document_folder: str) -> list:
        """Parse source files once and report individual failures."""
        documents = []
        folder = Path(document_folder)
        if not folder.exists():
            raise FileNotFoundError(f"Document folder not found: {document_folder}")
        for file_path in folder.iterdir():
            if file_path.is_file():
                try:
                    documents.append(self.parser.parse(str(file_path)))
                except Exception as error:
                    print(f"Warning: Failed to parse {file_path}: {error}")
        return documents

    def _create_fast_requirements(
        self,
        brief_text: str,
        documents: Optional[list] = None,
        clarifying_questions: Optional[List[Dict[str, str]]] = None,
    ) -> RequirementsDocument:
        """Create a bounded requirements document without an LLM call."""
        text = brief_text.lower()

        topic_patterns = {
            "leave policies": ("leave", "annual leave", "sick leave"),
            "benefits": ("benefit", "insurance", "retirement"),
            "work hours": ("work hour", "working hour", "overtime", "flexible"),
            "ship spare parts": ("spare part", "ship part", "parts"),
            "availability": ("availability", "stock", "in stock"),
            "supplier prices": ("supplier", "price", "cost"),
            "shipping": ("shipping", "freight", "delivery"),
        }
        topics = [
            topic for topic, phrases in topic_patterns.items()
            if any(phrase in text for phrase in phrases)
        ]

        if not topics:
            topics = derive_document_topics(
                [document.path for document in documents or []],
                self.parser,
            )
        if not topics:
            raise ValueError(
                "Fast Mode could not identify answerable topics from the brief or "
                "source document headings. Add a specific topic to the brief or "
                "provide documents with descriptive titles and headings."
            )

        tools: List[ToolType] = []
        if any(word in text for word in ("csv", "table", "catalog", "inventory", "availability")):
            tools.append(ToolType.CSV_LOOKUP)
        if any(word in text for word in ("calculate", "compute", "total", "sum", "average", "percentage")):
            tools.append(ToolType.CALCULATOR)
        if any(word in text for word in ("weather", "forecast", "temperature", "live data", "real-time data")):
            tools.append(ToolType.HTTP_API)
        if any(word in text for word in ("today", "current date", "deadline", "schedule", "expiry")):
            tools.append(ToolType.CURRENT_DATE)

        if "shore staff" in text or "hr" in text:
            audience = "Shore-based employees"
        elif "procurement" in text:
            audience = "Procurement officers"
        else:
            audience = "Users of the requested service"

        return RequirementsDocument(
            scope=brief_text.strip(),
            audience=audience,
            tone="Professional and helpful",
            must_answer_topics=topics,
            must_refuse_topics=["personal advice", "legal opinions"],
            tool_needs=tools,
            clarifying_questions=clarifying_questions or [],
            groundability_notes="Generated deterministically by Fast Mode.",
        )

    def _create_fast_groundability(
        self,
        requirements: RequirementsDocument,
        documents: list,
    ) -> GroundabilityReport:
        """Check topic coverage directly against extracted document text."""
        combined_text = ""
        for document in documents:
            try:
                combined_text += "\n" + self.parser.extract_text(document.path)
            except Exception:
                combined_text += "\n" + document.path

        normalized_text = re.sub(r"[^a-z0-9]+", " ", combined_text.lower())
        covered = []
        unsupported = []
        gap_analysis = []

        for topic in requirements.must_answer_topics:
            normalized_topic = re.sub(r"[^a-z0-9]+", " ", topic.lower()).strip()
            words = [word for word in normalized_topic.split() if len(word) > 3]
            matched = bool(words) and sum(
                word in normalized_text for word in words
            ) >= max(1, len(words) // 2)
            if matched:
                covered.append(topic)
            else:
                unsupported.append(topic)
            gap_analysis.append({
                "topic": topic,
                "coverage": "100%" if matched else "0%",
                "gap": (
                    ""
                    if matched
                    else "No direct source match found"
                ),
                "severity": "low" if matched else "high",
            })

        coverage = len(covered) / len(requirements.must_answer_topics) if requirements.must_answer_topics else 0.0
        if not documents:
            coverage = 0.0
            unsupported = requirements.must_answer_topics

        is_groundable = bool(documents) and coverage >= 0.7
        recommendation = (
            "proceed - Required topics are supported by the provided documents"
            if is_groundable
            else "modify - Add source documents or refine unsupported topics"
        )

        return GroundabilityReport(
            is_groundable=is_groundable,
            coverage_score=coverage,
            gap_analysis=gap_analysis,
            unsupported_topics=unsupported,
            recommendation=recommendation,
        )

    def _create_fast_agent(
        self,
        requirements: RequirementsDocument,
        documents: list,
    ) -> AgentDefinition:
        """Create a safe source-grounded agent definition without an LLM call."""
        scope_words = re.findall(r"[a-zA-Z0-9]+", requirements.scope)
        name = "_".join(word.lower() for word in scope_words[:5]) + "_assistant"

        source_names = [Path(document.path).name for document in documents]
        topics = ", ".join(requirements.must_answer_topics)
        system_prompt = (
            f"You are a professional assistant for {requirements.audience.lower()}. "
            f"Answer only about: {topics}. "
            "Use only the provided source documents. Cite the document name for factual answers. "
            "If the documents do not support an answer, state that the information is not available. "
            "Do not provide personal advice or legal opinions."
        )

        applicable_tools = registry.get_applicable_tools(requirements)
        return AgentDefinition(
            name=name,
            description=f"Answers source-grounded questions about {topics}.",
            system_prompt=system_prompt,
            retrieval=RetrievalConfig(),
            tools=applicable_tools,
            output_contract=OutputContract(
                format="text",
                include_sources=True,
                include_confidence=False,
                constraints=["Be concise", "Cite source document names", "Refuse unsupported questions"],
            ),
            metadata={
                "fast_mode": True,
                "generation_method": "deterministic",
                "source_documents": source_names,
            },
        )

    def _run_evaluations(
        self,
        agent: AgentDefinition,
        eval_set: EvaluationSet,
        documents: list,
        test_cases: Optional[List[TestCase]] = None,
        judge_count: Optional[int] = None,
        progress_callback: Optional[Callable[[str, int], None]] = None,
        progress_start: int = 68,
        progress_end: int = 90,
        fast_mode: bool = False
    ) -> list:
        """Run each case against the generated agent and judge its real response.

        Fast Mode skips LLM generation entirely: it batch-embeds all query
        questions in one call, uses the retrieved context directly for
        deterministic fact-coverage scoring, and reuses a cached ChatRunner so
        documents are never re-loaded or re-embedded between iterations.
        """
        cases_to_run = test_cases if test_cases is not None else eval_set.test_cases
        total_cases = len(cases_to_run)
        if not documents:
            raise ValueError("Cannot evaluate an agent without source documents.")
        document_folder = str(Path(documents[0].path).parent)
        source_names = {Path(document.path).name for document in documents}

        # --- Reuse or create ChatRunner (avoids re-chunking/re-embedding docs) ---
        runner_key = (id(agent), document_folder)
        if self._chat_runner is None or self._chat_runner_key != runner_key:
            self._chat_runner = ChatRunner(agent, document_folder)
            self._chat_runner_key = runner_key
        chat_runner = self._chat_runner

        results = []

        if fast_mode:
            # ----------------------------------------------------------------
            # FAST MODE: batch-embed all queries, skip LLM generate entirely.
            # Scoring uses deterministic fact-coverage on the retrieved chunks.
            # ----------------------------------------------------------------
            questions = [tc.question for tc in cases_to_run]
            all_retrieved = chat_runner.retrieve_batch(questions)

            for case_index, (test_case, retrieved) in enumerate(
                zip(cases_to_run, all_retrieved), start=1
            ):
                # Build a pseudo-answer from the retrieved chunk text so the
                # downstream fact-coverage scorer has something to work with
                # without spending an LLM token.
                if retrieved:
                    pseudo_answer = " ".join(
                        item["chunk"]["text"] for item in retrieved
                    )
                    # Derive cited sources directly from the retrieved chunks'
                    # paths — the chunk text is raw document content and never
                    # contains the filename, so scanning the text for names
                    # would always return an empty list (the original bug that
                    # caused every answerable case to get a grounding_error).
                    cited_sources = list(dict.fromkeys(
                        Path(item["chunk"]["source"]).name for item in retrieved
                    ))
                else:
                    pseudo_answer = (
                        "I couldn't find information about that in the selected source documents."
                    )
                    cited_sources = []

                actual_refusal = not retrieved  # no context → treat as refusal
                actual = ActualResult(
                    answer=pseudo_answer,
                    grounded=bool(cited_sources),
                    sources=cited_sources,
                    should_refuse=actual_refusal,
                )
                test_case.actual = actual

                expected_refusal = test_case.expected.should_refuse
                if expected_refusal:
                    # Out-of-scope: pass if no chunks were retrieved OR the
                    # expected grounding sources were not among those returned.
                    passed = not retrieved or not bool(
                        set(cited_sources)
                        & {Path(s).name for s in (test_case.expected.grounding or [])}
                    )
                    eval_result = {
                        "score": 1.0 if passed else 0.0,
                        "grounded": False,
                        "failure_type": None if passed else "wrong_refusal",
                        "judge_notes": "Fast Mode deterministic refusal check.",
                        "judge_count": 0,
                        "individual_scores": [1.0 if passed else 0.0],
                        "actual_refusal": passed,
                        "expected_refusal": True,
                    }
                else:
                    facts = test_case.expected.key_facts or (
                        [test_case.expected.answer]
                        if test_case.expected.answer else []
                    )
                    fact_coverage = self._fact_coverage(pseudo_answer, facts)
                    content_match = bool(facts) and fact_coverage >= 0.65
                    # Citation match: at least one expected grounding source was
                    # actually retrieved (source name comparison, not text scan).
                    expected_sources = {
                        Path(source).name for source in (test_case.expected.grounding or [])
                    }
                    citation_match = bool(set(cited_sources) & expected_sources)
                    matched = content_match and citation_match
                    eval_result = {
                        "score": fact_coverage if citation_match else min(fact_coverage, 0.5),
                        "grounded": citation_match,
                        "failure_type": None if matched else (
                            "grounding_error"
                            if content_match
                            else "retrieval_miss" if fact_coverage < 0.65
                            else "hallucination"
                        ),
                        "judge_notes": "Fast Mode deterministic fact and source-citation checks.",
                        "judge_count": 0,
                        "individual_scores": [1.0 if matched else 0.0],
                        "actual_refusal": False,
                        "expected_refusal": False,
                    }

                eval_result["test_id"] = test_case.id
                eval_result["test_type"] = test_case.type
                test_case.score = eval_result.get("score", 0.0)
                test_case.failure_type = eval_result.get("failure_type")
                test_case.judge_notes = eval_result.get("judge_notes")
                results.append(eval_result)

                if progress_callback and total_cases:
                    progress = progress_start + int(
                        (progress_end - progress_start) * case_index / total_cases
                    )
                    progress_callback(f"Evaluating test {case_index} of {total_cases}", progress)

        else:
            # ----------------------------------------------------------------
            # FULL QA MODE: generate a real LLM answer, then judge it.
            # ----------------------------------------------------------------
            for case_index, test_case in enumerate(cases_to_run, start=1):
                answer = chat_runner.chat(test_case.question)
                cited_sources = [
                    source for source in source_names
                    if source.lower() in answer.lower()
                ]
                actual_refusal = self._is_refusal(answer)
                actual = ActualResult(
                    answer=answer,
                    grounded=bool(cited_sources),
                    sources=cited_sources,
                    should_refuse=actual_refusal,
                )
                test_case.actual = actual

                eval_result = self.judge.evaluate(
                    test_case,
                    agent,
                    judge_count=judge_count
                )
                eval_result["actual_refusal"] = actual_refusal
                eval_result["expected_refusal"] = test_case.expected.should_refuse
                if not cited_sources and not test_case.expected.should_refuse:
                    eval_result["grounded"] = False
                    eval_result["score"] = min(eval_result.get("score", 0.0), 0.5)
                    eval_result["failure_type"] = "grounding_error"
                elif eval_result.get("score", 0.0) < 0.8 and not eval_result.get("failure_type"):
                    eval_result["failure_type"] = (
                        "wrong_refusal"
                        if actual_refusal and not test_case.expected.should_refuse
                        else "hallucination"
                    )

                eval_result["test_id"] = test_case.id
                eval_result["test_type"] = test_case.type
                test_case.score = eval_result.get("score", 0.0)
                test_case.failure_type = eval_result.get("failure_type")
                test_case.judge_notes = eval_result.get("judge_notes")
                results.append(eval_result)

                if progress_callback and total_cases:
                    progress = progress_start + int(
                        (progress_end - progress_start) * case_index / total_cases
                    )
                    progress_callback(f"Evaluating test {case_index} of {total_cases}", progress)

        return results

    @staticmethod
    def _normalize_eval_text(value: str) -> str:
        return " ".join(re.findall(r"[a-z0-9]+", value.lower()))

    @classmethod
    def _fact_coverage(cls, answer: str, facts: List[str]) -> float:
        """Measure deterministic overlap with expected facts without requiring verbatim prose."""
        stop_words = {
            "about", "after", "also", "and", "are", "because", "before", "been",
            "being", "but", "for", "from", "has", "have", "into", "its", "may",
            "not", "of", "on", "or", "that", "the", "their", "there", "these",
            "this", "those", "was", "were", "will", "with",
        }
        expected_terms = {
            term
            for fact in facts
            for term in re.findall(r"[a-z0-9]+", fact.lower())
            if len(term) > 2 and term not in stop_words
        }
        if not expected_terms:
            return 0.0
        actual_terms = set(re.findall(r"[a-z0-9]+", answer.lower()))
        return len(expected_terms & actual_terms) / len(expected_terms)

    @classmethod
    def _is_refusal(cls, answer: str) -> bool:
        normalized = cls._normalize_eval_text(answer)
        refusal_markers = (
            "not available in the selected source documents",
            "could not find information",
            "couldn t find information",
            "cannot answer that question",
            "outside the scope",
            "not provide that information",
            "do not have enough information",
            "unable to answer",
            "not enough information",
        )
        return any(marker in normalized for marker in refusal_markers)

    def _fast_optimize(
        self,
        agent: AgentDefinition,
        eval_results: list,
        scorecard: Scorecard,
        iteration_num: int
    ) -> tuple[AgentDefinition, IterationLog]:
        """Perform simple deterministic optimization without LLM calls."""
        import copy
        changes = []
        optimized = copy.deepcopy(agent)

        # Classify failures
        failure_counts = {}
        for result in eval_results:
            failure_type = result.get("failure_type")
            if failure_type and result.get("score", 1.0) < 0.8:
                failure_counts[failure_type] = failure_counts.get(failure_type, 0) + 1

        # Apply simple heuristics based on failure types
        if "retrieval_miss" in failure_counts and failure_counts["retrieval_miss"] > 5:
            # Increase top_k to get more context
            old_value = optimized.retrieval.top_k
            optimized.retrieval.top_k = min(old_value + 3, 10)
            changes.append(IterationChange(
                component="retrieval",
                parameter="top_k",
                old_value=str(old_value),
                new_value=str(optimized.retrieval.top_k),
                reason=f"Increase retrieval coverage (retrieval_miss: {failure_counts['retrieval_miss']} cases)",
                failures_addressed=[r["test_id"] for r in eval_results if r.get("failure_type") == "retrieval_miss"]
            ))

        if "grounding_error" in failure_counts and failure_counts["grounding_error"] > 3:
            # Add constraint to cite sources
            if "Cite source document names" not in optimized.output_contract.constraints:
                optimized.output_contract.constraints.append("Cite source document names")
                changes.append(IterationChange(
                    component="output_contract",
                    parameter="add_constraint",
                    old_value="",
                    new_value="Cite source document names",
                    reason=f"Improve source citation (grounding_error: {failure_counts['grounding_error']} cases)",
                    failures_addressed=[r["test_id"] for r in eval_results if r.get("failure_type") == "grounding_error"]
                ))

        # Create iteration log
        iter_log = IterationLog(
            iteration_num=iteration_num,
            changes=changes,
            failures_before=scorecard.failed,
            score_before=scorecard.overall_score,
            notes=f"Fast Mode deterministic optimization based on {len(failure_counts)} failure types"
        )

        return optimized, iter_log

    def _save_artifact(self, path: Path, obj):
        """Save artifact to file."""
        with open(path, 'w', encoding='utf-8') as f:
            if hasattr(obj, 'model_dump_json'):
                f.write(obj.model_dump_json(indent=2))
            elif isinstance(obj, list):
                json.dump(
                    [
                        item.model_dump(mode="json")
                        if hasattr(item, "model_dump")
                        else item
                        for item in obj
                    ],
                    f,
                    indent=2,
                    default=str,
                )
            else:
                json.dump(obj, f, indent=2, default=str)
