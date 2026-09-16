"""Local bridge routes: let the web UI trigger the real `oscilon` CLI.

This intentionally does not import AppServices / LangGraph / Docker. Each
request just spawns the same command you'd run by hand —

    uv run oscilon "<prompt>" [--voice-over] [--visual-review] ...

— as a subprocess, and polls the Postgres-backed JobStore (the same store
the CLI itself writes to) for real status/progress. That keeps this router
thin and keeps a single source of truth for job state.
"""

from __future__ import annotations

import os
import re
import subprocess
import threading
import uuid
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from app.dependencies import get_store
from oscilon.domain.schemas import ChatMessageRecord, ChatRecord
from shared.config import get_settings

PROJECT_ROOT = Path(__file__).resolve().parents[3]
JOB_ID_RE = re.compile(r"^Oscilon job:\s*(\S+)\s*$")

router = APIRouter(prefix="/api/oscilon")


class BridgeJob:
    def __init__(self, bridge_id: str) -> None:
        self.bridge_id = bridge_id
        self.oscilon_job_id: str | None = None
        self.process: subprocess.Popen[str] | None = None
        self.returncode: int | None = None
        self.tail: list[str] = []  # last lines of combined output, for crash diagnostics
        self.lock = threading.Lock()

    def append_tail(self, line: str) -> None:
        with self.lock:
            self.tail.append(line)
            if len(self.tail) > 40:
                self.tail = self.tail[-40:]


JOBS: dict[str, BridgeJob] = {}
JOBS_LOCK = threading.Lock()


class CreateJobRequest(BaseModel):
    chat_id: str | None = None
    prompt: str = Field(min_length=10, max_length=8_000)
    voiceover: bool = False
    visual_review: bool = False
    quality: Literal["l", "m", "h", "k"] = "h"
    max_duration_seconds: int = Field(default=90, ge=1, le=300)


class CreateJobResponse(BaseModel):
    bridge_id: str


class VideoInfo(BaseModel):
    url: str
    scene_name: str
    duration_seconds: float


class JobStatusResponse(BaseModel):
    bridge_id: str
    oscilon_job_id: str | None
    status: str
    error: str | None = None
    video: VideoInfo | None = None


def _run_job(bridge_job: BridgeJob, request: CreateJobRequest) -> None:
    # `oscilon` is the console script this project installs (pyproject.toml
    # [project.scripts]). It's resolved from PATH so this works whether the
    # server itself was started with `uv run uvicorn ...` (PATH already has
    # .venv/bin prepended) or baked into a container image the same way.
    args = ["oscilon", "--director"]

    if request.chat_id:
        args += ["--chat-id", request.chat_id]
    if request.voiceover:
        args.append("--voice-over")
    if request.visual_review:
        args.append("--visual-review")
    args += ["--quality", request.quality]
    args += ["--max-duration", str(request.max_duration_seconds)]
    args.append(request.prompt)

    process = subprocess.Popen(
        args,
        cwd=PROJECT_ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        bufsize=1,
        # Without this, the CHILD's stdout is block-buffered (it isn't a
        # TTY), so its print()s sit unflushed until the process exits —
        # `bufsize=1` above only controls how *we* read, not how it writes.
        # That silently breaks the "Oscilon job: <id>" line detection below.
        env={**os.environ, "PYTHONUNBUFFERED": "1"},
    )
    bridge_job.process = process

    assert process.stdout is not None
    for line in process.stdout:
        line = line.rstrip("\n")
        bridge_job.append_tail(line)
        print(f"[oscilon:{bridge_job.bridge_id}] {line}", flush=True)
        match = JOB_ID_RE.match(line)
        if match and bridge_job.oscilon_job_id is None:
            bridge_job.oscilon_job_id = match.group(1)

    bridge_job.returncode = process.wait()


@router.post("/jobs", response_model=CreateJobResponse)
def create_job(request: CreateJobRequest) -> CreateJobResponse:
    bridge_id = uuid.uuid4().hex
    bridge_job = BridgeJob(bridge_id)
    with JOBS_LOCK:
        JOBS[bridge_id] = bridge_job

    thread = threading.Thread(target=_run_job, args=(bridge_job, request), daemon=True)
    thread.start()

    return CreateJobResponse(bridge_id=bridge_id)


def _video_info(bridge_job: BridgeJob) -> VideoInfo | None:
    if bridge_job.oscilon_job_id is None:
        return None
    record = get_store().get(bridge_job.oscilon_job_id)
    if record is None or record.artifact is None:
        return None
    artifact = record.artifact
    if not artifact.exists():
        return None
    return VideoInfo(
        url=f"/api/oscilon/jobs/{bridge_job.bridge_id}/video",
        scene_name=artifact.scene_name,
        duration_seconds=artifact.duration_seconds,
    )


