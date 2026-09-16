from oscilon.application.job_service import JobStore
from oscilon.cli import run
from oscilon.domain.schemas import JobStatus, RenderArtifact
from oscilon.observability import LANGFUSE_CONFIG_ERROR, LangfuseConfigError
from shared.storage.local_storage import LocalStorageService
from tests.conftest import make_sqlite_settings


class FakeCliServices:
    def __init__(self, tmp_path, should_fail=False):
        settings = make_sqlite_settings(tmp_path)
        self.jobs = JobStore(settings)
        self.storage = LocalStorageService(settings)
        self.should_fail = should_fail
        self.last_request = None

    def run_local_cli_job(self, request, *, on_created=None, chat_id=None):
        self.last_request = request
        import uuid

        job_id = uuid.uuid4().hex
        if not chat_id:
            chat_id = uuid.uuid4().hex
            self.jobs.create_chat(
                chat_id,
                tenant_id="local",
                user_id="local-user",
                title=request.prompt[:80],
            )

        record = self.jobs.create(
            job_id,
            request,
            chat_id=chat_id,
            tenant_id="local",
            user_id="local-user",
        )
        if on_created is not None:
            on_created(record)
        if self.should_fail:
            return self.jobs.update(job_id, status=JobStatus.FAILED, error="test failure")
        video = self.storage.render_directory(job_id, "final") / "video.mp4"
        video.write_bytes(b"fake-mp4")
        return self.jobs.update(
            job_id,
            status=JobStatus.COMPLETED,
            artifact=RenderArtifact(
                video_path=str(video),
                scene_name="TestScene",
                duration_seconds=1,
                width=854,
                height=480,
            ),
        )


def test_cli_runs_pipeline_and_prints_artifact(tmp_path, capsys) -> None:
    services = FakeCliServices(tmp_path)

    exit_code = run(
        ["Animate a sine wave moving from left to right."],
        services_factory=lambda: services,
    )

    assert exit_code == 0
    assert services.last_request.enable_visual_review is False
    assert services.last_request.enable_voiceover is False
    assert services.last_request.enable_director is True
    out = capsys.readouterr().out
    assert "Animation created:" in out
    assert "Oscilon chat:" in out
    assert out.count("Oscilon job:") == 1


def test_cli_returns_failure_status(tmp_path, capsys) -> None:
    services = FakeCliServices(tmp_path, should_fail=True)

    exit_code = run(
        ["Animate a sine wave moving from left to right."],
        services_factory=lambda: services,
    )

    assert exit_code == 1
    assert "test failure" in capsys.readouterr().err


def test_cli_can_disable_director(tmp_path) -> None:
    services = FakeCliServices(tmp_path)

    exit_code = run(
        ["--no-director", "Animate a sine wave moving from left to right."],
        services_factory=lambda: services,
    )

    assert exit_code == 0
    assert services.last_request.enable_director is False


def test_cli_can_enable_visual_review(tmp_path) -> None:
    services = FakeCliServices(tmp_path)

    exit_code = run(
        ["--visual-review", "Animate a sine wave moving from left to right."],
        services_factory=lambda: services,
    )

    assert exit_code == 0
    assert services.last_request.enable_visual_review is True
    services = FakeCliServices(tmp_path)

    exit_code = run(
        ["--visual-review", "Animate a sine wave moving from left to right."],
        services_factory=lambda: services,
    )

    assert exit_code == 0
    assert services.last_request.enable_visual_review is True


def test_cli_can_enable_voiceover(tmp_path) -> None:
    services = FakeCliServices(tmp_path)

    exit_code = run(
        ["--voice-over", "Animate a sine wave moving from left to right."],
        services_factory=lambda: services,
    )

    assert exit_code == 0
    assert services.last_request.enable_voiceover is True


def test_cli_reports_missing_langfuse_elegantly(capsys) -> None:
    def missing_langfuse():
        raise LangfuseConfigError(LANGFUSE_CONFIG_ERROR)

    exit_code = run(
        ["Animate a sine wave moving from left to right."],
        services_factory=missing_langfuse,
    )

    captured = capsys.readouterr()
    assert exit_code == 1
    assert captured.err.strip() == LANGFUSE_CONFIG_ERROR
    assert "Traceback" not in captured.err
