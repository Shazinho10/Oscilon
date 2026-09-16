from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "Oscilon"
    environment: Literal["development", "test", "production"] = "development"
    log_level: str = "INFO"

    openai_api_key: str | None = None
    google_api_key: str | None = None
    deepseek_api_key: str | None = None
    deepseek_base_url: str = "https://api.deepseek.com"
    code_gen_model: str = "deepseek-v4-pro"
    code_review_model: str = "gpt-4o-mini"
    video_review_model: str = "gpt-4o"
    director_model: str = "deepseek-v4-flash"
    script_narrator_model: str = "deepseek-v4-flash"
    elevenlabs_api_key: str | None = None
    elevenlabs_voice_id: str | None = None
    elevenlabs_model_id: str = "eleven_multilingual_v2"
    elevenlabs_stability: float = 0.42
    elevenlabs_similarity_boost: float = 0.78
    elevenlabs_style: float = 0.35
    elevenlabs_speed: float = 0.92
    elevenlabs_use_speaker_boost: bool = True

    langfuse_disabled: bool = False
    langfuse_public_key: str | None = None
    langfuse_secret_key: str | None = None
    langfuse_base_url: str = "https://cloud.langfuse.com"

    animations_dir: Path = Path("animations")
    docker_daemon_mount_path: str | None = None
    database_url: str = "postgresql+psycopg://oscilon:oscilon@localhost:5433/oscilon"
    # Deprecated SQLite path kept for one release for local artifact layout only.
    database_path: Path = Path("animations/oscilon.sqlite3")
    manim_image: str = "manimcommunity/manim:stable"
    renderer_math_image: str = "oscilon-renderer-math:latest"
    renderer_physics_image: str = "oscilon-renderer-physics:latest"
    renderer_chemistry_image: str = "oscilon-renderer-chemistry:latest"
    renderer_data_image: str = "oscilon-renderer-data:latest"
    renderer_motion_image: str = "oscilon-renderer-motion:latest"
    render_timeout_seconds: int = 600
    render_memory: str = "4g"
    render_cpus: float = 4.0
    preview_quality: str = "l"
    final_quality: str = "h"
    frame_sample_count: int = 12

    model_config = SettingsConfigDict(
        env_file=".env",
        env_prefix="OSCILON_",
        extra="ignore",
    )

    def prepare_directories(self) -> None:
        self.animations_dir.mkdir(parents=True, exist_ok=True)

    @property
    def psycopg_database_url(self) -> str:
        """Connection string for psycopg / LangGraph PostgresSaver."""
        url = self.database_url
        if url.startswith("postgresql+psycopg://"):
            return "postgresql://" + url.removeprefix("postgresql+psycopg://")
        if url.startswith("postgres+psycopg://"):
            return "postgresql://" + url.removeprefix("postgres+psycopg://")
        return url

    def renderer_image(self, profile: str) -> str:
        images = {
            "core": self.manim_image,
            "math": self.renderer_math_image,
            "physics": self.renderer_physics_image,
            "chemistry": self.renderer_chemistry_image,
            "data": self.renderer_data_image,
            "motion": self.renderer_motion_image,
        }
        try:
            return images[profile]
        except KeyError as exc:
            raise ValueError(f"Unknown renderer profile: {profile}") from exc


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    settings.prepare_directories()
    return settings
