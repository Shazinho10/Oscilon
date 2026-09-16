from langchain_core.messages import AIMessage

from oscilon.domain.agents.structured import coerce_code_review_verdict, coerce_generated_code
from oscilon.domain.schemas import CodeReviewVerdict, GeneratedCode, RenderProfile


def test_coerce_generated_code_fills_missing_fields_from_scene_class() -> None:
    result = coerce_generated_code(
        {
            "imports": "from manim import *",
            "code": "class WaveScene(Scene):\n    def construct(self):\n        self.wait(0.1)\n",
        }
    )

    assert isinstance(result, GeneratedCode)
    assert result.scene_name == "WaveScene"
    assert "WaveScene" in result.explanation
    assert result.render_profile == RenderProfile.CORE


def test_coerce_generated_code_accepts_include_raw_payload() -> None:
    result = coerce_generated_code(
        {
            "raw": AIMessage(
                content=(
                    '{"imports":"from manim import *",'
                    '"code":"class Demo(Scene):\\n'
                    "    def construct(self):\\n"
                    '        self.wait(0.1)\\n",'
                    '"scene_name":"Demo",'
                    '"render_profile":"math",'
                    '"explanation":"Demo scene"}'
                )
            ),
            "parsed": None,
            "parsing_error": ValueError("incomplete"),
        }
    )

    assert result.scene_name == "Demo"
    assert result.render_profile == RenderProfile.MATH


def test_coerce_code_review_verdict_normalizes_partial_payload() -> None:
    verdict = coerce_code_review_verdict(
        {
            "approved": False,
            "issues": [{"message": "Fix undefined name foo"}],
        }
    )

    assert isinstance(verdict, CodeReviewVerdict)
    assert verdict.approved is False
    assert verdict.summary == "Rejected"
    assert verdict.issues[0].severity == "error"
    assert "foo" in verdict.issues[0].message
