"""
Core data models for ForgeAI system.
All models use Pydantic for validation and serialization.
"""

from pydantic import BaseModel, Field, field_validator
from typing import List, Dict, Optional, Any, Literal
from enum import Enum
from datetime import datetime
from .topic_utils import is_meta_topic


class FailureType(str, Enum):
    """Types of failures in evaluation."""
    RETRIEVAL_MISS = "retrieval_miss"
    PROMPT_DEFECT = "prompt_defect"
    HALLUCINATION = "hallucination"
    WRONG_REFUSAL = "wrong_refusal"
    GROUNDING_ERROR = "grounding_error"
    UNKNOWN = "unknown"


class TestCaseType(str, Enum):
    """Types of test cases."""
    ANSWERABLE = "answerable"
    OUT_OF_SCOPE = "out_of_scope"
    EDGE_CASE = "edge_case"


class ToolType(str, Enum):
    """Available tools in the registry."""
    CSV_LOOKUP = "csv_lookup"
    CALCULATOR = "calculator"
    HTTP_API = "http_api"
    CURRENT_DATE = "current_date"


class RequirementsDocument(BaseModel):
    """Structured requirements document from intake interviewer."""
    scope: str = Field(..., description="What the agent should handle")
    audience: str = Field(..., description="Who will use the agent")
    tone: str = Field(..., description="Desired tone (professional, casual, etc.)")
    must_answer_topics: List[str] = Field(
        default_factory=list,
        description="Topics the agent must be able to answer"
    )
    must_refuse_topics: List[str] = Field(
        default_factory=list,
        description="Topics the agent must refuse to answer"
    )
    tool_needs: List[ToolType] = Field(
        default_factory=list,
        description="Tools needed for this agent"
    )
    clarifying_questions: List[Dict[str, str]] = Field(
        default_factory=list,
        description="Questions asked and answers received"
    )
    groundability_notes: Optional[str] = Field(
        None,
        description="Notes on document coverage"
    )

    @field_validator("must_answer_topics", mode="before")
    @classmethod
    def remove_meta_topics(cls, value):
        if not isinstance(value, list):
            return value
        return [
            topic for topic in value
            if not isinstance(topic, str) or not is_meta_topic(topic)
        ]

    @field_validator("clarifying_questions")
    @classmethod
    def limit_clarifying_questions(cls, value):
        if len(value) > 5:
            raise ValueError("Intake may include at most five clarifying questions.")
        return value

    class Config:
        json_schema_extra = {
            "example": {
                "scope": "Answer HR policy questions for shore staff",
                "audience": "Shore-based employees",
                "tone": "Professional and helpful",
                "must_answer_topics": ["leave policies", "benefits", "work hours"],
                "must_refuse_topics": ["personal advice", "legal opinions"],
                "tool_needs": ["current_date"],
                "clarifying_questions": [],
                "groundability_notes": None
            }
        }


class RetrievalConfig(BaseModel):
    """Retrieval configuration for RAG."""
    chunk_size: int = Field(default=512, ge=100, le=2048)
    chunk_overlap: int = Field(default=50, ge=0, le=512)
    embedding_model: str = Field(default="all-MiniLM-L6-v2")
    top_k: int = Field(default=5, ge=1, le=20)
    similarity_threshold: float = Field(default=0.7, ge=0.0, le=1.0)
    rerank: bool = Field(default=False)

    @field_validator('chunk_overlap')
    def validate_overlap(cls, v, info):
        if v >= info.data.get('chunk_size', 512):
            raise ValueError('chunk_overlap must be less than chunk_size')
        return v


class OutputContract(BaseModel):
    """Output contract for agent responses."""
    format: Literal["text", "json", "markdown"] = Field(default="text")
    structure: Optional[Dict[str, Any]] = Field(
        None,
        description="Expected structure for JSON format"
    )
    constraints: List[str] = Field(
        default_factory=list,
        description="Constraints on output (e.g., max length, must include sources)"
    )
    include_sources: bool = Field(default=True)
    include_confidence: bool = Field(default=False)


class AgentDefinition(BaseModel):
    """Complete agent definition."""
    name: str = Field(..., description="Agent name")
    description: str = Field(..., description="Agent description")
    system_prompt: str = Field(..., description="System prompt for the agent")
    retrieval: RetrievalConfig = Field(default_factory=RetrievalConfig)
    tools: List[ToolType] = Field(default_factory=list)
    output_contract: OutputContract = Field(default_factory=OutputContract)
    metadata: Dict[str, Any] = Field(
        default_factory=dict,
        description="Additional metadata"
    )
    version: str = Field(default="1.0.0")

    class Config:
        json_schema_extra = {
            "example": {
                "name": "hr_policy_assistant",
                "description": "Answers HR policy questions for shore staff",
                "system_prompt": "You are a helpful HR assistant...",
                "retrieval": {"chunk_size": 512, "chunk_overlap": 50},
                "tools": ["current_date"],
                "output_contract": {"format": "text", "include_sources": True}
            }
        }


class ExpectedResult(BaseModel):
    """Expected result for a test case."""
    answer: Optional[str] = Field(None, description="Expected answer (null for refusal)")
    grounding: List[str] = Field(
        default_factory=list,
        description="Source documents that should ground the answer"
    )
    should_refuse: bool = Field(default=False)
    key_facts: List[str] = Field(
        default_factory=list,
        description="Key facts that must be present in answer"
    )


