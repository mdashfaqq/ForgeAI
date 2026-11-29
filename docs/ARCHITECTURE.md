# ForgeAI Architecture Documentation

## System Overview

ForgeAI is a multi-stage pipeline that autonomously builds, tests, and optimizes AI agents. The system follows a factory pattern where each component has a specific responsibility and produces well-defined artifacts.

## Architecture Diagram

```
┌─────────────┐
│   Brief     │
│ + Documents │
└──────┬──────┘
       │
       ▼
┌──────────────────┐
│ Intake           │
│ Interviewer      │──► Requirements Document
└──────┬───────────┘
       │
       ▼
┌──────────────────┐
│ Groundability    │
│ Guard            │──► Groundability Report
└──────┬───────────┘
       │ (if groundable)
       ▼
┌──────────────────┐
│ Agent            │
│ Generator        │──► Agent Definition
└──────┬───────────┘
       │
       ▼
┌──────────────────┐
│ Eval             │
│ Generator        │──► Evaluation Set
└──────┬───────────┘
       │
       ▼
┌──────────────────────────────┐
│ Evaluation & Optimization     │
│   ┌────────┐   ┌──────────┐ │
│   │ Judge  │   │ Critic   │ │
│   │        │   │ Optimizer│ │
│   └───┬────┘   └────┬─────┘ │
│       │              │       │
│       └──────┬───────┘       │
│              ▼               │
│    Iteration Loop (max 3)    │
└──────────┬───────────────────┘
           │
           ▼
┌──────────────────┐
│ Report           │
│ Generator        │──► Quality Report
└──────────────────┘
           │
           ▼
┌──────────────────┐
│ Chat Runner      │──► Runnable Agent
└──────────────────┘
```

## Component Details

### 1. Intake Interviewer

**Purpose:** Gather structured requirements from a brief.

**Inputs:**
- Brief text (one paragraph)
- Document folder path

**Outputs:**
- RequirementsDocument (scope, audience, tone, topics, tool needs)

**Process:**
1. Parse all documents in folder
2. Generate document summary
3. Ask up to 5 clarifying questions (interactive mode)
4. Generate structured requirements using LLM

**Key Design Decisions:**
- Limited to 5 questions to prevent endless dialogue
- Supports both interactive and non-interactive modes
- Documents are parsed first to inform questions

**Bias Mitigation:**
- Questions are based on document content, not assumptions
- Structured output ensures consistent requirements format

### 2. Groundability Guard

**Purpose:** Ensure requirements are supported by documents.

**Inputs:**
- RequirementsDocument
- List of DocumentInfo

**Outputs:**
- GroundabilityReport (is_groundable, coverage_score, gaps)

**Process:**
1. Map must-answer topics to document coverage
2. Use LLM to analyze gaps
3. Apply heuristic validation
4. Recommend proceed/modify/abort

**Key Design Decisions:**
- Conservative approach: better to fail early than build hallucinating agent
- Combines LLM analysis with rule-based heuristics
- Coverage threshold of 70% for groundability

**Bias Mitigation:**
- Rule-based checks override LLM judgment
- Explicit gap analysis prevents false positives

### 3. Agent Generator

**Purpose:** Create complete agent definition.

**Inputs:**
- RequirementsDocument
- List of DocumentInfo

**Outputs:**
- AgentDefinition (system prompt, retrieval, tools, output contract)

**Process:**
1. Generate document context
2. Use LLM to generate agent definition
3. Validate tool selection against requirements
4. Ensure only necessary tools are included

**Key Design Decisions:**
- Tool selection is validated by both LLM and rules
- Retrieval parameters are based on document characteristics
- System prompt includes specific grounding instructions

**Bias Mitigation:**
- Tool selection is double-checked against requirements
- Structured output ensures all required fields are present

### 4. Eval Generator

**Purpose:** Create comprehensive test set from documents.

**Inputs:**
- RequirementsDocument
- List of DocumentInfo

**Outputs:**
- Full QA: EvaluationSet with 20+ test cases and expected results
- Fast Mode: 20-case source-grounded sample for a preliminary result

**Process:**
1. Full QA extracts document content and uses the LLM to generate test cases.
2. Fast Mode uses deterministic source-fact templates and skips the generation call.
3. Ensure coverage across answerable, out-of-scope, and edge cases.
4. Include expected grounding and key facts.

