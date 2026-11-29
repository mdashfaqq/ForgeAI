"""
FastAPI backend for ForgeAI web application.
"""

from fastapi import FastAPI, HTTPException, BackgroundTasks, File, Form, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field, field_validator
from typing import Dict, List, Literal, Optional
import asyncio
import ipaddress
import socket
import sys
import re
from pathlib import Path
import json
from html.parser import HTMLParser
import sqlite3
import threading
import uuid
from datetime import datetime, timezone
from urllib.parse import urljoin, urlsplit

import requests

# Project root — always resolved relative to this file so the backend works
# regardless of which directory uvicorn is launched from.
PROJECT_ROOT = Path(__file__).resolve().parent.parent

# Add src to path
sys.path.insert(0, str(PROJECT_ROOT))

from src.forgeai_orchestrator import ForgeAIOrchestrator
from src.chat.chat_runner import ChatRunner
from src.core.models import AgentDefinition

app = FastAPI(title="ForgeAI API", version="1.0.0")

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://localhost:3001", "http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Global orchestrator (initialized lazily)
orchestrator = None

# Store active builds
active_builds = {}
builds_lock = threading.RLock()
build_state_db = PROJECT_ROOT / "artifacts" / ".builds.sqlite3"


def _save_build(build_id: str, build: dict) -> None:
    """Persist a build record so status survives backend restarts."""
    with sqlite3.connect(build_state_db) as connection:
        connection.execute(
            """
            INSERT OR REPLACE INTO build_records (build_id, payload)
            VALUES (?, ?)
            """,
            (build_id, json.dumps(build)),
        )


def _update_build(build_id: str, **changes) -> None:
    """Update an in-memory build and persist the same state."""
    with builds_lock:
        build = active_builds.get(build_id)
        if build is None:
            return
        build.update(changes)
        _save_build(build_id, build)


