from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

from oscilon.application.execution_service import DockerExecutionService, RenderError
from oscilon.domain.schemas import (
    AnimationRequest,
    DirectorPlan,
    MotionDosage,
    Narration,
    RenderArtifact,
    VoiceoverArtifact,
)
from oscilon.domain.timeline import build_wrapper_props, clamp_plan_for_v1, should_wrap_plan
from shared.config import Settings, get_settings
from shared.logging import get_logger
from shared.storage.local_storage import LocalStorageService

logger = get_logger(__name__)


class NoOpMotionWrapper:
    """Identity wrapper used in unit tests that must not spawn Docker."""

    def should_wrap(self, plan: DirectorPlan | None, request: AnimationRequest) -> bool:
        return False

    def wrap(
        self,
        job_id: str,
        artifact: RenderArtifact,
        plan: DirectorPlan | None,
        *,
        narration: Narration | None = None,
        voiceover: VoiceoverArtifact | None = None,
    ) -> RenderArtifact:
        return artifact


class MotionWrapService:
    def __init__(
        self,
        executor: DockerExecutionService,
        storage: LocalStorageService,
        settings: Settings | None = None,
    ) -> None:
        self.executor = executor
        self.storage = storage
        self.settings = settings or get_settings()

    def should_wrap(self, plan: DirectorPlan | None, request: AnimationRequest) -> bool:
        return should_wrap_plan(plan, voiceover=request.enable_voiceover)

    def wrap(
        self,
        job_id: str,
        artifact: RenderArtifact,
        plan: DirectorPlan | None,
        *,
        narration: Narration | None = None,
        voiceover: VoiceoverArtifact | None = None,
    ) -> RenderArtifact:
        if plan is None:
            plan = DirectorPlan(
                title="Oscilon",
                script="",
                dosage=MotionDosage.WRAPPER,
            )
        plan = clamp_plan_for_v1(plan, voiceover=bool(voiceover and voiceover.audio_path))
        science = Path(artifact.video_path)
        if not science.is_file():
            raise RenderError("Motion wrap is missing the science MP4")

        input_directory = self.storage.motion_input_directory(job_id)
        staged = input_directory / "science.mp4"
        shutil.copy2(science, staged)
        caption = None
        if narration is not None and narration.script:
            caption = narration.script
        props = build_wrapper_props(
            plan,
            science_path="/input/science.mp4",
            science_duration_seconds=artifact.duration_seconds,
            caption_script=caption,
        )
        (input_directory / "props.json").write_text(
            json.dumps(props),
            encoding="utf-8",
        )
        execution = self.executor.render_motion(job_id)
        videos = sorted(
            execution.output_directory.rglob("*.mp4"),
            key=lambda path: path.stat().st_mtime,
            reverse=True,
        )
        if not videos:
            raise RenderError("Motion wrap completed without producing an MP4")
        wrapped = videos[0].resolve()
        if voiceover and voiceover.audio_path and Path(voiceover.audio_path).is_file():
            with_audio = wrapped.with_name(f"{wrapped.stem}_with_audio.mp4")
            wrapped = Path(self._mux_audio(str(wrapped), voiceover.audio_path, str(with_audio)))
        elif self._has_audio(science):
            with_audio = wrapped.with_name(f"{wrapped.stem}_with_audio.mp4")
            wrapped = Path(self._mux_audio(str(wrapped), str(science), str(with_audio)))

        return artifact.model_copy(
            update={
                "video_path": str(wrapped),
                "duration_seconds": props["titleDurationSeconds"]
                + artifact.duration_seconds
                + props["endCardDurationSeconds"],
                "stdout": (artifact.stdout + "\n" + execution.stdout)[-4_000:],
                "stderr": (artifact.stderr + "\n" + execution.stderr)[-4_000:],
            }
        )

    def _has_audio(self, media_path: Path) -> bool:
        command = [
            "ffprobe",
            "-v",
            "error",
            "-select_streams",
            "a",
            "-show_entries",
            "stream=index",
            "-of",
            "csv=p=0",
            str(media_path),
        ]
        completed = subprocess.run(command, capture_output=True, text=True, check=False)
        return completed.returncode == 0 and bool(completed.stdout.strip())

    def _mux_audio(self, video_path: str, audio_source: str, output_path: str) -> str:
        command = [
            "ffmpeg",
            "-y",
            "-i",
            video_path,
            "-i",
            audio_source,
            "-map",
            "0:v:0",
            "-map",
            "1:a:0?",
            "-c:v",
            "copy",
            "-c:a",
            "aac",
            "-shortest",
            output_path,
        ]
        completed = subprocess.run(command, capture_output=True, text=True, check=False)
        if completed.returncode != 0 or not Path(output_path).is_file():
            logger.warning("Could not copy audio onto wrapped video; using silent wrap")
            return video_path
        return output_path
