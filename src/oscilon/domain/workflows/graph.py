from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from langgraph.graph import END, START, StateGraph

from oscilon.application.execution_service import RenderError
from oscilon.application.motion_service import NoOpMotionWrapper
from oscilon.application.render_service import RenderService
from oscilon.domain.agents.code_generator.agent import CodeGenerator
from oscilon.domain.agents.code_reviewer.agent import CodeReviewer
from oscilon.domain.agents.director.agent import DirectorAgent
from oscilon.domain.agents.script_narrator.agent import ScriptNarrator
from oscilon.domain.agents.state import AnimationState
from oscilon.domain.agents.tts.agent import ElevenLabsTTSAgent
from oscilon.domain.agents.visual_reviewer.agent import VisualReviewer
from oscilon.domain.schemas import JobStatus
from oscilon.observability import observe_span
from shared.config import Settings, get_settings
from shared.logging import get_logger

StatusCallback = Callable[[str, JobStatus, str | None, Any | None], None]
logger = get_logger(__name__)


def build_graph(
    generator: CodeGenerator,
    code_reviewer: CodeReviewer,
    renderer: RenderService,
    visual_reviewer: VisualReviewer | None,
    *,
    director: DirectorAgent | None = None,
    narrator: ScriptNarrator | None = None,
    tts_agent: ElevenLabsTTSAgent | None = None,
    motion_wrapper: Any | None = None,
    status_callback: StatusCallback | None = None,
    checkpointer: Any | None = None,
    settings: Settings | None = None,
):
    settings = settings or get_settings()
    generator = generator or CodeGenerator(settings=settings)
    code_reviewer = code_reviewer or CodeReviewer(settings=settings)
    renderer = renderer or RenderService(settings=settings)
    director = director or DirectorAgent(settings=settings)
    narrator = narrator or ScriptNarrator(settings=settings)
    tts_agent = tts_agent or ElevenLabsTTSAgent(settings=settings)
    motion_wrapper = motion_wrapper or NoOpMotionWrapper()

    def report(state: AnimationState, status: JobStatus, error: str | None = None, artifact=None):
        logger.info("Job %s entered stage %s", state["job_id"], status.value)
        if error:
            logger.error("Job %s stage error: %s", state["job_id"], error)
        if status_callback:
            status_callback(state["job_id"], status, error, artifact)

    def direct(state: AnimationState) -> dict:
        report(state, JobStatus.GENERATING)
        return director.direct(state)

    def narrate(state: AnimationState) -> dict:
        report(state, JobStatus.GENERATING)
        return narrator.narrate(state)

    def generate(state: AnimationState) -> dict:
        report(state, JobStatus.GENERATING)
        return generator.generate(state)

    def review_code(state: AnimationState) -> dict:
        report(state, JobStatus.REVIEWING_CODE)
        return code_reviewer.review(state)

    def render_preview(state: AnimationState) -> dict:
        report(state, JobStatus.RENDERING_PREVIEW)
        attempts = state.get("render_attempts", 0) + 1
        metadata = {
            "job_id": state["job_id"],
            "stage": "render_preview",
            "render_attempt": attempts,
            "scene_name": state["generated_code"].scene_name,
            "render_profile": state["generated_code"].render_profile.value,
        }
        with observe_span(
            settings,
            name="oscilon-render_preview",
            metadata=metadata,
            input_data={"scene_name": state["generated_code"].scene_name},
            as_type="span",
        ) as span:
            try:
                artifact = renderer.render_preview(state["job_id"], state["generated_code"])
                diagnostics = renderer.deterministic_diagnostics(
                    artifact,
                    state["request"].max_duration_seconds,
                )
                if span is not None:
                    span.update(
                        output={
                            "status": "ok",
                            "duration_seconds": artifact.duration_seconds,
                            "diagnostics": diagnostics,
                        }
                    )
                return {
                    "preview": artifact,
                    "render_attempts": attempts,
                    "feedback": list(state.get("feedback", [])) + diagnostics,
                    "status": JobStatus.RENDERING_PREVIEW,
                    "error": None,
                }
            except RenderError as exc:
                logger.warning(
                    "Preview render attempt %s failed for job %s: %s",
                    attempts,
                    state["job_id"],
                    exc,
                )
                if span is not None:
                    span.update(level="ERROR", status_message=str(exc), output={"status": "error"})
                return {
                    "render_attempts": attempts,
                    "feedback": [
                        "Fix the exact runtime failure in this Docker/Manim traceback. "
                        "Do not make unrelated changes:\n"
                        f"{exc}"
                    ],
                    "status": JobStatus.RENDERING_PREVIEW,
                    "error": str(exc),
                }

    def review_visuals(state: AnimationState) -> dict:
        report(state, JobStatus.REVIEWING_VISUALS)
        if visual_reviewer is None:
            logger.error("The configured video review model is unavailable")
            return {
                "visual_attempts": state.get("visual_attempts", 0) + 1,
                "error": "The configured video review model is unavailable",
                "feedback": list(state.get("feedback", []))
                + ["Configure the API key required by the video review model."],
            }
        try:
            return visual_reviewer.review(state)
        except Exception as exc:
            logger.exception("Visual review failed for job %s", state["job_id"])
            return {
                "visual_attempts": state.get("visual_attempts", 0) + 1,
                "error": f"Visual review failed: {exc}",
                "feedback": list(state.get("feedback", [])) + [f"Visual review failed: {exc}"],
            }

    def render_final(state: AnimationState) -> dict:
        report(state, JobStatus.RENDERING_FINAL)
        metadata = {
            "job_id": state["job_id"],
            "stage": "render_final",
            "scene_name": state["generated_code"].scene_name,
            "final_quality": state["request"].final_quality,
            "render_profile": state["generated_code"].render_profile.value,
        }
        with observe_span(
            settings,
            name="oscilon-render_final",
            metadata=metadata,
            input_data={"scene_name": state["generated_code"].scene_name},
            as_type="span",
        ) as span:
            try:
                voiceover = None
                if state["request"].enable_voiceover:
                    with ThreadPoolExecutor(max_workers=2) as executor:
                        render_future = executor.submit(
                            renderer.render_final,
                            state["job_id"],
                            state["generated_code"],
                            state["request"].final_quality,
                        )
                        voiceover_future = executor.submit(tts_agent.synthesize, state)
                        artifact = render_future.result()
                        voiceover = voiceover_future.result()["voiceover"]
                else:
                    artifact = renderer.render_final(
                        state["job_id"],
                        state["generated_code"],
                        state["request"].final_quality,
                    )

                if voiceover and voiceover.audio_path:
                    audio_path = Path(voiceover.audio_path)
                    video_path = Path(artifact.video_path)
                    if audio_path.exists() and video_path.exists() and tts_agent is not None:
                        final_path = video_path.with_name(f"{video_path.stem}_with_voiceover.mp4")
                        merged_path = tts_agent.service.merge_with_video(
                            str(video_path),
                            str(audio_path),
                            str(final_path),
                        )
                        artifact.video_path = merged_path
                        artifact.duration_seconds = max(
                            artifact.duration_seconds,
                            voiceover.duration_seconds,
                        )
                    elif not audio_path.exists():
                        logger.warning(
                            "Job %s has a voiceover artifact but the audio file is missing: %s",
                            state["job_id"],
                            audio_path,
                        )
                if span is not None:
                    span.update(
                        output={
                            "status": "ok",
                            "duration_seconds": artifact.duration_seconds,
                            "video_path": artifact.video_path,
                        }
                    )
                report(state, JobStatus.RENDERING_FINAL, artifact=artifact)
                return {
                    "artifact": artifact,
                    "voiceover": voiceover,
                    "status": JobStatus.RENDERING_FINAL,
                    "error": None,
                }
            except RenderError as exc:
                if span is not None:
                    span.update(level="ERROR", status_message=str(exc), output={"status": "error"})
                report(state, JobStatus.FAILED, str(exc))
                return {"error": str(exc), "status": JobStatus.FAILED}

    def wrap_motion(state: AnimationState) -> dict:
        artifact = state.get("artifact")
        plan = state.get("director_plan")
        request = state["request"]
        try:
            if (
                artifact is not None
                and motion_wrapper is not None
                and motion_wrapper.should_wrap(plan, request)
            ):
                artifact = motion_wrapper.wrap(
                    state["job_id"],
                    artifact,
                    plan,
                    narration=state.get("narration"),
                    voiceover=state.get("voiceover"),
                )
        except Exception as exc:
            logger.warning(
                "Motion wrap failed for job %s; keeping the science render: %s",
                state["job_id"],
                exc,
            )
        report(state, JobStatus.COMPLETED, artifact=artifact)
        return {
            "artifact": artifact,
            "status": JobStatus.COMPLETED,
            "error": None,
        }

    def fail(state: AnimationState) -> dict:
        error = state.get("error") or "Oscilon exhausted its retry budget"
        report(state, JobStatus.FAILED, error)
        return {"status": JobStatus.FAILED, "error": error}

    def route_start(state: AnimationState) -> str:
        if state["request"].enable_director:
            return "direct"
        logger.info(
            "Director agent is disabled for job %s; generating directly from the prompt",
            state["job_id"],
        )
        return "generate"

    def route_code_review(state: AnimationState) -> str:
        if state["code_review"].approved:
            return "render_preview"
        if (
            state.get("static_validation_passed", False)
            and state.get("code_review_attempts", 0)
            >= state["retry_policy"].max_code_review_attempts
        ):
            logger.warning(
                "Job %s reached the advisory code-review limit; "
                "proceeding to Docker execution because static validation passed",
                state["job_id"],
            )
            return "render_preview"
        if state.get("generation_attempts", 0) >= state["retry_policy"].max_generation_attempts:
            logger.error("Job %s exhausted code generation attempts", state["job_id"])
            return "fail"
        logger.info("Routing job %s back to code generation", state["job_id"])
        return "generate"

    def route_preview(state: AnimationState) -> str:
        if not state.get("error") and state.get("preview"):
            if state["request"].enable_visual_review:
                return "review_visuals"
            logger.info(
                "Visual review is disabled for job %s; proceeding to final render",
                state["job_id"],
            )
            return "narrate" if state["request"].enable_voiceover else "render_final"
        if (
            state.get("render_attempts", 0) >= state["retry_policy"].max_render_attempts
            or state.get("generation_attempts", 0) >= state["retry_policy"].max_generation_attempts
        ):
            logger.error("Job %s exhausted render or generation attempts", state["job_id"])
            return "fail"
        logger.info("Routing job %s back to generation after render failure", state["job_id"])
        return "generate"

    def route_after_final(state: AnimationState) -> str:
        if state.get("status") == JobStatus.FAILED:
            return "completed_fail"
        return "wrap_motion"

    def route_visual_review(state: AnimationState) -> str:
        verdict = state.get("visual_review")
        if verdict and verdict.approved:
            return "narrate" if state["request"].enable_voiceover else "render_final"
        if (
            state.get("visual_attempts", 0) >= state["retry_policy"].max_visual_attempts
            or state.get("generation_attempts", 0) >= state["retry_policy"].max_generation_attempts
        ):
            logger.error("Job %s exhausted visual or generation attempts", state["job_id"])
            return "fail"
        logger.info("Routing job %s back to generation after visual rejection", state["job_id"])
        return "generate"

    builder = StateGraph(AnimationState)
    builder.add_node("direct", direct)
    builder.add_node("narrate", narrate)
    builder.add_node("generate", generate)
    builder.add_node("review_code", review_code)
    builder.add_node("render_preview", render_preview)
    builder.add_node("review_visuals", review_visuals)
    builder.add_node("render_final", render_final)
    builder.add_node("wrap_motion", wrap_motion)
    builder.add_node("fail", fail)

    builder.add_conditional_edges(START, route_start)
    builder.add_edge("direct", "generate")
    builder.add_edge("generate", "review_code")
    builder.add_conditional_edges("review_code", route_code_review)
    builder.add_conditional_edges("render_preview", route_preview)
    builder.add_conditional_edges("review_visuals", route_visual_review)
    builder.add_edge("narrate", "render_final")
    builder.add_conditional_edges(
        "render_final",
        route_after_final,
        {"wrap_motion": "wrap_motion", "completed_fail": END},
    )
    builder.add_edge("wrap_motion", END)
    builder.add_edge("fail", END)
    return builder.compile(checkpointer=checkpointer)
