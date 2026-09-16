from pathlib import Path

from oscilon.application.tts_service import ElevenLabsTTSService
from oscilon.domain.agents.state import AnimationState
from oscilon.domain.schemas import JobStatus, Narration
from shared.config import Settings, get_settings
from shared.logging import get_logger

logger = get_logger(__name__)


class ElevenLabsTTSAgent:
    def __init__(
        self,
        service: ElevenLabsTTSService | None = None,
        settings: Settings | None = None,
    ):
        self.settings = settings or get_settings()
        self.service = service or ElevenLabsTTSService(self.settings)

    def synthesize(self, state: AnimationState) -> dict:
        narration = state.get("narration")
        if not narration:
            raise ValueError("Narration is required before TTS synthesis")

        audio_dir = Path(self.settings.animations_dir) / state["job_id"] / "audio"
        audio_dir.mkdir(parents=True, exist_ok=True)
        audio_path = audio_dir / "voiceover.mp3"

        artifact = self.service.synthesize(Narration.model_validate(narration), audio_path)
        logger.info(
            "Generated ElevenLabs voiceover for job %s at %s",
            state["job_id"],
            artifact.audio_path,
        )
        return {
            "voiceover": artifact,
            "status": JobStatus.RENDERING_FINAL,
            "error": None,
        }
