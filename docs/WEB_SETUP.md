# ForgeAI Web Application Setup

ForgeAI now has a modern React frontend with a FastAPI backend!

## Architecture

- **Frontend**: React + TypeScript + Vite + Tailwind CSS
- **Backend**: FastAPI (Python)
- **API**: RESTful API for building agents and chatting

## Prerequisites

- Python 3.8+
- Node.js 18+
- Ollama or OpenAI API key

## Setup

### 1. Install Python Dependencies

```bash
cd D:\OceanAI\forgeai
pip install -r requirements.txt
```

This includes FastAPI and Uvicorn for the backend.

### 2. Install Frontend Dependencies

```bash
cd frontend
npm install
```

### 3. Configure LLM Backend

Edit `.env` file in the root directory:

**Option A: Ollama (Free, Local)**
```bash
LLM_PROVIDER=ollama
OLLAMA_BASE_URL=http://localhost:11434
PRIMARY_MODEL=llama3.2:3b
JUDGE_MODEL=llama3.2:3b
```

**Option B: OpenAI (Paid, Cloud)**
```bash
LLM_PROVIDER=openai
OPENAI_API_KEY=your-api-key-here
PRIMARY_MODEL=gpt-4o-mini
JUDGE_MODEL=gpt-4o-mini
```

**Option C: Hugging Face Inference Providers**
```bash
LLM_PROVIDER=huggingface
HUGGINGFACE_API_TOKEN=your-token-with-inference-providers-permission
PRIMARY_MODEL=google/gemma-2-2b-it
```

Choose a model currently available through Hugging Face's Inference Providers. The token must have Inference Providers permission.

## Running the Application

### Option 1: Run Both Services (Recommended)

Open two terminals:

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

### Option 2: Using Helper Script

```bash
# Terminal 1
python run_all.py --backend

# Terminal 2
python run_all.py --frontend
```

## Accessing the Application

- **Frontend**: http://localhost:3000
- **Backend API**: http://localhost:8000
- **API Docs**: http://localhost:8000/docs

## Features

### Build Agent Page
- Enter your brief (one paragraph description)
- Choose a knowledge source: existing folder, file upload, or public website URL
- Upload PDF, CSV, TXT, or Markdown documents (20 MB combined maximum); uploaded files are stored with their build
- Use a public HTML or plain-text website URL; ForgeAI extracts readable text and saves it with the build
- If a site denies automated access, paste text you can access from the page; the optional URL is retained as source context
- Enable Fast Mode for a small, deterministic, source-grounded preliminary evaluation without optimization iterations
- Click "Build Agent" to start the process
- Watch live pipeline stage and evaluation progress
- View score, confidence, and recommendations

### Chat Page
- Load a generated agent definition
- Specify document folder
- Chat with your agent in real-time
- View conversation history
- Clear chat to start fresh

### Artifacts Page
- Browse all build runs
- Expand to see files in each run
- View JSON and text file contents
- See file sizes and modification times

## API Endpoints

### Build Agent
```http
POST /api/build
Content-Type: application/json

{
  "brief": "I need an assistant that...",
  "document_folder": "data/demo1/docs",
  "interactive": false
}
```

Website sources can also be submitted as JSON:

```json
{
  "brief": "Answer questions using this policy page",
  "source_type": "website",
  "website_url": "https://example.com/policies",
  "interactive": false,
  "fast_mode": true
}
```

If a public website returns HTTP 403, ForgeAI does not bypass its access controls.
Use **Paste text** to provide page content you are authorized to use, or upload an
authorized PDF/TXT copy instead.

For uploads, send `multipart/form-data` to `POST /api/build/upload` with `brief`,
`fast_mode`, `interactive`, and one or more `files` fields. The backend stores
uploaded files under `artifacts/source_documents/{build_id}` and fetches website
text into the same source archive location. Website ingestion only accepts public
HTTP/HTTPS hosts and HTML/plain-text pages; private network addresses are rejected.

Returns:
```json
{
  "build_id": "uuid",
  "status": "pending",
  "message": "Build started"
}
```

### Check Build Status
```http
GET /api/build/{build_id}
```

### Chat with Agent
```http
POST /api/chat
Content-Type: application/json

{
  "agent_path": "artifacts/run_20231126_120000/agent_definition.json",
  "document_folder": "data/demo1/docs",
  "message": "What is the leave policy?"
}
```

### List Artifacts
```http
GET /api/artifacts
```

### Get Artifact Files
```http
GET /api/artifacts/{run_name}/files
```

### Get File Content
```http
GET /api/artifacts/{run_name}/{file_name}
```

## Technology Stack

### Frontend
- **React 18** - UI library
- **TypeScript** - Type safety
- **Vite** - Build tool
- **Tailwind CSS** - Styling
- **React Router** - Navigation
- **Axios** - HTTP client
- **Lucide React** - Icons

### Backend
- **FastAPI** - Web framework
- **Uvicorn** - ASGI server
- **Pydantic** - Data validation
- **ForgeAI Core** - Agent building logic

## Development

### Frontend Development
```bash
cd frontend
npm run dev       # Start dev server
npm run build     # Build for production
npm run preview   # Preview production build
```

### Backend Development
```bash
# With auto-reload
python -m uvicorn backend.main:app --reload

# Without auto-reload
python -m uvicorn backend.main:app

# Different port
python -m uvicorn backend.main:app --port 8080
```

## Troubleshooting

### Frontend won't start
- Ensure Node.js is installed: `node --version`
- Delete `node_modules` and `package-lock.json`, then run `npm install` again

### Backend won't start
- Ensure Python dependencies are installed: `pip install -r requirements.txt`
- Check if port 8000 is already in use

### API calls failing
- Ensure backend is running on http://localhost:8000
- Check browser console for CORS errors
- Verify .env configuration

### Agent build fails
- Check document folder path is correct
- Ensure documents exist and are readable
- Verify LLM backend is configured (Ollama or OpenAI)

## Production Deployment

### Frontend
```bash
cd frontend
npm run build
```
Serve the `dist` folder with nginx or any static file server.

### Backend
```bash
python -m uvicorn backend.main:app --host 0.0.0.0 --port 8000 --workers 4
```

Use a process manager like systemd, supervisor, or gunicorn with uvicorn workers.

## Contributing

The web UI is one of the stretch goals from the assignment. Feel free to extend it with:
- User authentication
- Multiple user support
- Agent versioning
- More visualization options
- Real-time WebSocket updates
- File upload interface
- Agent comparison tools
