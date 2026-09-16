import subprocess
from dataclasses import dataclass
from pathlib import Path

from shared.config import Settings, get_settings
from shared.storage.local_storage import LocalStorageService


class RenderError(RuntimeError):
    pass


@dataclass(frozen=True)
class ExecutionResult:
    output_directory: Path
    stdout: str
    stderr: str


class DockerExecutionService:
    def __init__(
        self,
        storage: LocalStorageService,
        settings: Settings | None = None,
    ) -> None:
        self.storage = storage
        self.settings = settings or get_settings()

    def render(
        self,
        job_id: str,
        source: str,
        scene_name: str,
        quality: str,
        stage: str,
        render_profile: str = "core",
    ) -> ExecutionResult:
        source_path = self.storage.source_path(job_id)
        source_path.write_text(source, encoding="utf-8")
        output_directory = self.storage.render_directory(job_id, stage)

        renderer_image = self.settings.renderer_image(render_profile)

        container_src_dir = source_path.parent.resolve()
        container_out_dir = output_directory.resolve()

        host_src_dir = str(container_src_dir)
        host_out_dir = str(container_out_dir)

        if self.settings.docker_daemon_mount_path:
            try:
                rel_src = container_src_dir.relative_to(self.settings.animations_dir.resolve())
                host_src_dir = str(Path(self.settings.docker_daemon_mount_path) / rel_src)

                rel_out = container_out_dir.relative_to(self.settings.animations_dir.resolve())
                host_out_dir = str(Path(self.settings.docker_daemon_mount_path) / rel_out)
            except ValueError:
                pass

        command = [
            "docker",
            "run",
            "--rm",
            "--user",
            "root",
            "--network",
            "none",
            "--read-only",
            "--cap-drop",
            "ALL",
            "--security-opt",
            "no-new-privileges",
            "--pids-limit",
            "256",
            "--memory",
            self.settings.render_memory,
            "--cpus",
            str(self.settings.render_cpus),
            "--tmpfs",
            "/tmp:rw,noexec,nosuid,size=512m",
            "--mount",
            f"type=bind,src={host_src_dir},dst=/input,readonly",
            "--mount",
            f"type=bind,src={host_out_dir},dst=/output",
            renderer_image,
            "manim",
            f"-q{quality}",
            "--disable_caching",
            "--media_dir",
            "/output",
            "/input/scene.py",
            scene_name,
        ]
        try:
            completed = subprocess.run(
                command,
                capture_output=True,
                text=True,
                timeout=self.settings.render_timeout_seconds,
                check=False,
            )
        except FileNotFoundError as exc:
            raise RenderError("Docker is required but was not found") from exc
        except subprocess.TimeoutExpired as exc:
            raise RenderError(
                f"Manim render exceeded {self.settings.render_timeout_seconds} seconds"
            ) from exc

        if completed.returncode != 0:
            detail = (completed.stderr or completed.stdout)[-4_000:]
            raise RenderError(f"Manim render failed: {detail}")
        return ExecutionResult(output_directory, completed.stdout, completed.stderr)

    def _host_bind(self, path: Path) -> str:
        resolved = path.resolve()
        if self.settings.docker_daemon_mount_path:
            try:
                rel = resolved.relative_to(self.settings.animations_dir.resolve())
                return str(Path(self.settings.docker_daemon_mount_path) / rel)
            except ValueError:
                pass
        return str(resolved)

    def render_motion(self, job_id: str) -> ExecutionResult:
        input_directory = self.storage.motion_input_directory(job_id)
        output_directory = self.storage.motion_output_directory(job_id)
        renderer_image = self.settings.renderer_image("motion")
        host_in = self._host_bind(input_directory)
        host_out = self._host_bind(output_directory)
        command = [
            "docker",
            "run",
            "--rm",
            "--user",
            "root",
            "--network",
            "none",
            "--cap-drop",
            "ALL",
            "--security-opt",
            "no-new-privileges",
            "--pids-limit",
            "256",
            "--memory",
            self.settings.render_memory,
            "--cpus",
            str(self.settings.render_cpus),
            "--shm-size",
            "1g",
            "--tmpfs",
            "/tmp:rw,nosuid,size=1g",
            "--tmpfs",
            "/home:rw,nosuid,size=64m",
            "-e",
            "HOME=/tmp",
            "--mount",
            f"type=bind,src={host_in},dst=/input,readonly",
            "--mount",
            f"type=bind,src={host_out},dst=/output",
            renderer_image,
        ]
        try:
            completed = subprocess.run(
                command,
                capture_output=True,
                text=True,
                timeout=self.settings.render_timeout_seconds,
                check=False,
            )
        except FileNotFoundError as exc:
            raise RenderError("Docker is required but was not found") from exc
        except subprocess.TimeoutExpired as exc:
            raise RenderError(
                f"Motion render exceeded {self.settings.render_timeout_seconds} seconds"
            ) from exc
        if completed.returncode != 0:
            detail = (completed.stderr or completed.stdout)[-4_000:]
            raise RenderError(f"Motion wrap failed: {detail}")
        return ExecutionResult(output_directory, completed.stdout, completed.stderr)
