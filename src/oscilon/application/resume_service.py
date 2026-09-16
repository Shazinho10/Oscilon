"""Helpers for resuming a failed LangGraph animation job from durable checkpoints."""

from __future__ import annotations

from typing import Any

from langgraph.graph import START

from oscilon.domain.schemas import CodeReviewVerdict, JobStatus, RetryPolicy


def expand_retry_policy(policy: RetryPolicy, *, bump: int = 3) -> RetryPolicy:
    return RetryPolicy(
        max_generation_attempts=min(policy.max_generation_attempts + bump, 20),
        max_code_review_attempts=min(policy.max_code_review_attempts + bump, 10),
        max_render_attempts=min(policy.max_render_attempts + bump, 15),
        max_visual_attempts=min(policy.max_visual_attempts + bump, 10),
    )


def resolve_resume_as_node(values: dict[str, Any]) -> str:
    """
    Return the checkpoint `as_node` whose *successors* should run next.

    LangGraph treats `as_node` as the node that just finished, then continues
    from that node's outgoing edges.
    """
    status = values.get("status")
    status_value = getattr(status, "value", status)
    has_code = values.get("generated_code") is not None
    has_preview = values.get("preview") is not None
    visual = values.get("visual_review")
    request = values.get("request")
    visual_enabled = bool(getattr(request, "enable_visual_review", False))
    code_review = values.get("code_review")

    if status_value == JobStatus.RENDERING_FINAL.value and has_code and has_preview:
        if visual_enabled and visual and getattr(visual, "approved", False):
            return "review_visuals"
        if not visual_enabled:
            return "render_preview"
        return "render_preview"

    if status_value == JobStatus.REVIEWING_VISUALS.value and has_preview:
        return "render_preview"

    if status_value == JobStatus.RENDERING_PREVIEW.value and has_code:
        # Re-enter preview when review already approved; otherwise regenerate.
        if code_review and getattr(code_review, "approved", False):
            return "review_code"
        if values.get("static_validation_passed"):
            return "review_code"
        return START

    if status_value == JobStatus.REVIEWING_CODE.value and has_code:
        return START

    if has_preview and visual_enabled and not (visual and getattr(visual, "approved", False)):
        return "render_preview"

    if has_preview and not visual_enabled:
        return "render_preview"

    # Default after hard failure: regenerate with preserved feedback/artifacts.
    if has_code:
        return START

    return START


def build_resume_state_update(
    values: dict[str, Any],
    *,
    previous_error: str | None,
) -> dict[str, Any]:
    policy = values.get("retry_policy") or RetryPolicy()
    if not isinstance(policy, RetryPolicy):
        policy = RetryPolicy.model_validate(policy)

    feedback = list(values.get("feedback") or [])
    if previous_error:
        feedback.append(f"Resuming after failure: {previous_error}")

    update: dict[str, Any] = {
        "error": None,
        "status": JobStatus.QUEUED,
        "retry_policy": expand_retry_policy(policy),
        "feedback": feedback,
    }

    # Ensure routing can reach Docker when static validation previously passed.
    code_review = values.get("code_review")
    if (
        values.get("generated_code") is not None
        and values.get("preview") is None
        and values.get("static_validation_passed")
        and (code_review is None or not getattr(code_review, "approved", False))
    ):
        update["code_review"] = CodeReviewVerdict(
            approved=True,
            summary="Approved for resume after prior static validation.",
        )

    return update
