from typing import Annotated, TypedDict

from langgraph.graph.message import add_messages

from oscilon.domain.schemas import (
    AnimationRequest,
    CodeReviewVerdict,
    DirectorPlan,
    GeneratedCode,
    JobStatus,
    Narration,
    RenderArtifact,
    RetryPolicy,
    UserBrief,
    VisualReviewVerdict,
    VoiceoverArtifact,
)


class AnimationState(TypedDict, total=False):
    job_id: str
    chat_id: str
    tenant_id: str
    request: AnimationRequest
    status: JobStatus
    messages: Annotated[list, add_messages]
    script: str
    director_plan: DirectorPlan
    brief: UserBrief
    narration: Narration
    voiceover: VoiceoverArtifact
    generated_code: GeneratedCode
    code_review: CodeReviewVerdict
    preview: RenderArtifact
    artifact: RenderArtifact
    visual_review: VisualReviewVerdict
    generation_attempts: int
    code_review_attempts: int
    render_attempts: int
    visual_attempts: int
    static_validation_passed: bool
    retry_policy: RetryPolicy
    feedback: list[str]
    error: str | None
