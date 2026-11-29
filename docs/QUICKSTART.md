# ForgeAI Quick Start Guide

## Prerequisites

- Python 3.8 or higher
- Ollama (recommended) OR OpenAI API key

## Installation

1. **Clone or navigate to the forgeai directory:**
```bash
cd D:\OceanAI\forgeai
```

2. **Run setup:**
```bash
python setup.py
```

This will:
- Check Python version
- Create necessary directories
- Install dependencies
- Check for Ollama
- Create .env file

3. **Configure LLM Backend:**

**Option A: Ollama (Free, Local)**
```bash
# Install Ollama from https://ollama.ai
# Pull a model
ollama pull llama3.2:3b
```

**Option B: OpenAI (Paid, Cloud)**
```bash
# Edit .env file
OPENAI_API_KEY=your-api-key-here
PRIMARY_MODEL=gpt-4o-mini
JUDGE_MODEL=gpt-4o-mini
```

## Running Demo 1: HR Policy Assistant

```bash
python main.py --brief-file data/demo1/brief.txt --documents data/demo1/docs --interactive
```

This will:
1. Ask clarifying questions (up to 5)
2. Generate requirements
3. Check groundability
4. Generate agent definition
5. Create test set
6. Run evaluation loop
7. Generate quality report

Artifacts will be saved to `artifacts/run_TIMESTAMP/`

## Running Demo 2: Ship-Spares Procurement

```bash
python main.py --brief-file data/demo2/brief.txt --documents data/demo2/docs --interactive
```

## Non-Interactive Mode

Skip the interview questions:

```bash
python main.py --brief-file data/demo1/brief.txt --documents data/demo1/docs
```

## Running a Generated Agent

After running ForgeAI, you can chat with the generated agent:

```bash
python -m src.chat.chat_runner artifacts/run_20231126_120000/agent_definition.json data/demo1/docs
```

Replace the path with your actual artifact directory.

## Using Your Own Brief

Create a brief file:

```bash
echo "I need an assistant that..." > my_brief.txt
```

Put your documents in a folder:

```bash
mkdir my_docs
# Copy your PDF/CSV/TXT files to my_docs/
```

Run ForgeAI:

```bash
python main.py --brief-file my_brief.txt --documents my_docs --interactive
```

## Troubleshooting

### Ollama Connection Error

```
Error: Ollama request failed
```

**Solution:**
- Ensure Ollama is running: `ollama serve`
- Check Ollama is accessible: `curl http://localhost:11434/api/tags`
- Install a model: `ollama pull llama3.2:3b`

### Import Errors

```
ModuleNotFoundError: No module named 'pydantic'
```

**Solution:**
```bash
pip install -r requirements.txt
```

### Document Parsing Errors

```
Warning: Failed to parse file.pdf
```

**Solution:**
- Ensure pypdf is installed: `pip install pypdf`
- Check file is not corrupted
- Supported formats: PDF, CSV, TXT

### Low Evaluation Scores

If the final score is low (< 70%):
- Check that documents actually cover the brief requirements
- Review the quality report for specific failure types
- Consider adjusting the brief to match available documents
- Run additional iterations (edit config.py)

### Out of Memory

```
CUDA out of memory
```

**Solution:**
- Use a smaller model in .env: `PRIMARY_MODEL=llama3.2:1b`
- Reduce chunk size in config.py
- Use CPU instead of GPU (if applicable)

## Configuration

Edit `.env` to customize:

```bash
# Model settings
PRIMARY_MODEL=llama3.2:3b
JUDGE_MODEL=llama3.2:3b

# Evaluation settings
MAX_ITERATIONS=3
JUDGE_COUNT=3

# Retrieval defaults
DEFAULT_CHUNK_SIZE=512
DEFAULT_TOP_K=5
```

## Understanding the Output

### Console Output

```
[1/7] Intake Interviewer - Gathering requirements...
Question 1/5: What specific HR topics should the assistant cover?
Your answer: Leave policies, benefits, work hours

[2/7] Parsing documents...
Parsed 3 documents

[3/7] Groundability Guard - Checking document coverage...
✓ Groundable (coverage: 0.85)

[4/7] Agent Generator - Creating agent definition...
Agent generated: hr_policy_assistant

[5/7] Eval Generator - Creating test set...
Generated 20 test cases

[6/7] Evaluation & Optimization Loop...
  Iteration 1/4
  Score: 0.75 (15/20 passed)
  Optimizing...

  Iteration 2/4
  Score: 0.85 (17/20 passed)

[7/7] Report Generator - Creating quality report...
```

### Artifacts

Each run creates a directory with:

- `requirements.json` - Parsed requirements
- `groundability.json` - Coverage analysis
- `agent_definition.json` - Final agent
- `evaluation_set.json` - Test cases
- `scorecard_iter*.json` - Scores per iteration
- `quality_report.txt` - Human-readable report

### Quality Report

```
FORGEAI QUALITY REPORT
================================================================================
Generated: 2026-11-26 12:00:00 UTC

AGENT DEFINITION
--------------------------------------------------------------------------------
Name: hr_policy_assistant
Description: Answers HR policy questions for shore staff

FINAL SCORECARD
--------------------------------------------------------------------------------
Overall Score: 85%
Passed: 17/20
Failed: 3/20
Grounding Rate: 90%
Refusal Accuracy: 100%

OPTIMIZATION ITERATIONS
--------------------------------------------------------------------------------
Iteration 1:
  Score: 75% -> 85%
  Failures: 5 -> 3

REMAINING FAILURES
--------------------------------------------------------------------------------
Failed test cases: test_008, test_012, test_017

CONFIDENCE LEVEL
--------------------------------------------------------------------------------
Overall confidence: MEDIUM

RECOMMENDATIONS
--------------------------------------------------------------------------------
1. Overall score is good but could be improved with additional iterations
2. Consider strengthening grounding instructions for edge cases
```

## Next Steps

1. **Review the quality report** - Check remaining failures and recommendations
2. **Test the agent manually** - Use the chat runner to interact
3. **Run on your own data** - Try with your own brief and documents
4. **Experiment with settings** - Adjust model, iterations, retrieval params
5. **Read the architecture docs** - Understand how the system works

## Getting Help

- Check `docs/ARCHITECTURE.md` for detailed architecture
- Review `README.md` for overview
- Check prompt templates in `prompts/` directory
- Examine example runs in `artifacts/` (after running demos)

## Tips for Good Results

1. **Clear briefs** - Be specific about what the agent should do
2. **Good documents** - Ensure documents actually cover the requirements
3. **Answer interview questions** - Provide helpful answers to clarifying questions
4. **Review groundability** - If not groundable, modify brief or add documents
5. **Check the report** - Understand why failures occur
6. **Iterate manually** - If auto-optimization stalls, try manual adjustments