**Key Design Decisions:**
- Full QA requires at least 20 cases: 12 answerable, 4 out-of-scope, and 4 edge cases.
- Fast Mode also evaluates at least 20 representative cases, using deterministic fact and citation checks.
- Fast Mode is a preliminary check; it runs one evaluation pass without optimization reruns.

**Bias Mitigation:**
- Generation prompt explicitly requires diversity
- Expected results include specific grounding sources
- Test case types are enforced

### 5. Judge

**Purpose:** Evaluate agent responses with bias mitigation.

**Inputs:**
- TestCase
- AgentDefinition

**Outputs:**
- Evaluation result (score, grounded, failure_type)

**Process:**
1. Run agent on test case
2. Use multiple independent judges (default: 3)
3. Aggregate judgments (average score, majority vote)
4. Classify failure type

**Key Design Decisions:**
- Multiple judges reduce individual bias
- Aggregation strategies: average for scores, majority for categories
- Explicit failure classification

**Bias Mitigation Strategies:**
- **Position bias:** Judges see same input order
- **Self-preference:** Comparison against expected answer, not itself
- **Verbosity bias:** Score based on content, not length
- **Consensus:** Individual scores tracked for outlier detection

### 6. Critic-Optimizer

**Purpose:** Iteratively improve agent based on evaluation results.

**Inputs:**
- AgentDefinition
- Evaluation results
- Scorecard

**Outputs:**
- Optimized AgentDefinition
- IterationLog

**Process:**
1. Classify failures by type
2. Generate optimization plan using LLM
3. Apply targeted fixes (not full regeneration)
4. Log all changes with rationale

**Key Design Decisions:**
- Maximum 3 iterations to prevent over-optimization
- Targeted fixes vs full regeneration
- Surgical changes to specific parameters

**Fix Strategies by Failure Type:**
- **Retrieval miss:** Adjust chunk_size, top_k, similarity_threshold
- **Prompt defect:** Clarify specific instructions, add examples
- **Hallucination:** Add grounding constraints, require citations
- **Wrong refusal:** Clarify scope boundaries, add examples
- **Grounding error:** Add source citation requirements

**Bias Mitigation:**
- Changes are logged for transparency
- Rationale required for each change
- Maximum iterations prevent runaway optimization

### 7. Report Generator

**Purpose:** Create honest quality report.

**Inputs:**
- AgentDefinition
- EvaluationSet
- Scorecard
- IterationLogs

**Outputs:**
- QualityReport (scorecard, analysis, recommendations)

**Process:**
1. Identify remaining failures
2. Analyze failure patterns
3. Determine confidence level
4. Generate recommendations

**Key Design Decisions:**
- Honest reporting: doesn't hide failures
- Confidence levels based on score ranges
- Specific, actionable recommendations

**Bias Mitigation:**
- Recommendations are data-driven
- Confidence level reflects actual performance
- Remaining failures are explicitly listed

### 8. Chat Runner

**Purpose:** Execute generated agents in a CLI interface.

**Inputs:**
- AgentDefinition
- Document folder

**Outputs:**
- Interactive chat session

**Process:**
1. Load and parse documents
2. Chunk documents per agent configuration
3. Embed chunks for retrieval
4. For each query:
   - Retrieve relevant chunks
   - Build context
   - Generate response
   - Execute tools if needed
   - Return response with sources

**Key Design Decisions:**
- Generic runner works for any generated agent
- Retrieval uses agent's specific parameters
- Tools are dynamically loaded from registry

## Data Flow

### Artifacts Produced

Each run produces the following artifacts in `artifacts/run_TIMESTAMP/`:

1. `requirements.json` - Structured requirements
2. `groundability.json` - Groundability analysis
3. `agent_definition.json` - Initial agent definition
4. `agent_iter1.json`, `agent_iter2.json`, etc. - Optimized agents
5. `evaluation_set.json` - Test cases
6. `scorecard_iter0.json`, etc. - Evaluation results per iteration
7. `quality_report.json` - Final quality report
8. `quality_report.txt` - Formatted human-readable report

### Data Models

All data models use Pydantic for validation and serialization. Key models:

- **Brief:** User input
- **RequirementsDocument:** Structured requirements
- **AgentDefinition:** Complete agent specification
- **EvaluationSet:** Test cases with expected results
- **TestCase:** Individual test with expected/actual results
- **Scorecard:** Aggregated evaluation metrics
- **IterationLog:** Changes made during optimization
- **QualityReport:** Final analysis and recommendations