class ActualResult(BaseModel):
    """Actual result from agent execution."""
    answer: str = Field(..., description="Agent's response")
    grounded: bool = Field(default=False)
    sources: List[str] = Field(default_factory=list)
    confidence: Optional[float] = Field(None, ge=0.0, le=1.0)
    tool_calls: List[str] = Field(default_factory=list)


class TestCase(BaseModel):
    """A single test case for evaluation."""
    id: str = Field(..., description="Unique test case ID")
    question: str = Field(..., description="Test question")
    type: TestCaseType = Field(..., description="Type of test case")
    expected: ExpectedResult = Field(default_factory=ExpectedResult)
    actual: Optional[ActualResult] = Field(None)
    score: Optional[float] = Field(None, ge=0.0, le=1.0)
    failure_type: Optional[FailureType] = Field(None)
    judge_notes: Optional[str] = Field(None)

    class Config:
        json_schema_extra = {
            "example": {
                "id": "test_001",
                "question": "What is the annual leave policy?",
                "type": "answerable",
                "expected": {
                    "answer": "Employees are entitled to 20 days annual leave",
                    "grounding": ["hr_policy.pdf"],
                    "should_refuse": False,
                    "key_facts": ["20 days", "annual leave"]
                }
            }
        }


class EvaluationSet(BaseModel):
    """Complete evaluation set."""
    name: str = Field(..., description="Evaluation set name")
    description: str = Field(..., description="Description of what this set tests")
    fast_mode: bool = Field(
        default=False,
        description="Whether evaluation uses deterministic checks instead of LLM judges"
    )
    test_cases: List[TestCase] = Field(default_factory=list)
    generation_prompt: str = Field(..., description="Prompt used to generate this set")
    created_at: datetime = Field(default_factory=datetime.utcnow)

    @field_validator('test_cases')
    def validate_min_cases(cls, v):
        minimum = 20
        if len(v) < minimum:
            raise ValueError(f'Evaluation set must have at least {minimum} test cases')
        return v


class IterationChange(BaseModel):
    """A single change made during optimization."""
    component: str = Field(..., description="Component changed (prompt, retrieval, etc.)")
    parameter: str = Field(..., description="Specific parameter changed")
    old_value: Any = Field(..., description="Previous value")
    new_value: Any = Field(..., description="New value")
    reason: str = Field(..., description="Why this change was made")
    failures_addressed: List[str] = Field(
        default_factory=list,
        description="Test case IDs this change addresses"
    )


class IterationLog(BaseModel):
    """Log of a single optimization iteration."""
    iteration_num: int = Field(..., ge=1)
    changes: List[IterationChange] = Field(default_factory=list)
    failures_before: int = Field(default=0)
    failures_after: int = Field(default=0)
    score_before: float = Field(default=0.0, ge=0.0, le=1.0)
    score_after: float = Field(default=0.0, ge=0.0, le=1.0)
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    notes: Optional[str] = Field(None)


class Scorecard(BaseModel):
    """Scorecard for an evaluation run."""
    total_cases: int = Field(default=0)
    passed: int = Field(default=0)
    failed: int = Field(default=0)
    overall_score: float = Field(default=0.0, ge=0.0, le=1.0)
    by_type: Dict[TestCaseType, float] = Field(default_factory=dict)
    by_failure: Dict[FailureType, int] = Field(default_factory=dict)
    grounding_rate: float = Field(default=0.0, ge=0.0, le=1.0)
    refusal_accuracy: float = Field(default=0.0, ge=0.0, le=1.0)


class QualityReport(BaseModel):
    """Final quality report."""
    agent_definition: AgentDefinition
    artifact_path: Optional[str] = Field(
        None,
        description="Filesystem path to this build's saved artifacts"
    )
    evaluation_set: EvaluationSet
    scorecard: Scorecard
    iteration_logs: List[IterationLog] = Field(default_factory=list)
    remaining_failures: List[str] = Field(
        default_factory=list,
        description="Test case IDs that still fail"
    )
    failure_analysis: Dict[str, Any] = Field(
        default_factory=dict,
        description="Analysis of why failures remain"
    )
    confidence_level: str = Field(
        default="medium",
        description="Overall confidence in the agent"
    )
    recommendations: List[str] = Field(
        default_factory=list,
        description="Recommendations for improvement"
    )
    generated_at: datetime = Field(default_factory=datetime.utcnow)


class GroundabilityReport(BaseModel):
    """Report from groundability guard."""
    is_groundable: bool = Field(..., description="Whether brief is groundable")
    coverage_score: float = Field(..., ge=0.0, le=1.0, description="Document coverage score")
    gap_analysis: List[Dict[str, str]] = Field(
        default_factory=list,
        description="Analysis of gaps between requirements and documents"
    )
    unsupported_topics: List[str] = Field(
        default_factory=list,
        description="Topics not supported by documents"
    )
    recommendation: str = Field(..., description="Recommendation (proceed/modify/abort)")


class DocumentInfo(BaseModel):
    """Information about a document."""
    path: str = Field(..., description="File path")
    type: str = Field(..., description="Document type (pdf, csv, txt)")
    size_bytes: int = Field(default=0)
    page_count: Optional[int] = Field(None)
    chunk_count: Optional[int] = Field(None)
    key_topics: List[str] = Field(default_factory=list)
    metadata: Dict[str, Any] = Field(default_factory=dict)


class Brief(BaseModel):
    """User brief for agent creation."""
    text: str = Field(..., description="Brief text")
    document_folder: str = Field(..., description="Path to document folder")
    metadata: Dict[str, Any] = Field(default_factory=dict)
