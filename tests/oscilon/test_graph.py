from oscilon.domain.agents.code_generator.prompt import SYSTEM_PROMPT
from oscilon.domain.agents.script_narrator.agent import ScriptNarrator
from oscilon.domain.schemas import (
    AnimationRequest,
    CodeReviewVerdict,
    GeneratedCode,
    JobStatus,
    Narration,
    RenderArtifact,
    RetryPolicy,
    VisualReviewVerdict,
    VoiceoverArtifact,
)
from oscilon.domain.workflows.graph import build_graph


class FakeDirector:
    def direct(self, state):
        return {"script": state["request"].prompt, "status": JobStatus.GENERATING}


class FakeNarrator:
    def narrate(self, state):
        assert state["preview"].duration_seconds == 1
        return {
            "narration": Narration(script="A one-second narration."),
            "status": JobStatus.GENERATING,
            "error": None,
        }


class FakeTTSAgent:
    def __init__(self):
        self.calls = 0

    def synthesize(self, state):
        self.calls += 1
        assert state["narration"].script == "A one-second narration."
        return {
            "voiceover": VoiceoverArtifact(audio_path="/tmp/missing-voiceover.mp3"),
            "status": JobStatus.RENDERING_FINAL,
            "error": None,
        }


def build_test_graph(generator, reviewer, renderer, visual_reviewer, *, tts_agent=None):
    return build_graph(
        generator,
        reviewer,
        renderer,
        visual_reviewer,
        director=FakeDirector(),
        narrator=FakeNarrator(),
        tts_agent=tts_agent or FakeTTSAgent(),
    )


class FakeGenerator:
    def generate(self, state):
        return {
            "generated_code": GeneratedCode(
                explanation="A clear wave scene",
                imports="from manim import *",
                code="class Wave(Scene):\n    def construct(self):\n        self.wait(0.1)",
                scene_name="Wave",
            ),
            "generation_attempts": state.get("generation_attempts", 0) + 1,
            "status": JobStatus.GENERATING,
            "error": None,
        }


class FakeCodeReviewer:
    def __init__(self, approved=True, static_passed=True):
        self.approved = approved
        self.static_passed = static_passed

    def review(self, state):
        return {
            "code_review": CodeReviewVerdict(
                approved=self.approved,
                summary="ok" if self.approved else "revise",
            ),
            "status": JobStatus.REVIEWING_CODE,
            "code_review_attempts": state.get("code_review_attempts", 0) + 1,
            "static_validation_passed": self.static_passed,
        }


class FakeRenderer:
    def render_preview(self, job_id, generated):
        return RenderArtifact(
            video_path=f"/tmp/{job_id}-preview.mp4",
            scene_name=generated.scene_name,
            duration_seconds=1,
            width=854,
            height=480,
            frame_paths=["/tmp/a.jpg", "/tmp/b.jpg"],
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
            "visual_review": VisualReviewVerdict(
                approved=True,
                score=0.95,
                summary="clear",
            ),
            "visual_attempts": state.get("visual_attempts", 0) + 1,
            "status": JobStatus.REVIEWING_VISUALS,
        }


def initial_state(
    max_generations=3,
    enable_visual_review=False,
    enable_voiceover=False,
    enable_director=False,
):
    return {
        "job_id": "abc123",
        "request": AnimationRequest(
            prompt="Animate a sine wave moving from left to right.",
            enable_director=enable_director,
            enable_visual_review=enable_visual_review,
            enable_voiceover=enable_voiceover,
        ),
        "messages": [],
        "generation_attempts": 0,
        "code_review_attempts": 0,
        "render_attempts": 0,
        "visual_attempts": 0,
        "static_validation_passed": False,
        "retry_policy": RetryPolicy(max_generation_attempts=max_generations),
        "feedback": [],
        "error": None,
    }


class FakeNarratorChain:
    def invoke(self, payload, config=None):
        assert payload["script"] == "Animate a sine wave moving from left to right."
        assert payload["target_duration_seconds"] == 90
        return Narration(script="<speak>Hello <break time='500ms'/> world.</speak>")


def test_code_generation_prompt_rejects_legacy_manim_api() -> None:
    assert "fix_in_frame" in SYSTEM_PROMPT.lower()
    assert "do not use" in SYSTEM_PROMPT.lower()


