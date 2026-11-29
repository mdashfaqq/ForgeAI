# ForgeAI Integration Architecture

## System Overview

ForgeAI consists of three main layers that integrate seamlessly:

```
┌─────────────────────────────────────────────────────────────┐
│                    React Frontend (Port 3000)               │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐     │
│  │ Build Agent  │  │    Chat      │  │  Artifacts   │     │
│  │   Page       │  │    Page      │  │   Browser    │     │
│  └──────┬───────┘  └──────┬───────┘  └──────┬───────┘     │
│         │                  │                  │             │
│         └──────────────────┴──────────────────┘             │
│                            │                                │
│                            ▼                                │
│                    Axios HTTP Client                         │
└────────────────────────────┼────────────────────────────────┘
                             │
                             │ HTTP/REST API
                             │
┌────────────────────────────┼────────────────────────────────┐
│                  FastAPI Backend (Port 8000)                │
│                            │                                │
│  ┌─────────────────────────┴──────────────────────────┐   │
│  │              API Endpoints                          │   │
│  │  POST /api/build → Start agent build               │   │
│  │  GET  /api/build/{id} → Check status              │   │
│  │  POST /api/chat → Chat with agent                 │   │
│  │  GET  /api/artifacts → List runs                  │   │
│  └─────────────────────────┬──────────────────────────┘   │
│                            │                                │
│                            ▼                                │
│  ┌───────────────────────────────────────────────────┐   │
│  │           ForgeAI Orchestrator (Core)             │   │
│  │                                                   │   │
│  │  ┌─────────────┐  ┌─────────────┐              │   │
│  │  │ Interviewer │→ │ Groundability│              │   │
│  │  └──────┬──────┘  └──────┬──────┘              │   │
│  │         │                 │                       │   │
│  │         ▼                 ▼                       │   │
│  │  ┌─────────────┐  ┌─────────────┐              │   │
│  │  │   Agent     │→ │    Eval     │              │   │
│  │  │  Generator  │  │  Generator  │              │   │
│  │  └──────┬──────┘  └──────┬──────┘              │   │
│  │         │                 │                       │   │
│  │         └────────┬────────┘                       │   │
│  │                  ▼                                │   │
│  │         ┌─────────────┐                          │   │
│  │         │    Judge    │                          │   │
│  │         └──────┬──────┘                          │   │
│  │                │                                 │   │
│  │                ▼                                 │   │
│  │         ┌─────────────┐                          │   │
│  │         │  Optimizer  │                          │   │
│  │         └──────┬──────┘                          │   │
│  │                │                                 │   │
│  │                ▼                                 │   │
│  │         ┌─────────────┐                          │   │
│  │         │   Report    │                          │   │
│  │         │  Generator  │                          │   │
│  │         └─────────────┘                          │   │
│  └───────────────────────────────────────────────────┘   │
└────────────────────────────┬────────────────────────────────┘
                             │
                             │
┌────────────────────────────┼────────────────────────────────┐
│                  External Services                        │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐     │
│  │   Ollama     │  │   OpenAI     │  │  Documents   │     │
│  │  (Local LLM) │  │  (Cloud LLM) │  │  (PDF/CSV)   │     │
│  └──────────────┘  └──────────────┘  └──────────────┘     │
└─────────────────────────────────────────────────────────────┘
```

## Data Flow

### 1. Building an Agent

```
User (Frontend)                    Backend (FastAPI)                   Core (ForgeAI)
     │                                  │                                  │
     │ POST /api/build                  │                                  │
     │ {brief, docs} ──────────────────→│                                  │
     │                                  │                                  │
     │←────────────────────────────────│ Build ID                         │
     │                                  │                                  │
     │ Poll /api/build/{id}            │                                  │
     │────────────────────────────────→│                                  │
     │                                  │ orchestrator.run()              │
     │                                  │────────────────────────────────→│
     │                                  │                                  │
     │←────────────────────────────────│ Progress updates                 │
     │                                  │←────────────────────────────────│
     │                                  │                                  │
     │←────────────────────────────────│ Final report                     │
     │                                  │←────────────────────────────────│
```

### 2. Chatting with Agent

```
User (Frontend)                    Backend (FastAPI)                   Core (ForgeAI)
     │                                  │                                  │
     │ POST /api/chat                   │                                  │
     │ {agent_path, message} ──────────→│                                  │
     │                                  │                                  │
     │                                  │ ChatRunner.load()               │
     │                                  │────────────────────────────────→│
     │                                  │                                  │
     │                                  │ ChatRunner.chat()               │
     │                                  │────────────────────────────────→│
     │                                  │                                  │
     │←────────────────────────────────│ Response                         │
     │                                  │←────────────────────────────────│
```

## API Integration Points

### Frontend → Backend

**BuildAgent.tsx:**
```typescript
// Start build
const response = await axios.post('http://localhost:8000/api/build', {
  brief,
  document_folder: documentFolder,
  interactive: false,
})

// Poll status
const response = await axios.get(`http://localhost:8000/api/build/${buildId}`)
```

**ChatAgent.tsx:**
```typescript
// Send message
const response = await axios.post('http://localhost:8000/api/chat', {
  agent_path: agentPath,
  document_folder: documentFolder,
  message: message,
})
```

**ViewArtifacts.tsx:**
```typescript
// List artifacts
const response = await axios.get('http://localhost:8000/api/artifacts')

