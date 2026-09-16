from oscilon.application.job_service import JobStore
from oscilon.domain.schemas import AnimationRequest, JobStatus, RenderArtifact
from shared.storage.local_storage import LocalStorageService
from tests.conftest import make_sqlite_settings


def test_job_store_round_trip_and_chat_history(tmp_path) -> None:
    settings = make_sqlite_settings(tmp_path)
    store = JobStore(settings)
    request = AnimationRequest(prompt="Animate a sine wave moving from left to right.")

    store.create_chat("chat1", tenant_id="local", user_id="local-user", title="Demo")
    store.create(
        "abc123",
        request,
        chat_id="chat1",
        tenant_id="local",
        user_id="local-user",
    )
    updated = store.update("abc123", status=JobStatus.GENERATING)
    assert updated.status == JobStatus.GENERATING

    completed = store.update(
        "abc123",
        status=JobStatus.COMPLETED,
        artifact=RenderArtifact(
            video_path="/tmp/out.mp4",
            scene_name="Wave",
            duration_seconds=1,
            width=100,
            height=100,
        ),
    )
    assert completed.status == JobStatus.COMPLETED
    messages = store.list_messages_for_chat("chat1", tenant_id="local")
    assert len(messages) == 1
    assert messages[0].user_question == request.prompt
    assert messages[0].assistant_response is not None
    assert "Animation completed" in messages[0].assistant_response


def test_create_chat_truncates_long_titles(tmp_path) -> None:
    settings = make_sqlite_settings(tmp_path)
    store = JobStore(settings)
    long_title = "Explain the difference between an API and MCP. " * 20

    chat = store.create_chat(
        "chatlong",
        tenant_id="local",
        user_id="local-user",
        title=long_title,
    )

    assert len(chat.title) == 200
    assert chat.title == long_title[:200]


def test_storage_rejects_non_alphanumeric_job_ids(tmp_path) -> None:
    settings = make_sqlite_settings(tmp_path)
    storage = LocalStorageService(settings)

    try:
        storage.job_directory("../escape")
    except ValueError:
        pass
    else:
        raise AssertionError("Unsafe job ID was accepted")