def test_script_narrator_returns_graph_compatible_state() -> None:
    narrator = ScriptNarrator.__new__(ScriptNarrator)
    narrator.settings = type(
        "Settings",
        (),
        {
            "script_narrator_model": "deepseek-v4-flash",
            "environment": "test",
            "code_gen_model": "deepseek-v4-pro",
            "code_review_model": "deepseek-v4-flash",
            "video_review_model": "gpt-4o",
            "langfuse_disabled": True,
        },
    )()
    narrator.model_name = "deepseek-v4-flash"
    narrator.chain = FakeNarratorChain()

    result = narrator.narrate(
        {
            "job_id": "job-1",
            "request": AnimationRequest(
                prompt="Animate a sine wave moving from left to right.",
            ),
        }
    )

    assert result["narration"].script == "<speak>Hello <break time='500ms'/> world.</speak>"
    assert result["status"] == JobStatus.GENERATING
    assert result["error"] is None


def test_graph_completes_happy_path() -> None:
    tts_agent = FakeTTSAgent()
    graph = build_test_graph(
        FakeGenerator(),
        FakeCodeReviewer(),
        FakeRenderer(),
        FakeVisualReviewer(),
        tts_agent=tts_agent,
    )

    result = graph.invoke(initial_state())

    assert result["status"] == JobStatus.COMPLETED
    assert result["artifact"].width == 1920
    assert result["generation_attempts"] == 1
    assert result["visual_attempts"] == 0
    assert result["voiceover"] is None
    assert tts_agent.calls == 0


def test_graph_generates_voiceover_when_enabled() -> None:
    tts_agent = FakeTTSAgent()
    graph = build_test_graph(
        FakeGenerator(),
        FakeCodeReviewer(),
        FakeRenderer(),
        FakeVisualReviewer(),
        tts_agent=tts_agent,
    )

    result = graph.invoke(initial_state(enable_voiceover=True))

    assert result["status"] == JobStatus.COMPLETED
    assert result["voiceover"].audio_path == "/tmp/missing-voiceover.mp3"
    assert tts_agent.calls == 1


def test_graph_runs_visual_review_when_enabled() -> None:
    graph = build_test_graph(
        FakeGenerator(),
        FakeCodeReviewer(),
        FakeRenderer(),
        FakeVisualReviewer(),
    )

    result = graph.invoke(initial_state(enable_visual_review=True))

    assert result["status"] == JobStatus.COMPLETED
    assert result["visual_attempts"] == 1


def test_graph_runs_director_when_explicitly_enabled() -> None:
    graph = build_test_graph(
        FakeGenerator(),
        FakeCodeReviewer(),
        FakeRenderer(),
        FakeVisualReviewer(),
    )

    result = graph.invoke(initial_state(enable_director=True))

    assert result["status"] == JobStatus.COMPLETED
    assert result["script"] == "Animate a sine wave moving from left to right."


def test_graph_skips_director_by_default() -> None:
    class ExplodingDirector:
        def direct(self, state):
            raise AssertionError("director should not run unless explicitly enabled")

    graph = build_graph(
        FakeGenerator(),
        FakeCodeReviewer(),
        FakeRenderer(),
        FakeVisualReviewer(),
        director=ExplodingDirector(),
        narrator=FakeNarrator(),
        tts_agent=FakeTTSAgent(),
    )

    result = graph.invoke(initial_state())

    assert result["status"] == JobStatus.COMPLETED
    assert result.get("script") is None


def test_graph_stops_after_generation_budget() -> None:
    graph = build_test_graph(
        FakeGenerator(),
        FakeCodeReviewer(approved=False, static_passed=False),
        FakeRenderer(),
        FakeVisualReviewer(),
    )

    result = graph.invoke(initial_state(max_generations=2))

    assert result["status"] == JobStatus.FAILED
    assert result["generation_attempts"] == 2


def test_statically_safe_code_executes_after_advisory_review_limit() -> None:
    graph = build_test_graph(
        FakeGenerator(),
        FakeCodeReviewer(approved=False, static_passed=True),
        FakeRenderer(),
        FakeVisualReviewer(),
    )

    result = graph.invoke(initial_state())

    assert result["status"] == JobStatus.COMPLETED
    assert result["generation_attempts"] == 2