// Get files
const response = await axios.get(`http://localhost:8000/api/artifacts/${runName}/files`)

// Get file content
const response = await axios.get(`http://localhost:8000/api/artifacts/${runName}/${fileName}`)
```

### Backend → Core

**backend/main.py:**
```python
# Build agent
orchestrator = ForgeAIOrchestrator()
report = orchestrator.run(
    brief_text=brief,
    document_folder=document_folder,
    interactive=interactive
)

# Chat with agent
agent = AgentDefinition(**agent_data)
runner = ChatRunner(agent, document_folder)
response = runner.chat(message)
```

## Component Integration

### 1. Orchestrator Integration

The orchestrator is the central integration point that coordinates all components:

```python
class ForgeAIOrchestrator:
    def __init__(self):
        self.interviewer = IntakeInterviewer()      # Requirements
        self.groundability_guard = GroundabilityGuard()  # Validation
        self.agent_generator = AgentGenerator()      # Agent creation
        self.eval_generator = EvalGenerator()        # Test generation
        self.optimizer = CriticOptimizer()           # Improvement
        self.report_generator = ReportGenerator()    # Reporting
        self.judge = Judge()                         # Evaluation
        self.parser = DocumentParserImpl()           # Document parsing
```

### 2. Tool Registry Integration

Tools are dynamically loaded and selected based on requirements:

```python
# Tool selection in AgentGenerator
applicable_tools = registry.get_applicable_tools(requirements)
agent_def.tools = [t for t in agent_def.tools if t in applicable_tools]

# Tool execution in ChatRunner
tool = registry.get(tool_type)
result = tool.execute(**kwargs)
```

### 3. LLM Client Integration

LLM clients are abstracted and can be swapped:

```python
# Auto-selection
def get_llm_client() -> LLMClient:
    # Try Ollama first (local, free)
    try:
        return OllamaClient()
    except:
        pass

    # Fallback to OpenAI
    if settings.openai_api_key:
        return OpenAIClient()

    raise Exception("No LLM client available")
```

### 4. Document Parser Integration

Multiple document types are supported through a unified interface:

```python
class DocumentParserImpl(DocumentParser):
    def parse(self, file_path: str) -> DocumentInfo:
        file_type = Path(file_path).suffix.lower()

        if file_type == 'pdf':
            return self._parse_pdf(file_path)
        elif file_type == 'csv':
            return self._parse_csv(file_path)
        elif file_type in ['txt', 'md']:
            return self._parse_txt(file_path)
```

## State Management

### Backend State (Python)

```python
# Active builds stored in memory
active_builds = {
    build_id: {
        "status": "running",
        "progress": 50,
        "result": {...},
        "error": None
    }
}

# Orchestrator initialized lazily
orchestrator = None  # Created on first request
```

### Frontend State (React)

```typescript
// Build page state
const [buildId, setBuildId] = useState<string | null>(null)
const [buildStatus, setBuildStatus] = useState<BuildStatus | null>(null)
const [isBuilding, setIsBuilding] = useState(false)

// Chat page state
const [messages, setMessages] = useState<Message[]>([])
const [isLoading, setIsLoading] = useState(false)

// Artifacts page state
const [artifacts, setArtifacts] = useState<Artifact[]>([])
const [selectedArtifact, setSelectedArtifact] = useState<Artifact | null>(null)
```

## Error Handling Integration

### Frontend Error Handling

```typescript
try {
  const response = await axios.post('/api/build', {...})
  setBuildId(response.data.build_id)
} catch (error) {
  console.error('Build failed:', error)
  setIsBuilding(false)
}
```

### Backend Error Handling

```python
try:
    report = orchestrator.run(...)
    active_builds[build_id]["result"] = {...}
except Exception as e:
    active_builds[build_id]["status"] = "failed"
    active_builds[build_id]["error"] = str(e)
```

### Core Error Handling

```python
try:
    requirements = self.interviewer.execute(brief, interactive)
except Exception as e:
    raise Exception(f"Interview failed: {e}")

try:
    report = self.groundability_guard.execute(requirements, documents)
    if not report.is_groundable:
        raise Exception("Requirements not groundable")
except Exception as e:
    raise Exception(f"Groundability check failed: {e}")
```

## Configuration Integration

### Environment Configuration (.env)

```bash
# LLM Configuration
OLLAMA_BASE_URL=http://localhost:11434
PRIMARY_MODEL=llama3.2:3b
OPENAI_API_KEY=sk-...

# Evaluation Settings
MAX_ITERATIONS=3
JUDGE_COUNT=3

