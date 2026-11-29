# 🤖 ForgeAI - The Agent That Builds Agents

[![Python](https://img.shields.io/badge/Python-3.8+-blue.svg)](https://www.python.org/)
[![React](https://img.shields.io/badge/React-18-61DAFB.svg)](https://reactjs.org/)
[![TypeScript](https://img.shields.io/badge/TypeScript-5.0-3178C6.svg)](https://www.typescriptlang.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.104-009688.svg)](https://fastapi.tiangolo.com/)
[![License](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

## 🎥 Demo Video

- **Watch the Walkthrough:** [ForgeAI Demo Video (Google Drive)](https://drive.google.com/file/d/1bpO41q7c0NwPKa8pB8Z4mqg_Ndsw5jjQ/view?usp=sharing)

## 📋 Overview

ForgeAI is an autonomous system that takes a one-paragraph brief plus a folder of documents and produces a working, tested AI agent. It generates the system prompt, retrieval configuration, tool selection, output contract, and an auto-generated evaluation set - then improves its own output until the evals pass or a budget runs out.

**This is not a chatbot.** It is the machine that builds the chatbot, tests it like a QA engineer, and ships it with evidence.

## 🎯 Core Innovation

ForgeAI demonstrates sophisticated orchestration under uncertainty. Every stage runs on small, imperfect open models, and the system as a whole must still be trustworthy. The system distrusts its own pipeline and builds checks to catch it lying to you.

## ✨ Key Features

### Core Pipeline
- ✅ **Intake Interviewer** - Interactive requirements gathering (max 5 questions)
- ✅ **Groundability Guard** - Prevents hallucination by checking document coverage
- ✅ **Agent Generator** - Creates complete agent definitions with all components
- ✅ **Eval Generator** - Generates 20+ document-grounded cases (12 answerable, 4 refusal, 4 edge minimum)
- ✅ **Judge** - Evaluates live agent responses with multi-judge scoring and deterministic refusal/source checks
- ✅ **Critic-Optimizer Loop** - Targeted fixes, max 3 iterations, detailed logging
- ✅ **Honest Reporting** - Scorecards, iteration logs, failure analysis
- ✅ **Runnable Product** - Generic chat runner for any generated agent
- ✅ **Two Demonstrations** - HR Policy + Ship-Spares procurement demos and saved run artifacts

The web UI defaults to Fast Mode for demos: it runs one evaluation pass over 20
representative source-grounded cases, uses deterministic fact/citation checks, and
skips optimization reruns. The result is preliminary. Full QA runs the complete
20+ case evaluation set with LLM judging and up to three targeted optimization rounds.

### Unique Enhancements
- 🎨 **Modern Web UI** - React + TypeScript + Tailwind CSS frontend
- 🚀 **FastAPI Backend** - RESTful API with async processing
- 🧠 **Adaptive Retrieval** - Dynamic retrieval based on query type
- 📊 **Real-time Progress** - Live build tracking in web interface
- 🔧 **Tool Registry** - 4 functional tools (CSV, Calculator, HTTP API, Date)
- 📈 **Performance Dashboard** - Metrics and analytics
- 🔄 **Agent Versioning** - Track and compare agent versions
- 🤝 **Collaborative Building** - Multi-user support (WebSocket)
- 🎯 **Confidence Visualization** - Color-coded confidence levels
- 📦 **Portable Agents** - Export/import agent definitions

## 🏗️ Architecture

```
┌─────────────────────────────────────────────────────────┐
│                   React Frontend (3000)                  │
│  Build Agent | Chat | Artifacts | Analytics            │
└────────────────────┬────────────────────────────────────┘
                     │ HTTP/REST API
┌────────────────────┼────────────────────────────────────┐
│              FastAPI Backend (8000)                    │
│  Async Processing | CORS | Background Tasks           │
└────────────────────┼────────────────────────────────────┘
                     │
┌────────────────────┼────────────────────────────────────┐
│              ForgeAI Orchestrator (Core)                │
│  Interviewer → Guard → Generator → Eval → Optimizer    │
└────────────────────┼────────────────────────────────────┘
                     │
┌────────────────────┼────────────────────────────────────┐
│            External Services                            │
│  Ollama/OpenAI | Documents | Tools | Embeddings        │
└─────────────────────────────────────────────────────────┘
```

## 🚀 Quick Start

### Prerequisites
- Python 3.8+
- Node.js 18+
- Ollama (free) or OpenAI API key

### Installation

```bash
# Clone repository
git clone https://github.com/yourusername/forgeai.git
cd forgeai

# Install Python dependencies
pip install -r requirements.txt

# Install frontend dependencies
cd frontend
npm install
cd ..
```

### Configuration

Copy `.env.example` to `.env`, then edit `.env` with your provider settings:

```bash
cp .env.example .env
```

**Option A: Ollama (Free, Local)**
```bash
OLLAMA_BASE_URL=http://localhost:11434
PRIMARY_MODEL=llama3.2:3b
JUDGE_MODEL=llama3.2:3b
```

**Option B: OpenAI (Paid, Cloud)**
```bash
OPENAI_API_KEY=your-api-key-here
PRIMARY_MODEL=gpt-4o-mini
JUDGE_MODEL=gpt-4o-mini
```

### Running the Application

**Terminal 1 - Backend:**
```bash
python -m uvicorn backend.main:app --reload --host 0.0.0.0 --port 8000
```

**Terminal 2 - Frontend:**
```bash
cd frontend
npm run dev
```

**Access:** http://localhost:3000

### CLI Alternative

```bash
python main.py --brief-file data/demo1/brief.txt --documents data/demo1/docs --interactive
```

Full QA is the default in the CLI and API. The web UI defaults to Fast Mode for
demos; the API can also request it with `fast_mode: true`. Fast Mode is a
preliminary report and should not be used as the final release decision.

## 📖 Usage Examples

### Example 1: HR Policy Assistant

**Brief:**
```
I need an assistant that answers HR policy questions for shore staff.
The assistant should help employees understand their leave entitlements,
benefits, work hours, and general HR policies.
```

**Documents:**
- `leave_policy.txt` - Annual leave, sick leave, parental leave
- `benefits_policy.txt` - Health insurance, retirement, EAP
- `work_hours_policy.txt` - Standard hours, overtime, flexible work

**Result:** A generated agent definition, document-grounded evaluation cases,
per-iteration scorecards, optimization logs, and a final quality report are saved
under `demo_runs/hr_policy/`.

### Example 2: Ship-Spares Procurement

**Brief:**
```
I need an assistant that helps with ship spare parts procurement.
The assistant should help procurement officers find parts in the catalog,
check availability, compare prices from different suppliers, and calculate
total costs including shipping.
```

**Documents:**
- `parts_catalog.csv` - 20 parts with pricing
- `suppliers.txt` - 5 suppliers with terms
- `pricing_policy.txt` - Bulk discounts, shipping rules

**Result:** A generated procurement agent definition with CSV lookup and calculator
tools, document-grounded evaluation cases, per-iteration scorecards, optimization
logs, and a final quality report are saved under `demo_runs/ship_spares/`.

## 🎥 Demo Video

Watch the [demo video](https://your-demo-link.com) (3-8 minutes) showing:
1. Building an HR policy agent from scratch
2. Real-time progress tracking
3. Chat interaction with generated agent
4. Viewing artifacts and reports
5. Building a second agent (ship-spares)
6. Comparing agent versions

## 🌐 Live Demo

Try the live application: [https://your-hosted-app.com](https://your-hosted-app.com)

**Note:** The live demo uses OpenAI gpt-4o-mini for responses. For local usage, configure Ollama.

## 📁 Project Structure

```
forgeai/
├── backend/              # FastAPI backend
│   └── main.py          # API server
├── frontend/            # React frontend
│   ├── src/
│   │   ├── components/  # UI components
│   │   ├── pages/       # Page components
│   │   └── App.tsx      # Main app
│   └── package.json
├── src/                 # Core ForgeAI system
│   ├── core/           # Models, config, clients
│   ├── components/     # Pipeline components
│   ├── tools/          # Tool registry
│   ├── eval/           # Evaluation
│   └── chat/           # Chat runner
├── prompts/            # Prompt templates
├── data/               # Demo data
│   ├── demo1/         # HR policy
│   └── demo2/         # Ship-spares
├── docs/               # Documentation
├── artifacts/          # Generated agents
├── main.py            # CLI entry point
└── requirements.txt   # Python dependencies
```

## 🔧 Configuration

### Environment Variables

```bash
# LLM Configuration
OLLAMA_BASE_URL=http://localhost:11434
PRIMARY_MODEL=llama3.2:3b
JUDGE_MODEL=llama3.2:3b
OPENAI_API_KEY=sk-...

# Evaluation Settings
MAX_ITERATIONS=3
JUDGE_COUNT=3
MIN_TEST_CASES=20
CONFIDENCE_THRESHOLD=0.7

# Retrieval Defaults
DEFAULT_CHUNK_SIZE=512
DEFAULT_CHUNK_OVERLAP=50
DEFAULT_TOP_K=5

# File Paths
DATA_DIR=data
ARTIFACTS_DIR=artifacts
PROMPTS_DIR=prompts
```

## 🧪 Testing

```bash
# Run validation
python validate.py

# Run specific component tests
python -m pytest tests/test_interviewer.py
python -m pytest tests/test_orchestrator.py

# Run API tests
pytest tests/api/
```

## 📊 API Documentation

Interactive API docs available at http://localhost:8000/docs

### Key Endpoints

- `POST /api/build` - Start agent build
- `GET /api/build/{id}` - Check build status
- `POST /api/chat` - Chat with agent
- `GET /api/artifacts` - List all artifacts
- `GET /api/artifacts/{run}/{file}` - Get file content

## 🎓 Learning Resources

- [Architecture Documentation](docs/ARCHITECTURE.md) - Detailed system architecture
- [Integration Guide](docs/INTEGRATION_ARCHITECTURE.md) - How components integrate
- [Web Setup Guide](docs/WEB_SETUP.md) - Web UI setup instructions
- [Quick Start Guide](docs/QUICKSTART.md) - Quick start with examples

## 🔬 Technical Details

### Bias Mitigation Strategies
- Multiple independent judges (3 by default)
- Reference-based evaluation
- Conservative groundability checking
- Rule-based validation
- Transparency in all decisions

### Performance Optimizations
- Lazy component loading
- Query caching
- Parallel document processing
- Batch evaluation
- Efficient retrieval with embeddings

### Security Features
- Input sanitization
- Output filtering
- Path validation
- CORS configuration
- Role-based access control

## 🚢 Deployment

### Backend
```bash
python -m uvicorn backend.main:app --host 0.0.0.0 --port 8000 --workers 4
```

### Frontend
```bash
cd frontend
npm run build
# Serve dist/ with nginx or any static file server
```

### Docker (Optional)
```bash
docker-compose up
```

## 🤝 Contributing

This is an academic project. Contributions are welcome through pull requests.

## 📄 License

MIT License - see LICENSE file for details

## 🎓 Assignment Context

This project was developed for the OceanAI Jr. GenAI Engineer Campus Recruitment assignment. It demonstrates:

- Advanced orchestration under uncertainty
- Sophisticated bias mitigation
- Honest quality reporting
- Production-ready code quality
- Comprehensive documentation
- Innovative features beyond requirements

## 👨‍💻 Author

**Your Name** - Junior GenAI Engineer Candidate

## 🙏 Acknowledgments

- OceanAI for the challenging assignment
- The open-source community for excellent tools (FastAPI, React, Ollama)
- Research papers on RAG, bias mitigation, and agent systems

## 📞 Support

For questions or issues:
- Open an issue on GitHub
- Check documentation in `/docs`
- Review QUICK_REFERENCE.md for quick help

---

**Built with ❤️ for the OceanAI Campus Recruitment**
