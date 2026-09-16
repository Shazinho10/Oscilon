import json
import subprocess
from pathlib import Path

from oscilon.application.execution_service import DockerExecutionService, RenderError
from oscilon.domain.schemas import GeneratedCode, RenderArtifact
from shared.config import Settings, get_settings


class RenderService:
    def __init__(
        self,
        executor: DockerExecutionService,
        settings: Settings | None = None,
    ) -> None:
        self.executor = executor
        self.settings = settings or get_settings()

    def render_preview(self, job_id: str, generated: GeneratedCode) -> RenderArtifact:
        return self._render(job_id, generated, self.settings.preview_quality, "preview", True)

    def render_final(
        self,
        job_id: str,
        generated: GeneratedCode,
        quality: str,
    ) -> RenderArtifact:
        return self._render(job_id, generated, quality, "final", False)

    def _render(
        self,
        job_id: str,
        generated: GeneratedCode,
        quality: str,
        stage: str,
        extract_samples: bool,
    ) -> RenderArtifact:
        execution = self.executor.render(
            job_id,
            generated.source,
            generated.scene_name,
            quality,
            stage,
            generated.render_profile.value,
        )
        videos = sorted(
            execution.output_directory.rglob("*.mp4"),
            key=lambda path: path.stat().st_mtime,
            reverse=True,
        )
        if not videos:
            raise RenderError("Manim completed without producing an MP4")
        video = videos[0].resolve()
        metadata = self._probe(video)
        frames = self._extract_frames(video, execution.output_directory) if extract_samples else []
        return RenderArtifact(
            video_path=str(video),
            scene_name=generated.scene_name,
            duration_seconds=metadata["duration"],
            width=metadata["width"],
            height=metadata["height"],
            frame_paths=[str(path) for path in frames],
            stdout=execution.stdout[-4_000:],
            stderr=execution.stderr[-4_000:],
        )

    def _probe(self, video: Path) -> dict[str, float | int]:
        command = [
            "ffprobe",
            "-v",
            "error",
            "-select_streams",
            "v:0",
            "-show_entries",
            "stream=width,height:format=duration",
            "-of",
            "json",
            str(video),
        ]
        try:
            completed = subprocess.run(command, capture_output=True, text=True, check=True)
        except (FileNotFoundError, subprocess.CalledProcessError) as exc:
            raise RenderError("ffprobe could not inspect the rendered video") from exc
        payload = json.loads(completed.stdout)
        stream = payload["streams"][0]
        return {
            "width": int(stream["width"]),
            "height": int(stream["height"]),
            "duration": float(payload["format"]["duration"]),
        }

    def _extract_frames(self, video: Path, output_directory: Path) -> list[Path]:
        frame_directory = output_directory / "review_frames"
        frame_directory.mkdir(exist_ok=True)
        for old_frame in frame_directory.glob("*.jpg"):
            old_frame.unlink()
        count = max(2, self.settings.frame_sample_count)
        duration = self._probe(video)["duration"]
        fps = max((count - 1) / max(float(duration), 0.1), 0.1)
        output_pattern = frame_directory / "frame_%03d.jpg"
        command = [
            "ffmpeg",
            "-v",
            "error",
            "-i",
            str(video),
            "-vf",
            f"fps={fps}",
            "-frames:v",
            str(count),
            "-q:v",
            "2",
            str(output_pattern),
        ]
        try:
            subprocess.run(command, capture_output=True, text=True, check=True)
        except (FileNotFoundError, subprocess.CalledProcessError) as exc:
            raise RenderError("ffmpeg could not extract review frames") from exc
        return sorted(frame_directory.glob("*.jpg"))

    def deterministic_diagnostics(
        self,
        artifact: RenderArtifact,
        max_duration_seconds: int,
    ) -> list[str]:
        issues: list[str] = []
        if artifact.duration_seconds <= 0:
            issues.append("Rendered video has no measurable duration.")
        if artifact.duration_seconds > max_duration_seconds:
            issues.append(
                f"Video duration {artifact.duration_seconds:.1f}s exceeds "
                f"the {max_duration_seconds}s limit."
            )
        if artifact.width < 640 or artifact.height < 360:
            issues.append(
                f"Preview resolution is unusually low: {artifact.width}x{artifact.height}."
            )
        if len(artifact.frame_paths) < 2:
            issues.append("Too few review frames were extracted to evaluate continuity.")
        return issues