def _load_builds() -> None:
    """Restore build records and mark work interrupted by a restart."""
    build_state_db.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(build_state_db) as connection:
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS build_records (
                build_id TEXT PRIMARY KEY,
                payload TEXT NOT NULL
            )
            """
        )
        rows = connection.execute(
            "SELECT build_id, payload FROM build_records"
        ).fetchall()
        for build_id, payload in rows:
            build = json.loads(payload)
            if build.get("status") in {"pending", "running"}:
                build.update(
                    status="cancelled",
                    current_stage="Build interrupted",
                    error=(
                        "The backend restarted while this build was running. "
                        "Submit a new build to continue."
                    ),
                )
                connection.execute(
                    "UPDATE build_records SET payload = ? WHERE build_id = ?",
                    (json.dumps(build), build_id),
                )
            active_builds[build_id] = build


_load_builds()


def get_orchestrator():
    """Get or create orchestrator instance."""
    global orchestrator
    if orchestrator is None:
        orchestrator = ForgeAIOrchestrator()
    return orchestrator


class BuildRequest(BaseModel):
    brief: str
    document_folder: Optional[str] = None
    source_type: Literal["folder", "website", "text"] = "folder"
    website_url: Optional[str] = None
    source_text: Optional[str] = None
    interactive: bool = False
    fast_mode: bool = False
    clarifying_questions: List[Dict[str, str]] = Field(default_factory=list)

    @field_validator("clarifying_questions")
    @classmethod
    def validate_clarifying_questions(cls, value):
        if len(value) > 5:
            raise ValueError("Intake accepts at most five clarifying questions.")
        if any(
            not item.get("question", "").strip()
            or not item.get("answer", "").strip()
            for item in value
        ):
            raise ValueError("Each clarification requires a question and an answer.")
        return value


class ChatRequest(BaseModel):
    agent_path: str
    document_folder: str
    message: str


SUPPORTED_SOURCE_EXTENSIONS = {".pdf", ".csv", ".txt", ".md"}
MAX_UPLOAD_BYTES = 20 * 1024 * 1024
MAX_WEBSITE_BYTES = 5 * 1024 * 1024
MAX_PASTED_TEXT_BYTES = 1024 * 1024
MIN_WEBSITE_TEXT_CHARS = 100


class _PageTextExtractor(HTMLParser):
    """Extract readable body text while ignoring navigation and executable content."""

    _SKIP_TAGS = {"script", "style", "noscript", "svg", "nav", "footer", "header"}
    _VOID_TAGS = {
        "area", "base", "br", "col", "embed", "hr", "img", "input",
        "link", "meta", "param", "source", "track", "wbr",
    }

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self._skip_tags: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, Optional[str]]]) -> None:
        tag = tag.lower()
        if self._skip_tags:
            if tag not in self._VOID_TAGS:
                self._skip_tags.append(tag)
            return
        if tag in self._SKIP_TAGS:
            self._skip_tags.append(tag)
        elif tag in {"br", "p", "div", "li", "tr", "h1", "h2", "h3"}:
            self.parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()
        if self._skip_tags:
            for index in range(len(self._skip_tags) - 1, -1, -1):
                if self._skip_tags[index] == tag:
                    del self._skip_tags[index:]
                    break
        elif tag in {"p", "div", "li", "tr", "h1", "h2", "h3"}:
            self.parts.append("\n")

    def handle_data(self, data: str) -> None:
        if not self._skip_tags:
            self.parts.append(data)


def _resolve_agent_path(build: dict) -> Optional[str]:
            """Return a usable agent definition path for a completed build."""
            result = build.get("result") or {}
            saved_path = result.get("agent_path")
            if saved_path and Path(saved_path).is_file():
                return str(Path(saved_path).resolve())

            agent_name = result.get("agent_name")
            if not agent_name:
                return None

            artifacts_dir = PROJECT_ROOT / "artifacts"
            candidates = sorted(
                artifacts_dir.glob("run_*/agent_definition.json"),
                key=lambda candidate: candidate.stat().st_mtime,
                reverse=True,
            )
            for candidate in candidates:
                try:
                    data = json.loads(candidate.read_text(encoding="utf-8"))
                except (OSError, json.JSONDecodeError):
                    continue
                if data.get("name") == agent_name:
                    return str(candidate.resolve())
            return None


def _build_response(build_id: str, build: dict) -> dict:
            """Add resolved chat paths without changing the persisted build record."""
            agent_path = _resolve_agent_path(build) if build.get("status") == "completed" else None
            result = dict(build.get("result") or {})
            if agent_path:
                result.setdefault("agent_path", agent_path)
            if build.get("document_folder"):
                result.setdefault("document_folder", build["document_folder"])
            created_at = build.get("created_at")
            if isinstance(created_at, str) and created_at and not (
                created_at.endswith("Z") or "+" in created_at[10:] or "-" in created_at[10:]
            ):
                created_at = f"{created_at}Z"
            return {
                "build_id": build_id,
                **build,
                "created_at": created_at,
                "result": result,
                "agent_path": agent_path,
            }


def _validate_source_folder(document_folder: str) -> Path:
    folder = Path(document_folder)
    if not folder.is_dir():
        raise HTTPException(
            status_code=400,
            detail=f"Document folder not found: {document_folder}",
        )
    if not any(
        file.is_file() and file.suffix.lower() in SUPPORTED_SOURCE_EXTENSIONS
        for file in folder.iterdir()
    ):
        raise HTTPException(
            status_code=400,
            detail="The selected folder has no supported documents (PDF, CSV, TXT, or MD).",
        )
    return folder


def _validate_public_url(url: str) -> str:
    try:
        parsed = urlsplit(url.strip())
        port = parsed.port
    except ValueError:
        raise HTTPException(status_code=400, detail="Enter a valid website URL.") from None
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise HTTPException(status_code=400, detail="Enter a valid public HTTP or HTTPS website URL.")
    if parsed.username or parsed.password:
        raise HTTPException(status_code=400, detail="Website URLs must not contain credentials.")
    if port not in {None, 80, 443}:
        raise HTTPException(status_code=400, detail="Website URLs may only use ports 80 or 443.")

    try:
        addresses = {
            ipaddress.ip_address(result[4][0])
            for result in socket.getaddrinfo(parsed.hostname, port or (443 if parsed.scheme == "https" else 80))
        }
    except (OSError, ValueError):
        raise HTTPException(status_code=400, detail="The website hostname could not be resolved.") from None

    if not addresses or any(not address.is_global for address in addresses):
        raise HTTPException(status_code=400, detail="Website sources must resolve to a public internet address.")
    return url.strip()


def _fetch_website_text(url: str) -> tuple[str, str]:
    """Fetch a public web page and return its final URL and extracted readable text."""
    current_url = _validate_public_url(url)
    session = requests.Session()
    session.trust_env = False

    for _ in range(4):
        current_url = _validate_public_url(current_url)
        try:
            response = session.get(
                current_url,
                headers={"User-Agent": "ForgeAI/1.0 (document source reader)"},
                timeout=(8, 20),
                stream=True,
                allow_redirects=False,
            )
        except requests.RequestException as error:
            raise HTTPException(status_code=400, detail=f"Could not fetch website: {error}") from error

        if response.is_redirect:
            location = response.headers.get("Location")
            response.close()
            if not location:
                raise HTTPException(status_code=400, detail="Website returned an invalid redirect.")
            current_url = urljoin(current_url, location)
            continue

        if response.status_code >= 400:
            status_code = response.status_code
            response.close()
            if status_code == 403:
                raise HTTPException(
                    status_code=400,
                    detail=(
                        "This website denied automated access (HTTP 403). "
                        "If you can view it in your browser, switch to Paste text and copy the page content, "
                        "or upload an authorized PDF/TXT copy. ForgeAI does not bypass website access controls."
                    ),
                )
            raise HTTPException(status_code=400, detail=f"Website returned HTTP {status_code}.")

        content_type = response.headers.get("Content-Type", "").split(";", 1)[0].lower()
        if content_type not in {"text/html", "application/xhtml+xml", "text/plain"}:
            response.close()
            raise HTTPException(
                status_code=400,
                detail="Website source must be an HTML or plain-text page. For PDF or other files, upload the document instead.",
            )

        body = bytearray()
        try:
            for chunk in response.iter_content(chunk_size=64 * 1024):
                if not chunk:
                    continue
                body.extend(chunk)
                if len(body) > MAX_WEBSITE_BYTES:
                    raise HTTPException(status_code=413, detail="Website page exceeds the 5 MB source limit.")
        finally:
            response.close()

        html = bytes(body).decode(response.encoding or "utf-8", errors="replace")
        if content_type == "text/plain":
            text = html
        else:
            parser = _PageTextExtractor()
            parser.feed(html)
            text = "".join(parser.parts)

        text = "\n".join(line.strip() for line in text.splitlines() if line.strip())
        if len(" ".join(text.split())) < MIN_WEBSITE_TEXT_CHARS:
            raise HTTPException(
                status_code=400,
                detail=(
                    "This webpage returned too little readable text to build a useful agent. "
                    "Use Paste text to provide the page content, or upload the document instead."
                ),
            )
        return current_url, text[:MAX_WEBSITE_BYTES]

    raise HTTPException(status_code=400, detail="Website redirected too many times.")


def _create_source_folder(source_id: str) -> Path:
    folder = PROJECT_ROOT / "artifacts" / "source_documents" / source_id
    folder.mkdir(parents=True, exist_ok=False)
    return folder


def _queue_build(
    build_id: str,
    brief: str,
    document_folder: str,
    interactive: bool,
    fast_mode: bool,
    source_type: str,
    background_tasks: BackgroundTasks,
    source_url: Optional[str] = None,
    clarifying_questions: Optional[List[Dict[str, str]]] = None,
) -> None:
    _validate_source_folder(document_folder)
    build = {
        "status": "pending",
        "brief": brief,
        "document_folder": document_folder,
        "source_type": source_type,
        "source_url": source_url,
        "interactive": interactive,
        "fast_mode": fast_mode,
        "clarifying_questions": clarifying_questions or [],
        "created_at": datetime.now(timezone.utc).isoformat(),
        "progress": 0,
        "current_stage": "Queued",
        "result": None,
        "error": None,
    }
    with builds_lock:
        active_builds[build_id] = build
        _save_build(build_id, build)
    background_tasks.add_task(
        run_build,
        build_id,
        brief,
        document_folder,
        interactive,
        fast_mode,
        clarifying_questions or [],
    )


@app.get("/")
async def root():
    """Root endpoint."""
    return {
        "message": "ForgeAI API",
        "version": "1.0.0",
        "status": "running"
    }


@app.get("/health")
async def health():
    """Health check endpoint."""
    return {"status": "healthy"}


@app.post("/api/build")
async def build_agent(request: BuildRequest, background_tasks: BackgroundTasks):
    """
    Start a build using an existing folder or a public website as its source.
    """
    if not request.brief.strip():
        raise HTTPException(status_code=400, detail="Brief is required.")

    build_id = str(uuid.uuid4())

    if request.source_type == "text":
        source_text = (request.source_text or "").strip()
        if not source_text:
            raise HTTPException(status_code=400, detail="Paste readable source text to continue.")
        if len(source_text.encode("utf-8")) > MAX_PASTED_TEXT_BYTES:
            raise HTTPException(status_code=413, detail="Pasted source text exceeds the 1 MB limit.")
        source_folder = _create_source_folder(build_id)
        (source_folder / "pasted_source.txt").write_text(
            source_text,
            encoding="utf-8",
        )
        _queue_build(
            build_id=build_id,
            brief=request.brief.strip(),
            document_folder=str(source_folder),
            interactive=request.interactive,
            fast_mode=request.fast_mode,
            source_type="text",
            background_tasks=background_tasks,
            source_url=request.website_url,
            clarifying_questions=request.clarifying_questions,
        )
    elif request.source_type == "website":
        if not request.website_url:
            raise HTTPException(status_code=400, detail="Website URL is required.")
        validated_url = _validate_public_url(request.website_url)
        build = {
            "status": "pending",
            "brief": request.brief.strip(),
            "document_folder": None,
            "source_type": "website",
            "source_url": validated_url,
            "interactive": request.interactive,
            "fast_mode": request.fast_mode,
            "clarifying_questions": request.clarifying_questions,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "progress": 0,
            "current_stage": "Queued to fetch website source",
            "result": None,
            "error": None,
        }
        with builds_lock:
            active_builds[build_id] = build
            _save_build(build_id, build)
        background_tasks.add_task(
            run_website_build,
            build_id,
            request.brief.strip(),
            validated_url,
            request.interactive,
            request.fast_mode,
            request.clarifying_questions,
        )
    else:
        if not request.document_folder:
            raise HTTPException(status_code=400, detail="Document folder is required.")
        _queue_build(
            build_id=build_id,
            brief=request.brief.strip(),
            document_folder=request.document_folder,
            interactive=request.interactive,
            fast_mode=request.fast_mode,
            source_type=request.source_type,
            background_tasks=background_tasks,
            clarifying_questions=request.clarifying_questions,
        )

    return {
        "build_id": build_id,
        "status": "pending",
        "message": "Build started"
    }


@app.post("/api/build/upload")
async def build_agent_from_uploads(
    background_tasks: BackgroundTasks,
    brief: str = Form(...),
    interactive: bool = Form(False),
    fast_mode: bool = Form(False),
    clarifying_questions: str = Form("[]"),
    files: list[UploadFile] = File(...),
):
    """Start a build from user-uploaded source documents."""
    if not brief.strip():
        raise HTTPException(status_code=400, detail="Brief is required.")
    if not files:
        raise HTTPException(status_code=400, detail="Upload at least one source document.")
    if len(files) > 20:
        raise HTTPException(status_code=400, detail="Upload no more than 20 files at a time.")
    try:
        intake_questions = json.loads(clarifying_questions)
        if not isinstance(intake_questions, list) or any(
            not isinstance(item, dict)
            or not isinstance(item.get("question"), str)
            or not isinstance(item.get("answer"), str)
            for item in intake_questions
        ):
            raise ValueError("Expected a list of question/answer objects.")
        if len(intake_questions) > 5:
            raise ValueError("Intake accepts at most five clarifying questions.")
        if any(
            not item["question"].strip() or not item["answer"].strip()
            for item in intake_questions
        ):
            raise ValueError("Each clarification requires a question and an answer.")
    except (json.JSONDecodeError, ValueError) as error:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid clarifying_questions form value: {error}",
        ) from error

    pending_files: list[tuple[str, bytes]] = []
    total_bytes = 0
    for upload in files:
        raw_name = (upload.filename or "").replace("\\", "/").rsplit("/", 1)[-1]
        raw_name = re.sub(r'[<>:"|?*\x00-\x1f]', "_", raw_name).strip(" .")
        suffix = Path(raw_name).suffix.lower()
        if not raw_name or suffix not in SUPPORTED_SOURCE_EXTENSIONS:
            raise HTTPException(
                status_code=400,
                detail=f"Unsupported source file '{raw_name}'. Use PDF, CSV, TXT, or MD files.",
            )
        content = await upload.read(MAX_UPLOAD_BYTES + 1 - total_bytes)
        total_bytes += len(content)
        if total_bytes > MAX_UPLOAD_BYTES:
            raise HTTPException(status_code=413, detail="Combined uploads exceed the 20 MB limit.")
        if not content:
            raise HTTPException(status_code=400, detail=f"Source file '{raw_name}' is empty.")
        pending_files.append((raw_name, content))

    build_id = str(uuid.uuid4())
    source_folder = _create_source_folder(build_id)
    for index, (filename, content) in enumerate(pending_files, start=1):
        stored_name = f"{index:02d}_{filename}"
        (source_folder / stored_name).write_bytes(content)
    await asyncio.gather(*(upload.close() for upload in files))

    _queue_build(
        build_id=build_id,
        brief=brief.strip(),
        document_folder=str(source_folder),
        interactive=interactive,
        fast_mode=fast_mode,
        source_type="upload",
        background_tasks=background_tasks,
        clarifying_questions=intake_questions,
    )

    return {
        "build_id": build_id,
        "status": "pending",
        "message": "Build started",
    }


async def run_build(
    build_id: str,
    brief: str,
    document_folder: str,
    interactive: bool,
    fast_mode: bool,
    clarifying_questions: Optional[List[Dict[str, str]]] = None,
):
    """Run the build process in background."""
    try:
        _update_build(
            build_id,
            status="running",
            progress=2,
            current_stage="Starting build",
        )

        # Get orchestrator and run
        orc = get_orchestrator()

        def update_progress(stage: str, progress: int):
            with builds_lock:
                build = active_builds.get(build_id)
                if build and build["status"] == "running":
                    _update_build(
                        build_id,
                        current_stage=stage,
                        progress=progress,
                    )

        report = await asyncio.to_thread(
            orc.run,
            brief_text=brief,
            document_folder=document_folder,
            interactive=interactive,
            fast_mode=fast_mode,
            progress_callback=update_progress,
            clarifying_questions=clarifying_questions,
        )

        agent_path = Path(report.artifact_path or "") / "agent_definition.json"
        if not agent_path.is_file():
            raise FileNotFoundError(f"Generated agent definition was not saved: {agent_path}")

        _update_build(
            build_id,
            status="completed",
            progress=100,
            current_stage="Build complete",
            result={
                "overall_score": report.scorecard.overall_score,
                "passed": report.scorecard.passed,
                "total": report.scorecard.total_cases,
                "confidence": report.confidence_level,
                "agent_name": report.agent_definition.name,
                "agent_description": report.agent_definition.description,
                "agent_path": str(agent_path.resolve()),
                "document_folder": str(Path(document_folder).resolve()),
                "recommendations": report.recommendations,
                "remaining_failures": report.remaining_failures
            },
        )

    except Exception as e:
        import traceback
        _update_build(
            build_id,
            status="failed",
            current_stage="Build failed",
            error=str(e),
            traceback=traceback.format_exc(),
        )
    except asyncio.CancelledError:
        if build_id in active_builds:
            _update_build(
                build_id,
                status="cancelled",
                current_stage="Build cancelled",
                error=(
                "The backend shut down while this build was running. "
                "Start the backend again and submit a new build."
                ),
            )


async def run_website_build(
    build_id: str,
    brief: str,
    website_url: str,
    interactive: bool,
    fast_mode: bool,
    clarifying_questions: Optional[List[Dict[str, str]]] = None,
) -> None:
    """Fetch and persist a website source, then continue with the normal build."""
    _update_build(
        build_id,
        status="running",
        progress=2,
        current_stage="Fetching website source",
    )
    try:
        final_url, text = await asyncio.to_thread(_fetch_website_text, website_url)
        source_folder = _create_source_folder(build_id)
        (source_folder / "website_source.txt").write_text(
            f"Source URL: {final_url}\n\n{text}",
            encoding="utf-8",
        )
        _update_build(
            build_id,
            document_folder=str(source_folder),
            source_url=final_url,
        )
        await run_build(
            build_id,
            brief,
            str(source_folder),
            interactive,
            fast_mode,
            clarifying_questions,
        )
    except Exception as error:
        _update_build(
            build_id,
            status="failed",
            current_stage="Website source failed",
            error=str(error.detail if isinstance(error, HTTPException) else error),
        )


@app.get("/api/build/{build_id}")
async def get_build_status(build_id: str):
    """Get build status."""
    if build_id not in active_builds:
        raise HTTPException(status_code=404, detail="Build not found")

    return _build_response(build_id, active_builds[build_id])


@app.get("/api/builds")
async def list_builds():
    """List all builds."""
    completed_builds = [
        _build_response(build_id, build)
        for build_id, build in active_builds.items()
    ]
    completed_builds.sort(key=lambda build: build.get("created_at", ""), reverse=True)
    return {
        "builds": completed_builds
    }


@app.post("/api/chat")
async def chat(request: ChatRequest):
    """
    Chat with an agent.

    Returns the agent's response.
    """
    try:
        # Load agent
        agent_path = Path(request.agent_path)
        if not agent_path.exists():
            raise HTTPException(status_code=400, detail=f"Agent definition not found: {request.agent_path}")

        with open(agent_path, 'r') as f:
            agent_data = json.load(f)

        agent = AgentDefinition(**agent_data)

        # Create chat runner
        runner = ChatRunner(agent, request.document_folder)

        # Get response
        response = runner.chat(request.message)

        return {
            "response": response,
            "agent_name": agent.name
        }

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/artifacts")
async def list_artifacts():
    """List all artifact directories."""
    artifacts_dir = PROJECT_ROOT / "artifacts"
    if not artifacts_dir.exists():
        return {"artifacts": []}

    runs = sorted(
        [d for d in artifacts_dir.iterdir() if d.is_dir()],
        key=lambda x: x.stat().st_mtime,
        reverse=True
    )

    return {
        "artifacts": [
            {
                "name": run.name,
                "path": str(run),
                "modified": datetime.fromtimestamp(run.stat().st_mtime).isoformat()
            }
            for run in runs
        ]
    }


@app.get("/api/artifacts/{run_name}")
async def get_artifact_files(run_name: str):
    """Get files in an artifact directory."""
    run_path = PROJECT_ROOT / "artifacts" / run_name
    if not run_path.exists():
        raise HTTPException(status_code=404, detail="Artifact run not found")

    files = [f for f in run_path.iterdir() if f.is_file()]

    return {
        "files": [
            {
                "name": f.name,
                "path": str(f),
                "size": f.stat().st_size
            }
            for f in files
        ]
    }


@app.get("/api/artifacts/{run_name}/{file_name}")
async def get_artifact_content(run_name: str, file_name: str):
    """Get content of an artifact file."""
    file_path = PROJECT_ROOT / "artifacts" / run_name / file_name
    if not file_path.exists():
        raise HTTPException(status_code=404, detail="File not found")

    try:
        if file_path.suffix == '.json':
            with open(file_path, 'r') as f:
                content = json.load(f)
            return {"type": "json", "content": content}
        elif file_path.suffix == '.txt':
            with open(file_path, 'r', encoding='utf-8') as f:
                content = f.read()
            return {"type": "text", "content": content}
        else:
            return {"type": "binary", "size": file_path.stat().st_size}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
