"""
Critic-Optimizer component for iterative agent improvement.
"""

from typing import List, Dict
from ..core.base import Optimizer
from ..core.models import (
    AgentDefinition, TestCase, IterationLog, IterationChange,
    FailureType, Scorecard, RetrievalConfig, ToolType
)
from ..core.llm_client import get_llm_client
from ..core.config import settings


class CriticOptimizer(Optimizer):
    """Optimizes agent through iterative criticism and fixes."""

    def __init__(self, max_iterations: int = None):
        self.llm = get_llm_client()
        self.max_iterations = max_iterations or settings.max_iterations

    def optimize(
        self,
        agent: AgentDefinition,
        eval_results: List[Dict],
        scorecard: Scorecard
    ) -> tuple[AgentDefinition, IterationLog]:
        """
        Optimize agent based on evaluation results.

        Args:
            agent: Current agent definition
            eval_results: List of evaluation results
            scorecard: Current scorecard

        Returns:
            Tuple of (optimized agent, iteration log)
        """
        # Classify failures
        failure_analysis = self._classify_failures(eval_results)

        # Generate optimization plan
        changes = self._generate_optimization_plan(agent, failure_analysis, scorecard)

        # Apply changes
        optimized_agent = self._apply_changes(agent, changes)

        # Create iteration log
        iteration_log = IterationLog(
            iteration_num=1,  # Will be incremented by caller
            changes=changes,
            failures_before=scorecard.failed,
            score_before=scorecard.overall_score,
            notes=f"Optimized based on {len(failure_analysis)} failures"
        )

        return optimized_agent, iteration_log

    def _classify_failures(self, eval_results: List[Dict]) -> Dict[FailureType, List[str]]:
        """Classify failures by type."""
        failures = {}

        for result in eval_results:
            failure_type = result.get("failure_type")
            if failure_type and result.get("score", 1.0) < 0.8:
                if failure_type not in failures:
                    failures[failure_type] = []
                failures[failure_type].append(result.get("test_id", "unknown"))

        return failures

    def _generate_optimization_plan(
        self,
        agent: AgentDefinition,
        failure_analysis: Dict[FailureType, List[str]],
        scorecard: Scorecard
    ) -> List[IterationChange]:
        """Generate optimization plan using LLM."""
        # Load prompt
        prompt = self._load_prompt("critic_optimizer.txt")
        prompt = prompt.format(
            agent_definition=agent.model_dump_json(indent=2),
            evaluation_results=self._format_eval_results(failure_analysis, scorecard),
            failure_analysis=self._format_failure_analysis(failure_analysis)
        )

        if not failure_analysis:
            return []

        schema = {
            "type": "object",
            "properties": {
                "changes": {
                    "type": "array",
                    "minItems": 1,
                    "items": {
                        "type": "object",
                        "properties": {
                            "component": {
                                "type": "string",
                                "enum": ["prompt", "retrieval", "tools", "output_contract"],
                            },
                            "parameter": {"type": "string"},
                            "old_value": {"type": "string"},
                            "new_value": {"type": "string"},
                            "reason": {"type": "string"},
                            "failures_addressed": {
                                "type": "array",
                                "items": {"type": "string"},
                                "minItems": 1,
                            },
                        },
                        "required": [
                            "component",
                            "parameter",
                            "old_value",
                            "new_value",
                            "reason",
                            "failures_addressed",
                        ],
                    },
                },
                "notes": {"type": "string"},
            },
            "required": ["changes", "notes"],
        }
        retry_prompt = (
            "\n\nReturn a valid JSON object matching the schema exactly. "
            "The changes array must be nonempty when failures remain. "
            "Every change must target one or more listed failure IDs. Use only supported "
            "parameters, and set each old_value to the agent's exact current value."
        )
        for attempt in range(2):
            try:
                data = self.llm.generate_structured(
                    prompt + (retry_prompt if attempt else ""),
                    schema,
                )
                if not isinstance(data, dict) or not isinstance(data.get("changes"), list):
                    raise ValueError("Optimizer response must contain a changes array.")
                changes = [
                    IterationChange.model_validate(change)
                    for change in data["changes"]
                ]
                failed_ids = {
                    test_id
                    for test_ids in failure_analysis.values()
                    for test_id in test_ids
                }
                for change in changes:
                    if (
                        not change.failures_addressed
                        or not set(change.failures_addressed) <= failed_ids
                    ):
                        raise ValueError(
                            "Every optimizer change must cite one or more failed "
                            "test-case IDs."
                        )
                    self._validate_change(agent, change)
                if failed_ids and not changes:
                    raise ValueError(
                        "Optimizer omitted targeted changes despite remaining failures."
                    )
                return changes
            except (TypeError, ValueError, KeyError) as error:
                if attempt:
                    raise ValueError(
                        f"Optimizer returned an invalid targeted-change plan: {error}"
                    ) from error

        return []

    def _validate_change(self, agent: AgentDefinition, change: IterationChange) -> None:
        """Reject unsupported or inaccurate changes before they enter the iteration log."""
        if change.component == "retrieval":
            current = agent.retrieval.model_dump()
            if change.parameter not in current:
                raise ValueError(f"Unsupported retrieval parameter: {change.parameter}")
            change.old_value = current[change.parameter]
            value = change.new_value
            if change.parameter == "rerank":
                value = self._as_bool(value)
            elif change.parameter in {"chunk_size", "chunk_overlap", "top_k"}:
                value = int(value)
            else:
                value = float(value)
            RetrievalConfig.model_validate({**current, change.parameter: value})
            return

        if change.component == "output_contract":
            current = agent.output_contract.model_dump()
            if change.parameter not in {
                "include_sources", "include_confidence", "format", "add_constraint"
            }:
                raise ValueError(
                    f"Unsupported output-contract parameter: {change.parameter}"
                )
            if change.parameter != "add_constraint":
                change.old_value = current[change.parameter]
            if change.parameter in {"include_sources", "include_confidence"}:
                self._as_bool(change.new_value)
            elif change.parameter == "format" and change.new_value not in {
                "text", "json", "markdown"
            }:
                raise ValueError(f"Unsupported output format: {change.new_value}")
            elif change.parameter == "add_constraint" and not str(change.new_value).strip():
                raise ValueError("An output-contract constraint cannot be empty.")
            return

        if change.component == "tools":
            if change.parameter not in {"add", "remove"}:
                raise ValueError(f"Unsupported tool operation: {change.parameter}")
            try:
                tool_type = ToolType(change.new_value)
            except ValueError as error:
                raise ValueError(f"Unsupported tool: {change.new_value}") from error
            if change.parameter == "add" and tool_type not in agent.tools:
                raise ValueError(
                    "Optimizer cannot add tools that intake did not select."
                )
            if change.parameter == "remove" and tool_type not in agent.tools:
                raise ValueError("Optimizer cannot remove a tool that is not selected.")
            return

        if change.component == "prompt":
            if change.parameter not in {"full_replace", "append", "prepend"}:
                raise ValueError(f"Unsupported prompt operation: {change.parameter}")
            if not isinstance(change.new_value, str) or not change.new_value.strip():
                raise ValueError("Prompt changes must contain nonempty text.")
            return

        raise ValueError(f"Unsupported optimization component: {change.component}")

    @staticmethod
    def _as_bool(value) -> bool:
        if isinstance(value, bool):
            return value
        if isinstance(value, str) and value.lower() in {"true", "false"}:
            return value.lower() == "true"
        raise ValueError(f"Expected a boolean value, received {value!r}.")

    def _format_eval_results(
        self,
        failure_analysis: Dict[FailureType, List[str]],
        scorecard: Scorecard
    ) -> str:
        """Format evaluation results for prompt."""
        results = "Evaluation Results:\n"
        results += f"Overall Score: {scorecard.overall_score:.2f}\n"
        results += f"Passed: {scorecard.passed}/{scorecard.total_cases}\n"
        results += f"Failed: {scorecard.failed}/{scorecard.total_cases}\n"
        results += f"Grounding Rate: {scorecard.grounding_rate:.2f}\n"
        results += f"Refusal Accuracy: {scorecard.refusal_accuracy:.2f}\n\n"

        results += "Failures by Type:\n"
        for failure_type, test_ids in failure_analysis.items():
            results += f"  {failure_type}: {len(test_ids)} cases\n"

        return results

    def _format_failure_analysis(
        self,
        failure_analysis: Dict[FailureType, List[str]]
    ) -> str:
        """Format failure analysis for prompt."""
        analysis = "Failure Analysis:\n"

        for failure_type, test_ids in failure_analysis.items():
            analysis += f"\n{failure_type}:\n"
            analysis += f"  Affected test cases: {', '.join(test_ids[:5])}"
            if len(test_ids) > 5:
                analysis += f" ... and {len(test_ids) - 5} more"
            analysis += "\n"

        return analysis

    def _apply_changes(
        self,
        agent: AgentDefinition,
        changes: List[IterationChange]
    ) -> AgentDefinition:
        """Apply changes to agent definition."""
        import copy

        # Deep copy to avoid modifying original
        optimized = copy.deepcopy(agent)

        for change in changes:
            component = change.component

            if component == "retrieval":
                optimized = self._apply_retrieval_change(optimized, change)
            elif component == "prompt":
                optimized = self._apply_prompt_change(optimized, change)
            elif component == "tools":
                optimized = self._apply_tool_change(optimized, change)
            elif component == "output_contract":
                optimized = self._apply_output_contract_change(optimized, change)

        return optimized

    def _apply_retrieval_change(
        self,
        agent: AgentDefinition,
        change: IterationChange
    ) -> AgentDefinition:
        """Apply retrieval configuration change."""
        param = change.parameter
        value = change.new_value

        if param == "chunk_size":
            agent.retrieval.chunk_size = int(value)
        elif param == "chunk_overlap":
            agent.retrieval.chunk_overlap = int(value)
        elif param == "top_k":
            agent.retrieval.top_k = int(value)
        elif param == "similarity_threshold":
            agent.retrieval.similarity_threshold = float(value)
        elif param == "rerank":
            agent.retrieval.rerank = self._as_bool(value)

        return agent

    def _apply_prompt_change(
        self,
        agent: AgentDefinition,
        change: IterationChange
    ) -> AgentDefinition:
        """Apply system prompt change."""
        # For prompt changes, we append or replace sections
        if change.parameter == "full_replace":
            agent.system_prompt = change.new_value
        elif change.parameter == "append":
            agent.system_prompt += "\n\n" + change.new_value
        elif change.parameter == "prepend":
            agent.system_prompt = change.new_value + "\n\n" + agent.system_prompt

        return agent

    def _apply_tool_change(
        self,
        agent: AgentDefinition,
        change: IterationChange
    ) -> AgentDefinition:
        """Apply tool change."""
        from ..core.models import ToolType

        if change.parameter == "add":
            tool_type = ToolType(change.new_value)
            if tool_type not in agent.tools:
                agent.tools.append(tool_type)
        elif change.parameter == "remove":
            agent.tools = [t for t in agent.tools if t.value != change.new_value]

        return agent

    def _apply_output_contract_change(
        self,
        agent: AgentDefinition,
        change: IterationChange
    ) -> AgentDefinition:
        """Apply output contract change."""
        param = change.parameter

        if param == "include_sources":
            agent.output_contract.include_sources = self._as_bool(change.new_value)
        elif param == "include_confidence":
            agent.output_contract.include_confidence = self._as_bool(change.new_value)
        elif param == "format":
            agent.output_contract.format = change.new_value
        elif param == "add_constraint":
            agent.output_contract.constraints.append(change.new_value)

        return agent

    def _load_prompt(self, prompt_file: str) -> str:
        """Load prompt from file."""
        from pathlib import Path
        prompt_path = Path(__file__).parent.parent.parent / "prompts" / prompt_file
        with open(prompt_path, 'r', encoding='utf-8') as f:
            return f.read()

    def _parse_changes(self, response: str) -> List[IterationChange]:
        """Parse changes from LLM response."""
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

        changes = []
        for change_data in data.get("changes", []):
            change = IterationChange(**change_data)
            changes.append(change)

        return changes
