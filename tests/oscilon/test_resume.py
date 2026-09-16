from oscilon.application.resume_service import (
    build_resume_state_update,
    expand_retry_policy,
    resolve_resume_as_node,
)
from oscilon.domain.schemas import (
    AnimationRequest,
    CodeReviewVerdict,
    GeneratedCode,
    JobStatus,
    Narration,
    RenderArtifact,
    RetryPolicy,
    VoiceoverArtifact,
)
from oscilon.domain.workflows.graph import build_graph


class CountingGenerator:
    def __init__(self):
        self.calls = 0

    def generate(self, state):
        self.calls += 1
        return {
            "generated_code": GeneratedCode(
                explanation="wave",
                imports="from manim import *",
                code="class Wave(Scene):\n    def construct(self):\n        self.wait(0.1)",
                scene_name="Wave",
            ),
            "generation_attempts": state.get("generation_attempts", 0) + 1,
            "status": JobStatus.GENERATING,
            "error": None,
        }


class FakeCodeReviewer:
    def review(self, state):
        return {
            "code_review": CodeReviewVerdict(approved=True, summary="ok"),
            "status": JobStatus.REVIEWING_CODE,
            "code_review_attempts": state.get("code_review_attempts", 0) + 1,
            "static_validation_passed": True,
            "feedback": [],
            "error": None,
        }


class FailOnceRenderer:
    def __init__(self):
        self.preview_calls = 0

    def render_preview(self, job_id, generated):
        self.preview_calls += 1
        if self.preview_calls == 1:
            from oscilon.application.execution_service import RenderError

            raise RenderError("boom preview")
        return RenderArtifact(
            video_path=f"/tmp/{job_id}-preview.mp4",
            scene_name=generated.scene_name,
            duration_seconds=1,
            width=854,
            height=480,
        )

    def deterministic_diagnostics(self, artifact, max_duration_seconds):
        return []

    def render_final(self, job_id, generated, quality):
        return RenderArtifact(
            video_path=f"/tmp/{job_id}-final.mp4",
            scene_name=generated.scene_name,
            duration_seconds=1,
            width=1920,
            height=1080,
        )


class FakeVisualReviewer:
    def review(self, state):
        return {
            "visual_review": {"approved": True, "score": 1.0, "summary": "ok", "issues": []},
            "visual_attempts": state.get("visual_attempts", 0) + 1,
            "status": JobStatus.REVIEWING_VISUALS,
        }


class FakeDirector:
    def direct(self, state):
        return {"script": state["request"].prompt, "status": JobStatus.GENERATING}


class FakeNarrator:
    def narrate(self, state):
        return {
            "narration": Narration(script="Narration."),
            "status": JobStatus.GENERATING,
        }


class FakeTTSAgent:
    def synthesize(self, state):
        return {
            "voiceover": VoiceoverArtifact(audio_path="/tmp/missing-voiceover.mp3"),
            "status": JobStatus.RENDERING_FINAL,
        }


def test_expand_retry_policy_bumps_budgets() -> None:
    expanded = expand_retry_policy(RetryPolicy(max_generation_attempts=2), bump=3)
    assert expanded.max_generation_attempts == 5


def test_resolve_resume_as_node_prefers_start_without_code() -> None:
    assert resolve_resume_as_node({"status": JobStatus.FAILED}) == "__start__"


def test_build_resume_state_update_clears_error() -> None:
    update = build_resume_state_update(
        {
            "retry_policy": RetryPolicy(max_generation_attempts=1),
            "feedback": [],
            "generated_code": GeneratedCode(
                explanation="x",
                code="class Wave(Scene):\n    def construct(self):\n        pass",
                scene_name="Wave",
            ),
            "static_validation_passed": True,
            "preview": None,
            "code_review": CodeReviewVerdict(approved=False, summary="no"),
        },
        previous_error="exhausted",
    )
    assert update["error"] is None
    assert update["code_review"].approved is True
    assert "Resuming after failure" in update["feedback"][0]


def test_graph_resume_continues_from_checkpoint(tmp_path) -> None:
    import sqlite3

    from langgraph.checkpoint.sqlite import SqliteSaver

    generator = CountingGenerator()
    renderer = FailOnceRenderer()
    connection = sqlite3.connect(tmp_path / "checkpoints.sqlite3", check_same_thread=False)
    checkpointer = SqliteSaver(connection)
    graph = build_graph(
        generator,
        FakeCodeReviewer(),
        renderer,
        FakeVisualReviewer(),
        director=FakeDirector(),
        narrator=FakeNarrator(),
        tts_agent=FakeTTSAgent(),
        checkpointer=checkpointer,
        settings=None,
    )

    # Force failure by exhausting render/generation quickly via tiny budgets in state
    # First run: preview fails once then routes back to generate; with max_render=1 and
    # max_generation=1 after first generate, second loop fails.
    job_id = "resumejob1"
    config = {"configurable": {"thread_id": job_id}}
    initial = {
        "job_id": job_id,
        "chat_id": "chatforme",
        "tenant_id": "local",
        "request": AnimationRequest(
            prompt="Animate a sine wave moving from left to right.",
            enable_visual_review=False,
        ),
        "messages": [],
        "generation_attempts": 0,
        "code_review_attempts": 0,
        "render_attempts": 0,
        "visual_attempts": 0,
        "static_validation_passed": False,
        "retry_policy": RetryPolicy(
            max_generation_attempts=1,
            max_render_attempts=1,
            max_code_review_attempts=1,
        ),
        "feedback": [],
        "error": None,
    }
    result = graph.invoke(initial, config=config)
    assert result["status"] == JobStatus.FAILED
    assert generator.calls == 1
    assert renderer.preview_calls == 1

    values = dict(graph.get_state(config).values)
    as_node = resolve_resume_as_node(values)
    update = build_resume_state_update(values, previous_error=result.get("error"))
    graph.update_state(config, update, as_node=as_node)
    resumed = graph.invoke(None, config=config)

    assert resumed["status"] == JobStatus.COMPLETED
    assert generator.calls >= 2
    assert renderer.preview_calls >= 2
    assert resumed.get("artifact") is not None
