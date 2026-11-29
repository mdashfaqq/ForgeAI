# ForgeAI Quick Reference

## Running the System

### Option 1: Web UI (Recommended)

**Terminal 1 - Backend:**
```bash
cd D:\OceanAI\forgeai
python -m uvicorn backend.main:app --reload --host 0.0.0.0 --port 8000
```

**Terminal 2 - Frontend:**
```bash
cd D:\OceanAI\forgeai\frontend
npm run dev
```

**Access:** http://localhost:3000

### Option 2: CLI

```bash
cd D:\OceanAI\forgeai
python main.py --brief-file data/demo1/brief.txt --documents data/demo1/docs --interactive
```

## Key Files

### Backend
- `backend/main.py` - FastAPI server
- `src/forgeai_orchestrator.py` - Main orchestrator
- `src/components/` - Pipeline components
- `src/core/` - Core models and utilities

### Frontend
- `frontend/src/App.tsx` - Main React app
- `frontend/src/pages/` - Page components
- `frontend/src/components/` - UI components

### Data
- `data/demo1/` - HR policy demo
- `data/demo2/` - Ship-spares demo

### Artifacts
- `artifacts/run_TIMESTAMP/` - Generated agent files

## API Endpoints

- `POST /api/build` - Start agent build
- `GET /api/build/{id}` - Check build status
- `POST /api/chat` - Chat with agent
- `GET /api/artifacts` - List artifacts
- `GET /api/artifacts/{run}/{file}` - Get file content

## Configuration

Edit `.env`:
```bash
# LLM (choose one)
LLM_PROVIDER=ollama
OLLAMA_BASE_URL=http://localhost:11434
PRIMARY_MODEL=llama3.2:3b
JUDGE_MODEL=llama3.2:3b
# or
LLM_PROVIDER=openai
OPENAI_API_KEY=sk-...

# Evaluation
MAX_ITERATIONS=3
JUDGE_COUNT=3
```

## Troubleshooting

**Backend won't start:**
- Check port 8000 is free
- Verify Python dependencies: `pip install -r requirements.txt`
- Configure LLM in `.env`

**Frontend won't start:**
- Install dependencies: `cd frontend && npm install`
- Check port 3000 is free
- Verify Node.js version: `node --version`

**Build fails:**
- Check document folder path
- Verify documents exist
- Ensure LLM is configured

## Documentation

- `README.md` - Project overview
- `docs/ARCHITECTURE.md` - Detailed architecture
- `docs/INTEGRATION_ARCHITECTURE.md` - Integration details
- `docs/WEB_SETUP.md` - Web UI setup
- `docs/QUICKSTART.md` - Quick start guide
