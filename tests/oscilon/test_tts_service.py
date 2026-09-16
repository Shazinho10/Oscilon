import json
from types import SimpleNamespace

from oscilon.application.tts_service import ElevenLabsTTSService
from oscilon.domain.schemas import Narration
from shared.config import Settings


def _run_merge(monkeypatch, tmp_path, *, video_duration: float, audio_duration: float):
    commands = []
    probe_durations = iter([video_duration, audio_duration])

    def fake_run(command, **kwargs):
        commands.append(command)
        if command[0] == "ffprobe":
            duration = next(probe_durations)
            return SimpleNamespace(
                returncode=0,
                stdout=json.dumps({"format": {"duration": str(duration)}}),
                stderr="",
            )
        return SimpleNamespace(returncode=0, stdout="", stderr="")

    monkeypatch.setattr("oscilon.application.tts_service.subprocess.run", fake_run)
    service = ElevenLabsTTSService(Settings())
    result = service.merge_with_video(
        str(tmp_path / "video.mp4"),
        str(tmp_path / "audio.mp3"),
        str(tmp_path / "merged.mp4"),
    )
    return result, commands[-1]


def test_merge_pads_short_audio_instead_of_shortening_video(monkeypatch, tmp_path) -> None:
    result, command = _run_merge(
        monkeypatch,
        tmp_path,
        video_duration=12.0,
        audio_duration=9.5,
    )

    assert result.endswith("merged.mp4")
    assert "[1:a]apad=pad_dur=2.500[a]" in command
    assert "copy" in command
    assert "-shortest" not in command
    assert command[command.index("-t") + 1] == "12.000"


def test_merge_freezes_last_frame_instead_of_cutting_long_audio(monkeypatch, tmp_path) -> None:
    _, command = _run_merge(
        monkeypatch,
        tmp_path,
        video_duration=9.0,
        audio_duration=11.25,
    )

    assert "[0:v]tpad=stop_mode=clone:stop_duration=2.250[v]" in command
    assert "libx264" in command
    assert "-shortest" not in command
    assert command[command.index("-t") + 1] == "11.250"


def test_synthesize_sends_expressive_voice_settings(monkeypatch, tmp_path) -> None:
    captured = {}

    class FakeResponse:
        status_code = 200
        content = b"fake-mp3"

    def fake_post(url, *, headers, json, timeout):
        captured.update({"url": url, "headers": headers, "json": json, "timeout": timeout})
        return FakeResponse()

    settings = Settings(
        elevenlabs_api_key="test-key",
        elevenlabs_voice_id="test-voice",
        elevenlabs_model_id="eleven_multilingual_v2",
        elevenlabs_stability=0.42,
        elevenlabs_similarity_boost=0.78,
        elevenlabs_style=0.35,
        elevenlabs_speed=0.92,
        elevenlabs_use_speaker_boost=True,
    )
    service = ElevenLabsTTSService(settings)
    monkeypatch.setattr("oscilon.application.tts_service.requests.post", fake_post)
    monkeypatch.setattr(service, "_probe_duration", lambda _: 12.0)

    result = service.synthesize(Narration(script="A calm explanation."), tmp_path / "voice.mp3")

    assert result.duration_seconds == 12.0
    assert captured["json"]["model_id"] == "eleven_multilingual_v2"
    assert captured["json"]["voice_settings"] == {
        "stability": 0.42,
        "similarity_boost": 0.78,
        "style": 0.35,
        "speed": 0.92,
        "use_speaker_boost": True,
    }
