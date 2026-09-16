from oscilon.domain.agents.code_reviewer.agent import static_review
from oscilon.domain.schemas import RenderProfile


def test_static_review_accepts_single_scene() -> None:
    source = """
from manim import *

class WaveScene(Scene):
    def construct(self):
        self.play(Create(Circle()))
"""
    assert static_review(source) == []


def test_static_review_rejects_unsafe_code() -> None:
    source = """
from manim import *
import os

class WaveScene(Scene):
    def construct(self):
        os.system("whoami")
        open("/etc/passwd")
"""
    messages = [issue.message for issue in static_review(source)]
    assert any("Import 'os'" in message for message in messages)
    assert any("Calls through 'os'" in message for message in messages)
    assert any("Call to 'open'" in message for message in messages)


def test_static_review_requires_a_scene() -> None:
    issues = static_review("from manim import *\nx = 1")
    assert any("at least one" in issue.message for issue in issues)


def test_static_review_allows_helpers_but_requires_declared_scene() -> None:
    source = """
from manim import *

class HelperScene(Scene):
    pass

class MainScene(Scene):
    def construct(self):
        self.wait()
"""
    assert static_review(source, scene_name="MainScene") == []
    issues = static_review(source, scene_name="MissingScene")
    assert any("MissingScene" in issue.message for issue in issues)


def test_static_review_enforces_renderer_profile_imports() -> None:
    source = """
from manim import *
import sympy

class EquationScene(Scene):
    def construct(self):
        self.wait()
"""
    core_issues = static_review(source, RenderProfile.CORE)
    math_issues = static_review(source, RenderProfile.MATH)

    assert any("'core' renderer profile" in issue.message for issue in core_issues)
    assert math_issues == []


def test_static_review_rejects_starred_points_for_fixed_arity_paths() -> None:
    source = """
from manim import *

class PathScene(Scene):
    def construct(self):
        points = [[0, 0, 0], [1, 1, 0], [2, 0, 0]]
        self.add(Line(*points))
"""
    issues = static_review(source)

    assert any("fixed arity" in issue.message for issue in issues)
