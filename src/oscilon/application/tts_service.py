from __future__ import annotations

import json
import subprocess
from pathlib import Path

import requests

from oscilon.domain.schemas import Narration, VoiceoverArtifact
from shared.config import Settings, get_settings


class ElevenLabsTTSService:
    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()

    def synthesize(self, narration: Narration, output_path: Path) -> VoiceoverArtifact:
        if not self.settings.elevenlabs_api_key:
            raise RuntimeError("OSCILON_ELEVENLABS_API_KEY is required for TTS generation")
        if not self.settings.elevenlabs_voice_id:
            raise RuntimeError("OSCILON_ELEVENLABS_VOICE_ID is required for TTS generation")

        output_path.parent.mkdir(parents=True, exist_ok=True)
        url = f"https://api.elevenlabs.io/v1/text-to-speech/{self.settings.elevenlabs_voice_id}"
        headers = {
            "Accept": "audio/mpeg",
            "Content-Type": "application/json",
            "xi-api-key": self.settings.elevenlabs_api_key,
        }
        payload = {
            "text": narration.script,
            "model_id": self.settings.elevenlabs_model_id,
            "voice_settings": {
                "stability": self.settings.elevenlabs_stability,
                "similarity_boost": self.settings.elevenlabs_similarity_boost,
                "style": self.settings.elevenlabs_style,
                "speed": self.settings.elevenlabs_speed,
                "use_speaker_boost": self.settings.elevenlabs_use_speaker_boost,
            },
        }

        response = requests.post(url, headers=headers, json=payload, timeout=120)
        if response.status_code != 200:
            detail = response.text[:500]
            raise RuntimeError(f"ElevenLabs TTS failed: {detail}")

        output_path.write_bytes(response.content)
        return VoiceoverArtifact(
            audio_path=str(output_path.resolve()),
            voice_id=self.settings.elevenlabs_voice_id,
            model_id=self.settings.elevenlabs_model_id,
            duration_seconds=self._probe_duration(output_path),
        )

    def _probe_duration(self, media_path: Path) -> float:
        command = [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "json",
            str(media_path),
        ]
        completed = subprocess.run(command, capture_output=True, text=True, check=False)
        if completed.returncode != 0:
            raise RuntimeError(
                f"FFprobe failed for {media_path}: {completed.stderr or completed.stdout}"
            )
        try:
            return float(json.loads(completed.stdout)["format"]["duration"])
        except (KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
            raise RuntimeError(f"FFprobe returned no duration for {media_path}") from exc

    def merge_with_video(self, video_path: str, audio_path: str, output_path: str) -> str:
        input_video = Path(video_path)
        input_audio = Path(audio_path)
        output = Path(output_path)
        output.parent.mkdir(parents=True, exist_ok=True)

        video_duration = self._probe_duration(input_video)
        audio_duration = self._probe_duration(input_audio)
        target_duration = max(video_duration, audio_duration)

        command = [
            "ffmpeg",
            "-y",
            "-i",
            str(input_video),
            "-i",
            str(input_audio),
        ]

        if audio_duration > video_duration:
            padding = audio_duration - video_duration
            command.extend(
                [
                    "-filter_complex",
                    f"[0:v]tpad=stop_mode=clone:stop_duration={padding:.3f}[v]",
                    "-map",
                    "[v]",
                    "-map",
                    "1:a:0",
                    "-c:v",
                    "libx264",
                    "-crf",
                    "18",
                ]
            )
        else:
            command.extend(
                [
                    "-filter_complex",
                    f"[1:a]apad=pad_dur={video_duration - audio_duration:.3f}[a]",
                    "-map",
                    "0:v:0",
                    "-map",
                    "[a]",
                    "-c:v",
                    "copy",
                ]
            )

        command.extend(
            [
                "-c:a",
                "aac",
                "-t",
                f"{target_duration:.3f}",
                "-movflags",
                "+faststart",
                str(output),
            ]
        )

        completed = subprocess.run(command, capture_output=True, text=True, check=False)
        if completed.returncode != 0:
            raise RuntimeError(f"FFmpeg merge failed: {completed.stderr or completed.stdout}")
        return str(output.resolve())