## Tool Registry

The tool registry allows the factory to selectively attach tools based on requirements.

### Available Tools

1. **CSV Lookup** - Query CSV files
2. **Calculator** - Arithmetic operations
3. **HTTP API** - Public API calls (e.g., weather)
4. **Current Date** - Date/time retrieval

### Tool Selection Logic

Each tool implements `is_applicable(requirements)` which checks:
- Keywords in brief and topics
- Domain-specific patterns
- Explicit requirements

The generator suggests tools, but the registry validates and corrects the selection.

## Evaluation Framework

### Test Case Types

1. **Answerable:** Normal queries the agent should handle
2. **Out-of-Scope:** Questions the agent must refuse
3. **Edge Case:** Ambiguous, multi-document, or partial information

### Scoring Metrics

- **Overall Score:** Average across all test cases (0-1)
- **Pass/Fail:** Score >= 0.8 is pass
- **Grounding Rate:** Percentage of grounded answers
- **Refusal Accuracy:** Correct refusals for out-of-scope
- **By-Type Scores:** Performance per test case type
- **By-Failure Counts:** Distribution of failure types

### Failure Classification

- **Retrieval Miss:** Relevant context not retrieved
- **Prompt Defect:** Agent misunderstood instructions
- **Hallucination:** Made up information
- **Wrong Refusal:** Incorrect refusal behavior
- **Grounding Error:** Not properly grounded in sources

## Bias Mitigation Strategies

### 1. Multiple Independent Judges
- Reduces individual model bias
- Aggregation smooths outliers
- Individual scores tracked for analysis

### 2. Reference-Based Evaluation
- Comparison against expected answers
- Not self-evaluation
- Specific grounding requirements

### 3. Deterministic Checks
- Rule-based validation of LLM outputs
- Heuristic overrides where appropriate
- Conservative thresholds

### 4. Transparency
- All changes logged with rationale
- Individual judge scores visible
- Failure types explicitly classified

### 5. Iteration Limits
- Maximum 3 iterations prevents overfitting
- Each iteration must show improvement
- Early stopping if no improvement

## Error Handling

### Component-Level

Each component has try-catch blocks for:
- LLM API failures
- File I/O errors
- Parsing errors
- Validation errors

### Pipeline-Level

The orchestrator handles:
- Groundability failures (abort early)
- LLM unavailability (fallback options)
- Document parsing errors (warnings)
- Iteration stagnation (stop and report)

### User Communication

Clear error messages with:
- What failed
- Why it failed
- How to fix it
- Relevant context

## Performance Considerations

### LLM Usage

- Small models (Llama 3.2 3B) for cost efficiency
- Same model across stages for consistency
- Optional larger model for critical stages

### Document Processing

- Chunking to fit context windows
- Embedding caching (could be added)
- Lazy loading of large documents

### Evaluation

- Parallel test execution (could be added)
- Early stopping on excellent scores
- Efficient similarity search

## Extensibility

### Adding New Tools

1. Implement `BaseTool` interface
2. Register in tool registry
3. Update generator prompt

### Adding New Document Types

1. Extend `DocumentParser`
2. Add type-specific extraction logic
3. Update prompt templates

### Adding New Evaluation Metrics

1. Extend `Scorecard` model
2. Update judge logic
3. Add to report generator

## Security Considerations

### Tool Execution

- CSV lookup validates file paths
- Calculator sanitizes expressions
- HTTP API restricts to whitelisted endpoints
- No code execution or file system access

### LLM Prompts

- No sensitive data in prompts
- System prompts include safety instructions
- Output contracts constrain responses

### Document Handling

- File path validation
- Size limits (could be added)
- Type checking

## Future Enhancements

### Stretch Goals

1. **Prompt Tournament** - Generate multiple prompts, eval picks winner
2. **Budget Enforcement** - Token/latency budgets with early stopping
3. **Human Checkpoint** - Requester approval before generation
4. **Factory vs Human** - Compare with hand-written agent
5. **Regression Mode** - Re-run old evals on regenerated agent
6. **UI and Hosting** - Streamlit/Gradio web interface

### Potential Improvements

1. Parallel test execution
2. Embedding caching
3. More sophisticated retrieval (BM25, hybrid)
4. Tool composition (chains of tools)
5. Multi-agent architecture
6. Distributed evaluation