@router.get("/jobs/{bridge_id}", response_model=JobStatusResponse)
def get_job(bridge_id: str) -> JobStatusResponse:
    with JOBS_LOCK:
        bridge_job = JOBS.get(bridge_id)
    if bridge_job is None:
        raise HTTPException(status_code=404, detail="Unknown job")

    if bridge_job.oscilon_job_id is not None:
        record = get_store().get(bridge_job.oscilon_job_id)
        if record is not None:
            return JobStatusResponse(
                bridge_id=bridge_id,
                oscilon_job_id=bridge_job.oscilon_job_id,
                status=record.status.value,
                error=record.error,
                video=_video_info(bridge_job),
            )

    # No job row yet (or the CLI hasn't printed its job id yet).
    if bridge_job.returncode is None:
        return JobStatusResponse(bridge_id=bridge_id, oscilon_job_id=None, status="starting")

    if bridge_job.returncode == 0:
        return JobStatusResponse(bridge_id=bridge_id, oscilon_job_id=None, status="starting")

    with bridge_job.lock:
        tail = "\n".join(bridge_job.tail)
    return JobStatusResponse(
        bridge_id=bridge_id,
        oscilon_job_id=None,
        status="crashed",
        error=tail or "oscilon exited before creating a job",
    )


@router.get("/jobs/{bridge_id}/video")
def get_job_video(bridge_id: str) -> FileResponse:
    with JOBS_LOCK:
        bridge_job = JOBS.get(bridge_id)
    if bridge_job is None or bridge_job.oscilon_job_id is None:
        raise HTTPException(status_code=404, detail="Unknown job")

    record = get_store().get(bridge_job.oscilon_job_id)
    if record is None or record.artifact is None:
        raise HTTPException(status_code=404, detail="Video not ready")

    animations_root = get_settings().animations_dir.resolve()
    raw_path = record.artifact.video_path.replace("\\", "/")
    if "/animations/" in raw_path:
        rel_path = raw_path.split("/animations/")[-1]
        video_path = (animations_root / rel_path).resolve()
    else:
        video_path = Path(record.artifact.video_path).resolve()

    if not video_path.exists():
        raise HTTPException(status_code=404, detail="Video not found on disk")

    if animations_root not in video_path.parents:
        raise HTTPException(status_code=400, detail="Invalid video path")

    return FileResponse(video_path, media_type="video/mp4")


@router.get("/videos/{job_id}")
def get_historical_video(job_id: str) -> FileResponse:
    store = get_store()
    record = store.get(job_id, tenant_id="local")

    if record is None or record.artifact is None:
        raise HTTPException(status_code=404, detail="Video not found")

    animations_root = get_settings().animations_dir.resolve()
    raw_path = record.artifact.video_path.replace("\\", "/")
    if "/animations/" in raw_path:
        rel_path = raw_path.split("/animations/")[-1]
        video_path = (animations_root / rel_path).resolve()
    else:
        video_path = Path(record.artifact.video_path).resolve()

    if not video_path.exists():
        raise HTTPException(status_code=404, detail="Video not found on disk")

    if animations_root not in video_path.parents:
        raise HTTPException(status_code=400, detail="Invalid video path")

    return FileResponse(video_path, media_type="video/mp4")


class ChatSessionResponse(BaseModel):
    chat: ChatRecord
    messages: list[ChatMessageRecord]


class ChatCreateRequest(BaseModel):
    title: str


@router.post("/chats", response_model=ChatRecord)
def create_new_chat(request: ChatCreateRequest):
    store = get_store()
    chat_id = uuid.uuid4().hex
    return store.create_chat(
        chat_id=chat_id, tenant_id="local", user_id="local-user", title=request.title
    )


@router.get("/chats", response_model=list[ChatRecord])
def list_sidebar_history():
    store = get_store()
    return store.list_chats(tenant_id="local", user_id="local-user")


@router.get("/chats/{chat_id}", response_model=ChatSessionResponse)
def get_chat_session(chat_id: str):
    store = get_store()
    chat = store.get_chat(chat_id, tenant_id="local")
    if not chat:
        raise HTTPException(status_code=404, detail="Chat not found")

    messages = store.list_messages_for_chat(chat_id, tenant_id="local")
    return ChatSessionResponse(chat=chat, messages=messages)


@router.delete("/chats/{chat_id}")
def delete_chat_session(chat_id: str):
    store = get_store()
    success = store.delete_chat(chat_id, tenant_id="local")
    if not success:
        raise HTTPException(status_code=404, detail="Chat not found")
    return {"status": "success", "detail": "Chat deleted"}
