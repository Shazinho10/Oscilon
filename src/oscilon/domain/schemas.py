from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field


class JobStatus(StrEnum):
    QUEUED = "queued"
    GENERATING = "generating"
    REVIEWING_CODE = "reviewing_code"
    RENDERING_PREVIEW = "rendering_preview"
    REVIEWING_VISUALS = "reviewing_visuals"
    RENDERING_FINAL = "rendering_final"
    COMPLETED = "completed"
    FAILED = "failed"


class RenderProfile(StrEnum):
    CORE = "core"
    MATH = "math"
    PHYSICS = "physics"
    CHEMISTRY = "chemistry"
    DATA = "data"


class AnimationRequest(BaseModel):
    prompt: str = Field(min_length=10, max_length=8_000)
    enable_director: bool = True
    enable_visual_review: bool = False
    enable_voiceover: bool = False
    final_quality: str = Field(default="h", pattern="^[lmhk]$")
    max_duration_seconds: int = Field(default=90, ge=1, le=300)


class Narration(BaseModel):
    script: str


class VoiceoverArtifact(BaseModel):
    audio_path: str
    voice_id: str | None = None
    model_id: str | None = None
    duration_seconds: float = 0


class BriefDepth(StrEnum):
    SKIM = "skim"
    STANDARD = "standard"
    THOROUGH = "thorough"


class BeatKind(StrEnum):
    SCIENCE = "science"
    EDITORIAL = "editorial"


class EditorialRole(StrEnum):
    TITLE = "title"
    LOWER_THIRD = "lower_third"
    RECAP = "recap"
    CAPTIONS = "captions"
    STAT = "stat"
    COMPARE = "compare"
    TIMELINE = "timeline"
    STEPS = "steps"
    MYTH = "myth"


WRAPPER_EDITORIAL_ROLES = {
    EditorialRole.TITLE,
    EditorialRole.LOWER_THIRD,
    EditorialRole.RECAP,
    EditorialRole.CAPTIONS,
}


class MotionDosage(StrEnum):
    NONE = "none"
    WRAPPER = "wrapper"
    MIXED = "mixed"
    HEAVY = "heavy"


class UserBrief(BaseModel):
    topic: str = ""
    audience: str = ""
    must_show: list[str] = Field(default_factory=list)
    must_not: list[str] = Field(default_factory=list)
    analogy: str = ""
    given_facts: list[str] = Field(default_factory=list)
    emphasis: str = ""
    depth: BriefDepth = BriefDepth.STANDARD


class DirectorBeat(BaseModel):
    id: str = ""
    kind: BeatKind = BeatKind.SCIENCE
    role: EditorialRole | None = None
    duration_s: float = Field(default=8, ge=0.5, le=120)
    visual: str = ""
    vo: str = ""
    t0: float = 0
    t1: float = 0


class DirectorPlan(BaseModel):
    title: str = ""
    script: str
    scenes: list[str] = Field(default_factory=list)
    brief: UserBrief = Field(default_factory=UserBrief)
    dosage: MotionDosage = MotionDosage.WRAPPER
    beats: list[DirectorBeat] = Field(default_factory=list)


class GeneratedCode(BaseModel):
    explanation: str
    imports: str = "from manim import *"
    code: str
    scene_name: str = Field(description="Name of the single Manim Scene subclass")
    render_profile: RenderProfile = Field(
        default=RenderProfile.CORE,
        description="Curated renderer environment required by this scene",
    )

    @property
    def source(self) -> str:
        return f"{self.imports.strip()}\n\n{self.code.strip()}\n"


class ReviewIssue(BaseModel):
    severity: str = Field(pattern="^(info|warning|error)$")
    message: str
    timestamp_seconds: float | None = None


class CodeReviewVerdict(BaseModel):
    approved: bool
    summary: str
    issues: list[ReviewIssue] = Field(default_factory=list)


class RenderArtifact(BaseModel):
    video_path: str
    scene_name: str
    duration_seconds: float = 0
    width: int = 0
    height: int = 0
    frame_paths: list[str] = Field(default_factory=list)
    stdout: str = ""
    stderr: str = ""

    def exists(self) -> bool:
        return Path(self.video_path).is_file()


class VisualReviewVerdict(BaseModel):
    approved: bool
    score: float = Field(ge=0, le=1)
    summary: str
    issues: list[ReviewIssue] = Field(default_factory=list)


class RetryPolicy(BaseModel):
    max_generation_attempts: int = Field(default=2, ge=1, le=20)
    max_code_review_attempts: int = Field(default=2, ge=1, le=10)
    max_render_attempts: int = Field(default=2, ge=1, le=15)
    max_visual_attempts: int = Field(default=2, ge=1, le=10)


class TenantRecord(BaseModel):
    id: str
    name: str
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


class ChatRecord(BaseModel):
    id: str
    tenant_id: str
    user_id: str
    title: str
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


class ChatMessageRecord(BaseModel):
    id: str
    chat_id: str
    job_id: str | None = None
    tenant_id: str
    user_id: str
    user_question: str
    assistant_response: str | None = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


class JobRecord(BaseModel):
    id: str
    request: AnimationRequest
    status: JobStatus = JobStatus.QUEUED
    error: str | None = None
    artifact: RenderArtifact | None = None
    chat_id: str | None = None
    tenant_id: str | None = None
    user_id: str | None = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


class CreateChatRequest(BaseModel):
    title: str = Field(default="New animation chat", min_length=1, max_length=200)


class CreateChatJobRequest(AnimationRequest):
    """Create a generation job inside an existing chat."""


class JobAccepted(BaseModel):
    id: str
    status: JobStatus
    chat_id: str | None = None
    tenant_id: str | None = None


class JobResponse(JobRecord):
    download_url: str | None = None


class ChatResponse(ChatRecord):
    jobs: list[JobResponse] = Field(default_factory=list)
    messages: list[ChatMessageRecord] = Field(default_factory=list)


class TenantContext(BaseModel):
    tenant_id: str
    user_id: str


class HealthResponse(BaseModel):
    status: str = "ok"


JsonDict = dict[str, Any]
