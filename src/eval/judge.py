"""
Judge component for evaluating agent responses with bias mitigation.
"""

import re
from typing import List, Dict, Optional
from ..core.base import Evaluator
from ..core.models import TestCase, AgentDefinition, Scorecard, FailureType, TestCaseType
from ..core.llm_client import get_llm_client
from ..core.config import settings


class Judge(Evaluator):
    """Evaluates agent responses with bias mitigation."""

    def __init__(self):
        self.llm = get_llm_client()
        self.judge_count = settings.judge_count  # Multiple independent judges

    def evaluate(
        self,
        test_case: TestCase,
        agent_definition: AgentDefinition,
        judge_count: Optional[int] = None
    ) -> Dict:
        """
        Evaluate a single test case.

        Args:
            test_case: Test case to evaluate
            agent_definition: Agent definition

        Returns:
            Evaluation result dict
        """
        if not test_case.actual:
            return {"error": "Agent not executed yet"}

        actual_refusal = self._is_refusal(test_case.actual.answer)
        expected_refusal = test_case.expected.should_refuse
        if expected_refusal:
            passed = actual_refusal
            return {
                "score": 1.0 if passed else 0.0,
                "grounded": False,
                "failure_type": None if passed else FailureType.WRONG_REFUSAL.value,
                "judge_notes": "Deterministic refusal check against the expected out-of-scope behavior.",
                "judge_count": 0,
                "individual_scores": [1.0 if passed else 0.0],
                "actual_refusal": actual_refusal,
                "expected_refusal": True,
            }

        result = self._judge_response(test_case, agent_definition, judge_count)
        result["actual_refusal"] = actual_refusal
        result["expected_refusal"] = False
        if actual_refusal:
            result["score"] = 0.0
            result["failure_type"] = FailureType.WRONG_REFUSAL.value
            result["judge_notes"] = (
                f"{result.get('judge_notes', '')} The agent refused an answerable question."
            ).strip()
        return result

    @staticmethod
    def _is_refusal(answer: str) -> bool:
        normalized = " ".join(
            re.findall(r"[a-z0-9]+", answer.lower())
        )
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

    def score(self, results: List[Dict]) -> Scorecard:
        """
        Score all evaluation results.

        Args:
            results: List of evaluation results

        Returns:
            Scorecard
        """
        total = len(results)
        if total == 0:
            return Scorecard()

        passed = sum(1 for r in results if r.get("score", 0) >= 0.8)
        failed = total - passed
        overall_score = sum(r.get("score", 0) for r in results) / total

        # Score by type
        by_type = {}
        for result in results:
            test_type = result.get("test_type", TestCaseType.ANSWERABLE)
            if test_type not in by_type:
                by_type[test_type] = []
            by_type[test_type].append(result.get("score", 0))

        for test_type, scores in by_type.items():
            by_type[test_type] = sum(scores) / len(scores) if scores else 0.0

        # Score by failure type
        by_failure = {}
        for result in results:
            failure_type = result.get("failure_type")
            if failure_type:
                by_failure[failure_type] = by_failure.get(failure_type, 0) + 1

        # Grounding rate
        grounding_cases = [
            result for result in results
            if result.get("test_type") != TestCaseType.OUT_OF_SCOPE
        ]
        grounded_count = sum(
            1 for result in grounding_cases if result.get("grounded", False)
        )
        grounding_rate = (
            grounded_count / len(grounding_cases)
            if grounding_cases else 0.0
        )

        # Refusal accuracy
        refusal_tests = [r for r in results if r.get("expected_refusal")]
        if refusal_tests:
            correct_refusals = sum(
                1 for r in refusal_tests
                if r.get("actual_refusal") == r.get("expected_refusal")
            )
            refusal_accuracy = correct_refusals / len(refusal_tests)
        else:
            refusal_accuracy = 0.0

        return Scorecard(
            total_cases=total,
            passed=passed,
            failed=failed,
            overall_score=overall_score,
            by_type=by_type,
            by_failure=by_failure,
            grounding_rate=grounding_rate,
            refusal_accuracy=refusal_accuracy
        )

    def _judge_response(
        self,
        test_case: TestCase,
        agent_definition: AgentDefinition,
        judge_count: Optional[int] = None
    ) -> Dict:
        """
        Judge agent response with bias mitigation.

        Uses multiple independent judges and aggregates results. A per-call
        count can be supplied for faster evaluation runs.
        """
        # Load prompt
        prompt = self._load_prompt("judge.txt")
        prompt = prompt.format(
            test_case=test_case.model_dump_json(indent=2),
            agent_response=test_case.actual.answer if test_case.actual else "",
            grounding_context=self._format_grounding(test_case)
        )

        # Run multiple judges
        judgments = []
        for i in range(judge_count if judge_count is not None else self.judge_count):
            for attempt in range(2):
                retry_instruction = (
                    "\n\nYour previous response did not contain valid JSON. "
                    "Return one complete JSON object only, with score, grounded, "
                    "failure_type, judge_notes, strengths, and weaknesses."
                    if attempt else ""
                )
                response = self.llm.generate(prompt + retry_instruction)
                try:
                    judgment = self._parse_judgment(response)
                    break
                except ValueError:
                    if attempt == 1:
                        raise
            judgments.append(judgment)

        # Aggregate judgments (average score, majority vote for failure type)
        aggregated = self._aggregate_judgments(judgments)

        return aggregated

    def _format_grounding(self, test_case: TestCase) -> str:
        """Format grounding context for judge."""
        if not test_case.expected.grounding:
            return "No grounding sources specified."

        context = "Grounding Sources:\n"
        for source in test_case.expected.grounding:
            context += f"- {source}\n"

        if test_case.expected.key_facts:
            context += "\nExpected Key Facts:\n"
            for fact in test_case.expected.key_facts:
                context += f"- {fact}\n"

        return context

    def _load_prompt(self, prompt_file: str) -> str:
        """Load prompt from file."""
        from pathlib import Path
        prompt_path = Path(__file__).parent.parent.parent / "prompts" / prompt_file
        with open(prompt_path, 'r', encoding='utf-8') as f:
            return f.read()

    def _parse_judgment(self, response: str) -> Dict:
        """Parse judgment from LLM response."""
        import json

        if not response or not response.strip():
            raise ValueError(
                "The judge model returned an empty response. Retry the build, "
                "or use Fast Mode to skip LLM-based evaluation."
            )

        # Extract JSON
        if "```json" in response:
            response = response.split("```json")[1].split("```")[0].strip()
        elif "```" in response:
            response = response.split("```")[1].split("```")[0].strip()

        start = response.find("{")
        end = response.rfind("}") + 1
        if start < 0 or end <= start:
            raise ValueError(
                "The judge model response did not contain a JSON object. "
                f"Response was: {response[:300]!r}"
            )
        json_str = response[start:end]

        try:
            data = json.loads(json_str)
        except json.JSONDecodeError as error:
            raise ValueError(
                "The judge model returned invalid JSON. "
                f"Response was: {json_str[:300]!r}"
            ) from error
        if not isinstance(data, dict):
            raise ValueError("The judge response must be a JSON object.")
        if not isinstance(data.get("score"), (int, float)) or isinstance(data.get("score"), bool):
            raise ValueError("The judge JSON must include a numeric score.")
        if not 0 <= data["score"] <= 1:
            raise ValueError("The judge score must be between 0 and 1.")
        if not isinstance(data.get("grounded"), bool):
            raise ValueError("The judge JSON must include a boolean grounded value.")
        failure_type = data.get("failure_type")
        allowed_failure_types = {failure.value for failure in FailureType}
        if failure_type is not None and failure_type not in allowed_failure_types:
            raise ValueError(
                "The judge failure_type must be a supported failure category or null."
            )
        return data

    def _aggregate_judgments(self, judgments: List[Dict]) -> Dict:
        """
        Aggregate multiple judgments.

        Bias mitigation strategies:
        - Average scores (reduces individual bias)
        - Majority vote for failure type
        - Check for consensus
        """
        if not judgments:
            return {"score": 0.0, "grounded": False, "failure_type": FailureType.UNKNOWN}

        # Average score
        scores = [j.get("score", 0) for j in judgments]
        avg_score = sum(scores) / len(scores)

        # Majority vote for grounded
        grounded_votes = sum(1 for j in judgments if j.get("grounded", False))
        grounded = grounded_votes > len(judgments) / 2

        # Majority vote for failure type
        failure_types = [j.get("failure_type") for j in judgments if j.get("failure_type")]
        if failure_types:
            from collections import Counter
            most_common = Counter(failure_types).most_common(1)[0][0]
        else:
            most_common = None

        # Aggregate notes
        all_notes = [j.get("judge_notes", "") for j in judgments]
        notes = " | ".join(filter(None, all_notes))

        return {
            "score": avg_score,
            "grounded": grounded,
            "failure_type": most_common,
            "judge_notes": notes,
            "judge_count": len(judgments),
            "individual_scores": scores
        }
