"""
Report Generator component for creating honest quality reports.
"""

from typing import List
from datetime import datetime
from ..core.base import ComponentBase
from ..core.models import (
    AgentDefinition, EvaluationSet, Scorecard, IterationLog,
    QualityReport, TestCase
)


class ReportGenerator(ComponentBase):
    """Generates honest quality reports."""

    def execute(
        self,
        agent_definition: AgentDefinition,
        evaluation_set: EvaluationSet,
        scorecard: Scorecard,
        iteration_logs: List[IterationLog]
    ) -> QualityReport:
        """
        Generate quality report.

        Args:
            agent_definition: Final agent definition
            evaluation_set: Evaluation set used
            scorecard: Final scorecard
            iteration_logs: All iteration logs

        Returns:
            QualityReport
        """
        # Identify remaining failures
        remaining_failures = self._identify_remaining_failures(
            evaluation_set, scorecard
        )

        # Analyze failures
        failure_analysis = self._analyze_failures(
            evaluation_set, scorecard, iteration_logs
        )

        # Determine confidence level
        confidence_level = self._determine_confidence(scorecard, iteration_logs)
        if evaluation_set.fast_mode and confidence_level == "high":
            confidence_level = "medium"

        # Generate recommendations
        recommendations = self._generate_recommendations(
            scorecard,
            failure_analysis,
            iteration_logs,
            evaluation_set.fast_mode,
        )

        # Create report
        report = QualityReport(
            agent_definition=agent_definition,
            evaluation_set=evaluation_set,
            scorecard=scorecard,
            iteration_logs=iteration_logs,
            remaining_failures=remaining_failures,
            failure_analysis=failure_analysis,
            confidence_level=confidence_level,
            recommendations=recommendations,
            generated_at=datetime.utcnow()
        )

        return report

    def _identify_remaining_failures(
        self,
        evaluation_set: EvaluationSet,
        scorecard: Scorecard
    ) -> List[str]:
        """Identify test cases that still fail."""
        failures = []

        for test_case in evaluation_set.test_cases:
            if test_case.score is not None and test_case.score < 0.8:
                failures.append(test_case.id)

        return failures

    def _analyze_failures(
        self,
        evaluation_set: EvaluationSet,
        scorecard: Scorecard,
        iteration_logs: List[IterationLog]
    ) -> dict:
        """Analyze why failures remain."""
        analysis = {}

        # Group failures by type
        for test_case in evaluation_set.test_cases:
            if test_case.score is not None and test_case.score < 0.8:
                failure_type = test_case.failure_type or "unknown"
                if failure_type not in analysis:
                    analysis[failure_type] = {
                        "count": 0,
                        "test_cases": [],
                        "reason": ""
                    }
                analysis[failure_type]["count"] += 1
                analysis[failure_type]["test_cases"].append(test_case.id)

        # Add reasons based on failure type
        for failure_type, data in analysis.items():
            if failure_type == "retrieval_miss":
                data["reason"] = "Documents may not contain sufficient information or retrieval parameters need adjustment"
            elif failure_type == "prompt_defect":
                data["reason"] = "System prompt may need clarification or additional instructions"
            elif failure_type == "hallucination":
                data["reason"] = "Agent is generating information not in documents; grounding constraints may be needed"
            elif failure_type == "wrong_refusal":
                data["reason"] = "Scope boundaries may be unclear; refusal logic needs refinement"
            elif failure_type == "grounding_error":
                data["reason"] = "Agent not properly citing sources; source citation instructions needed"
            else:
                data["reason"] = "Unknown cause; requires manual investigation"

        return analysis

    def _determine_confidence(
        self,
        scorecard: Scorecard,
        iteration_logs: List[IterationLog]
    ) -> str:
        """Determine overall confidence level."""
        score = scorecard.overall_score

        if scorecard.failed > 0 and score >= 0.9:
            return "medium"
        if score >= 0.9:
            return "high"
        elif score >= 0.7:
            return "medium"
        elif score >= 0.5:
            return "low"
        else:
            return "very_low"

    def _generate_recommendations(
        self,
        scorecard: Scorecard,
        failure_analysis: dict,
        iteration_logs: List[IterationLog],
        fast_mode: bool = False,
    ) -> List[str]:
        """Generate recommendations for improvement."""
        recommendations = []

        # Based on overall score
        if scorecard.overall_score < 0.7:
            recommendations.append("Overall score is below 70%. Consider additional iterations or manual review.")

        # Based on grounding rate
        if scorecard.grounding_rate < 0.8:
            recommendations.append("Grounding rate is low. Strengthen source citation requirements in system prompt.")

        # Based on refusal accuracy
        if scorecard.refusal_accuracy < 0.8:
            recommendations.append("Refusal accuracy needs improvement. Clarify scope boundaries in system prompt.")

        # Based on failure types
        for failure_type, data in failure_analysis.items():
            if data["count"] > 3:
                recommendations.append(
                    f"Multiple {failure_type} failures ({data['count']}). {data['reason']}"
                )

        # Based on iteration progress
        if iteration_logs:
            last_log = iteration_logs[-1]
            if last_log.score_after <= last_log.score_before:
                recommendations.append(
                    "Last iteration did not improve score. Consider different optimization strategy or manual intervention."
                )

        # If score is very high
        if scorecard.overall_score >= 0.95:
            if scorecard.failed == 0:
                recommendations.append("Excellent performance across the evaluated cases.")
            else:
                recommendations.append(
                    f"{scorecard.failed} evaluation cases still fail; review them before deployment."
                )

        if fast_mode:
            recommendations.append(
                "Fast Mode uses deterministic checks; run a full build with LLM judging "
                "before treating this score as a release decision."
            )

        return recommendations if recommendations else ["Agent performs well. No major recommendations."]

    def format_report(self, report: QualityReport) -> str:
        """Format report as readable text."""
        lines = []
        lines.append("=" * 80)
        lines.append("FORGEAI QUALITY REPORT")
        lines.append("=" * 80)
        lines.append(f"Generated: {report.generated_at.strftime('%Y-%m-%d %H:%M:%S UTC')}")
        lines.append("")

        # Agent info
        lines.append("AGENT DEFINITION")
        lines.append("-" * 80)
        lines.append(f"Name: {report.agent_definition.name}")
        lines.append(f"Description: {report.agent_definition.description}")
        lines.append(f"Version: {report.agent_definition.version}")
        lines.append("")

        # Scorecard
        lines.append("FINAL SCORECARD")
        lines.append("-" * 80)
        lines.append(f"Overall Score: {report.scorecard.overall_score:.2%}")
        lines.append(f"Passed: {report.scorecard.passed}/{report.scorecard.total_cases}")
        lines.append(f"Failed: {report.scorecard.failed}/{report.scorecard.total_cases}")
        lines.append(f"Grounding Rate: {report.scorecard.grounding_rate:.2%}")
        lines.append(f"Refusal Accuracy: {report.scorecard.refusal_accuracy:.2%}")
        lines.append("")

        # Iterations
        lines.append("OPTIMIZATION ITERATIONS")
        lines.append("-" * 80)
        for log in report.iteration_logs:
            lines.append(f"Iteration {log.iteration_num}:")
            lines.append(f"  Score: {log.score_before:.2%} -> {log.score_after:.2%}")
            lines.append(f"  Failures: {log.failures_before} -> {log.failures_after}")
            lines.append(f"  Changes: {len(log.changes)}")
            for change in log.changes:
                lines.append(
                    f"    {change.component}.{change.parameter}: "
                    f"{change.old_value!s} -> {change.new_value!s}"
                )
                lines.append(f"      Why: {change.reason}")
                if change.failures_addressed:
                    lines.append(
                        f"      Failures addressed: {', '.join(change.failures_addressed)}"
                    )
        lines.append("")

        # Failures
        lines.append("REMAINING FAILURES")
        lines.append("-" * 80)
        if report.remaining_failures:
            lines.append(f"Failed test cases: {', '.join(report.remaining_failures)}")
        else:
            lines.append("No remaining failures.")
        lines.append("")

        # Failure analysis
        lines.append("FAILURE ANALYSIS")
        lines.append("-" * 80)
        for failure_type, data in report.failure_analysis.items():
            lines.append(f"{failure_type}: {data['count']} cases")
            lines.append(f"  Reason: {data['reason']}")
            lines.append(f"  Cases: {', '.join(data['test_cases'])}")
        lines.append("")

        # Confidence
        lines.append("CONFIDENCE LEVEL")
        lines.append("-" * 80)
        lines.append(f"Overall confidence: {report.confidence_level.upper()}")
        lines.append("")

        # Recommendations
        lines.append("RECOMMENDATIONS")
        lines.append("-" * 80)
        for i, rec in enumerate(report.recommendations, 1):
            lines.append(f"{i}. {rec}")
        lines.append("")

        lines.append("=" * 80)

        return "\n".join(lines)
