import os

import pytest

from oscilon.application.execution_service import DockerExecutionService
from oscilon.application.render_service import RenderService
from oscilon.domain.schemas import GeneratedCode
from shared.config import Settings
from shared.storage.local_storage import LocalStorageService


@pytest.mark.skipif(
    os.getenv("OSCILON_RUN_RENDER_SMOKE") != "1",
    reason="Set OSCILON_RUN_RENDER_SMOKE=1 to run Docker/Manim integration test",
)
def test_minimal_scene_renders_in_docker(tmp_path) -> None:
    settings = Settings(
        environment="test",
        animations_dir=tmp_path / "animations",
        database_path=tmp_path / "jobs.sqlite3",
        preview_quality="l",
        frame_sample_count=3,
    )
    storage = LocalStorageService(settings)
    renderer = RenderService(DockerExecutionService(storage, settings), settings)
    generated = GeneratedCode(
        explanation="Minimal smoke-test scene",
        imports="from manim import *",
        code=(
            "class SmokeScene(Scene):\n"
            "    def construct(self):\n"
            "        self.play(Create(Circle()), run_time=0.2)\n"
            "        self.wait(0.1)"
        ),
        scene_name="SmokeScene",
    )

    artifact = renderer.render_preview("smoke123", generated)

    assert artifact.exists()
    assert artifact.duration_seconds > 0
    assert len(artifact.frame_paths) >= 2
