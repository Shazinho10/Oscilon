from pathlib import Path

from shared.config import Settings, get_settings


class LocalStorageService:
    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self.root = self.settings.animations_dir.resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def job_directory(self, job_id: str) -> Path:
        if not job_id.isalnum():
            raise ValueError("Job IDs must be alphanumeric")
        path = (self.root / job_id).resolve()
        if self.root not in path.parents:
            raise ValueError("Invalid job path")
        path.mkdir(parents=True, exist_ok=True)
        return path

    def source_path(self, job_id: str) -> Path:
        directory = self.job_directory(job_id) / "source"
        directory.mkdir(exist_ok=True)
        return directory / "scene.py"

    def render_directory(self, job_id: str, stage: str) -> Path:
        if stage not in {"preview", "final"}:
            raise ValueError("Unknown render stage")
        directory = self.job_directory(job_id) / stage
        directory.mkdir(exist_ok=True)
        return directory

    def motion_input_directory(self, job_id: str) -> Path:
        directory = self.job_directory(job_id) / "motion" / "input"
        directory.mkdir(parents=True, exist_ok=True)
        return directory

    def motion_output_directory(self, job_id: str) -> Path:
        directory = self.job_directory(job_id) / "motion" / "output"
        directory.mkdir(parents=True, exist_ok=True)
        return directory
