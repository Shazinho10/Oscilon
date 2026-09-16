import pytest

from oscilon.observability import (
    LANGFUSE_CONFIG_ERROR,
    LangfuseConfigError,
    agent_run_config,
    create_langfuse_handler,
    job_run_config,
    langfuse_enabled,
    require_langfuse,
)
from shared.config import Settings


def test_langfuse_disabled_without_keys() -> None:
    settings = Settings(
        langfuse_public_key=None,
        langfuse_secret_key=None,
        langfuse_disabled=False,
    )

    assert langfuse_enabled(settings) is False


def test_langfuse_disabled_explicitly() -> None:
    settings = Settings(
        langfuse_public_key="pk-test",
        langfuse_secret_key="sk-test",
        langfuse_disabled=True,
    )

    require_langfuse(settings)
    assert langfuse_enabled(settings) is False
    assert create_langfuse_handler(settings) is None


def test_require_langfuse_raises_elegant_error() -> None:
    settings = Settings(
        langfuse_public_key=None,
        langfuse_secret_key=None,
        langfuse_disabled=False,
    )

    with pytest.raises(LangfuseConfigError, match="Langfuse is not configured") as exc_info:
        require_langfuse(settings)

    assert str(exc_info.value) == LANGFUSE_CONFIG_ERROR
    assert len(str(exc_info.value).splitlines()) <= 3


def test_require_langfuse_passes_with_keys() -> None:
    settings = Settings(
        langfuse_public_key="pk-test",
        langfuse_secret_key="sk-test",
        langfuse_disabled=False,
    )

    require_langfuse(settings)
    assert langfuse_enabled(settings) is True


def test_job_run_config_tags_models_and_job_id() -> None:
    settings = Settings(
        code_gen_model="deepseek-v4-pro",
        code_review_model="deepseek-v4-flash",
        video_review_model="gpt-4o",
        environment="test",
        langfuse_disabled=False,
    )

    config = job_run_config(
        settings,
        job_id="job-123",
        chat_id="chat-abc",
        tenant_id="tenant-1",
    )

    assert config["configurable"]["thread_id"] == "job-123"
    assert config["metadata"]["langfuse_session_id"] == "chat-abc"
    assert "job:job-123" in config["tags"]
    assert "chat:chat-abc" in config["tags"]
    assert "tenant:tenant-1" in config["tags"]
    assert "code_gen_model:deepseek-v4-pro" in config["tags"]
    assert "code_review_provider:deepseek" in config["tags"]
    assert "video_review_provider:openai" in config["tags"]


def test_agent_run_config_includes_agent_and_model_tags() -> None:
    settings = Settings(
        code_gen_model="deepseek-v4-pro",
        environment="test",
        langfuse_disabled=False,
    )

    config = agent_run_config(
        settings,
        job_id="job-123",
        agent="code_gen",
        model_name="deepseek-v4-pro",
    )

    assert config["run_name"] == "oscilon-code_gen"
    assert "agent:code_gen" in config["tags"]
    assert "model:deepseek-v4-pro" in config["tags"]
    assert "provider:deepseek" in config["tags"]
    assert config["metadata"]["langfuse_session_id"] == "job-123"