# File Paths
DATA_DIR=data
ARTIFACTS_DIR=artifacts
```

### Frontend Configuration (vite.config.ts)

```typescript
export default defineConfig({
  server: {
    port: 3000,
    proxy: {
      '/api': {
        target: 'http://localhost:8000',
        changeOrigin: true,
      }
    }
  }
})
```

### Backend Configuration (FastAPI)

```python
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
```

## Async Processing Integration

### Background Task Processing

```python
# FastAPI BackgroundTasks
@app.post("/api/build")
async def build_agent(request: BuildRequest, background_tasks: BackgroundTasks):
    build_id = str(uuid.uuid4())
    active_builds[build_id] = {...}

    # Start background build
    background_tasks.add_task(run_build, build_id, brief, docs, interactive)

    return {"build_id": build_id, "status": "pending"}
```

### Frontend Polling

```typescript
const pollBuildStatus = async (id: string) => {
  const interval = setInterval(async () => {
    const response = await axios.get(`/api/build/${id}`)
    setBuildStatus(response.data)

    if (response.data.status === 'completed' || response.data.status === 'failed') {
      clearInterval(interval)
      setIsBuilding(false)
    }
  }, 2000)
}
```

## File System Integration

### Document Loading

```python
# Core orchestrator
documents = []
for file_path in folder.iterdir():
    if file_path.is_file():
        doc = self.parser.parse(str(file_path))
        documents.append(doc)
```

### Artifact Storage

```python
# Orchestrator saves artifacts
output_dir = Path("artifacts") / f"run_{timestamp}"
output_dir.mkdir(parents=True, exist_ok=True)

self._save_artifact(output_dir / "requirements.json", requirements)
self._save_artifact(output_dir / "agent_definition.json", agent)
self._save_artifact(output_dir / "evaluation_set.json", eval_set)
```

### Artifact Retrieval

```python
# Backend API serves artifacts
@app.get("/api/artifacts/{run_name}/{file_name}")
async def get_artifact_content(run_name: str, file_name: str):
    file_path = Path("artifacts") / run_name / file_name
    with open(file_path, 'r') as f:
        content = json.load(f)
    return {"type": "json", "content": content}
```

## Security Integration

### Input Validation

```python
# Pydantic models validate all inputs
class BuildRequest(BaseModel):
    brief: str
    document_folder: str
    interactive: bool = False
```

### Path Validation

```python
# Validate document folder exists
doc_folder = Path(request.document_folder)
if not doc_folder.exists():
    raise HTTPException(status_code=400, detail="Folder not found")
```

### CORS Configuration

```python
# Only allow frontend origin
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000"],
    ...
)
```

## Testing Integration

### Unit Tests (Components)

```python
def test_interviewer():
    interviewer = IntakeInterviewer()
    brief = Brief(text="I need an HR assistant", document_folder="data/demo1/docs")
    requirements = interviewer.execute(brief, interactive=False)
    assert requirements.scope is not None
```

### Integration Tests (API)

```python
def test_build_endpoint():
    response = client.post("/api/build", json={
        "brief": "Test brief",
        "document_folder": "data/demo1/docs"
    })
    assert response.status_code == 200
    assert "build_id" in response.json()
```

### E2E Tests (Full Flow)

```python
def test_full_pipeline():
    # Build agent
    report = orchestrator.run(brief, docs)
    assert report.scorecard.overall_score > 0.7

    # Chat with agent
    runner = ChatRunner(report.agent_definition, docs)
    response = runner.chat("What is the leave policy?")
    assert response is not None
```

## Deployment Integration

### Backend Deployment

```bash
# Production with multiple workers
uvicorn backend.main:app --host 0.0.0.0 --port 8000 --workers 4
```

### Frontend Deployment

```bash
# Build for production
cd frontend
npm run build

# Serve with nginx
# Point nginx to serve the dist/ folder
```

### Docker Integration (Future)

```dockerfile
# Backend
FROM python:3.11
COPY requirements.txt .
RUN pip install -r requirements.txt
COPY . .
CMD ["uvicorn", "backend.main:app", "--host", "0.0.0.0", "--port", "8000"]

# Frontend
FROM node:18
WORKDIR /app
COPY frontend/package*.json ./
RUN npm install
COPY frontend/ .
RUN npm run build
CMD ["nginx", "-g", "daemon off;"]
```

## Monitoring Integration

### Backend Logging

```python
import logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

logger.info(f"Build started: {build_id}")
logger.info(f"Build completed: {build_id}, score: {score}")
```

### Frontend Error Tracking

```typescript
try {
  await axios.post('/api/build', {...})
} catch (error) {
  console.error('Build failed:', error)
  // Could send to error tracking service (Sentry, etc.)
}
```

## Summary

The ForgeAI system integrates through:

1. **RESTful API** - Clean separation between frontend and backend
2. **Component Composition** - Modular components orchestrated by the main orchestrator
3. **Abstract Interfaces** - Swappable implementations (LLM clients, document parsers)
4. **Async Processing** - Background tasks for long-running operations
5. **State Management** - In-memory state for backend, React state for frontend
6. **File System** - Shared artifact storage
7. **Configuration** - Environment-based configuration
8. **Error Handling** - Layered error handling throughout the stack

This architecture allows for:
- Easy testing of individual components
- Independent scaling of frontend and backend
- Swappable implementations (different LLMs, document types)
- Clear separation of concerns
- Future extensibility (add new tools, components, etc.)
