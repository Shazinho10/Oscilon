from __future__ import annotations

import os
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

from oscilon.domain.agents.llm import model_provider
from shared.config import Settings
from shared.logging import get_logger

logger = get_logger(__name__)

LANGFUSE_CONFIG_ERROR = (
    "Langfuse is not configured.\n"
    "Set OSCILON_LANGFUSE_PUBLIC_KEY and OSCILON_LANGFUSE_SECRET_KEY.\n"
    "See README.md → Observability (Langfuse)."
)


class LangfuseConfigError(RuntimeError):
    """Raised when required Langfuse credentials are missing."""


def langfuse_enabled(settings: Settings) -> bool:
    if settings.langfuse_disabled:
        return False
    return bool(settings.langfuse_public_key and settings.langfuse_secret_key)


def require_langfuse(settings: Settings) -> None:
    if settings.langfuse_disabled:
        return
    if not langfuse_enabled(settings):
        raise LangfuseConfigError(LANGFUSE_CONFIG_ERROR)


def configure_langfuse_environment(settings: Settings) -> None:
    """Expose Oscilon Langfuse settings as the env vars the SDK expects."""
    if settings.langfuse_disabled:
        os.environ.pop("LANGFUSE_PUBLIC_KEY", None)
        os.environ.pop("LANGFUSE_SECRET_KEY", None)
        os.environ["LANGFUSE_TRACING_ENABLED"] = "false"
        os.environ["OTEL_SDK_DISABLED"] = "true"
        return
    if not langfuse_enabled(settings):
        os.environ.pop("LANGFUSE_PUBLIC_KEY", None)
        os.environ.pop("LANGFUSE_SECRET_KEY", None)
        os.environ.pop("LANGFUSE_TRACING_ENABLED", None)
        os.environ.pop("OTEL_SDK_DISABLED", None)
        return
    os.environ["LANGFUSE_PUBLIC_KEY"] = settings.langfuse_public_key or ""
    os.environ["LANGFUSE_SECRET_KEY"] = settings.langfuse_secret_key or ""
    os.environ["LANGFUSE_BASE_URL"] = settings.langfuse_base_url
    os.environ["LANGFUSE_TRACING_ENVIRONMENT"] = settings.environment
    os.environ.pop("LANGFUSE_TRACING_ENABLED", None)
    os.environ.pop("OTEL_SDK_DISABLED", None)


def create_langfuse_handler(settings: Settings):
    if settings.langfuse_disabled:
        return None
    require_langfuse(settings)
    configure_langfuse_environment(settings)
    from langfuse.langchain import CallbackHandler

    return CallbackHandler()


def model_metadata(settings: Settings, *, agent: str, model_name: str) -> dict[str, str]:
    provider = model_provider(model_name).value
    return {
        "agent": agent,
        "model": model_name,
        "provider": provider,
        "environment": settings.environment,
        "code_gen_model": settings.code_gen_model,
        "code_review_model": settings.code_review_model,
        "video_review_model": settings.video_review_model,
    }


def agent_run_config(
    settings: Settings,
    *,
    job_id: str,
    agent: str,
    model_name: str,
    chat_id: str | None = None,
    tenant_id: str | None = None,
) -> dict[str, Any]:
    session_id = chat_id or job_id
    metadata = {
        "job_id": job_id,
        **model_metadata(settings, agent=agent, model_name=model_name),
    }
    if chat_id:
        metadata["chat_id"] = chat_id
    if tenant_id:
        metadata["tenant_id"] = tenant_id
    tags = [
        f"agent:{agent}",
        f"model:{model_name}",
        f"provider:{metadata['provider']}",
        f"env:{settings.environment}",
        f"job:{job_id}",
    ]
    if chat_id:
        tags.append(f"chat:{chat_id}")
    if tenant_id:
        tags.append(f"tenant:{tenant_id}")
    return {
        "run_name": f"oscilon-{agent}",
        "tags": tags,
        "metadata": {
            **metadata,
            "langfuse_session_id": session_id,
            "langfuse_tags": tags,
        },
    }


def job_run_config(
    settings: Settings,
    *,
    job_id: str,
    chat_id: str | None = None,
    tenant_id: str | None = None,
    callbacks: list[Any] | None = None,
) -> dict[str, Any]:
    session_id = chat_id or job_id
    tags = [
        "oscilon",
        f"env:{settings.environment}",
        f"job:{job_id}",
        f"code_gen_model:{settings.code_gen_model}",
        f"code_review_model:{settings.code_review_model}",
        f"video_review_model:{settings.video_review_model}",
        f"code_gen_provider:{model_provider(settings.code_gen_model).value}",
        f"code_review_provider:{model_provider(settings.code_review_model).value}",
        f"video_review_provider:{model_provider(settings.video_review_model).value}",
    ]
    if chat_id:
        tags.append(f"chat:{chat_id}")
    if tenant_id:
        tags.append(f"tenant:{tenant_id}")
    metadata = {
        "job_id": job_id,
        "environment": settings.environment,
        "code_gen_model": settings.code_gen_model,
        "code_review_model": settings.code_review_model,
        "video_review_model": settings.video_review_model,
        "code_gen_provider": model_provider(settings.code_gen_model).value,
        "code_review_provider": model_provider(settings.code_review_model).value,
        "video_review_provider": model_provider(settings.video_review_model).value,
        "langfuse_session_id": session_id,
        "langfuse_tags": tags,
    }
    if chat_id:
        metadata["chat_id"] = chat_id
    if tenant_id:
        metadata["tenant_id"] = tenant_id
    config: dict[str, Any] = {
        "run_name": f"oscilon-job-{job_id}",
        "tags": tags,
        "metadata": metadata,
        "configurable": {"thread_id": job_id},
    }
    if callbacks:
        config["callbacks"] = callbacks
    return config


@contextmanager
def observe_span(
    settings: Settings,
    *,
    name: str,
    metadata: dict[str, Any] | None = None,
    input_data: Any | None = None,
    as_type: str = "span",
) -> Iterator[Any]:
    """Create a Langfuse span when configured; otherwise no-op for unit tests."""
    if settings.langfuse_disabled or not langfuse_enabled(settings):
        yield None
        return

    configure_langfuse_environment(settings)
    from langfuse import get_client

    client = get_client()
    with client.start_as_current_observation(
        name=name,
        as_type=as_type,  # type: ignore[arg-type]
        input=input_data,
        metadata=metadata or {},
    ) as span:
        try:
            yield span
        except Exception as exc:
            span.update(level="ERROR", status_message=str(exc))
            raise


@contextmanager
def observe_job(
    settings: Settings,
    *,
    job_id: str,
    chat_id: str | None = None,
    tenant_id: str | None = None,
    input_data: Any | None = None,
) -> Iterator[Any]:
    """Wrap a full Oscilon job so LLM and Docker spans share one Langfuse trace."""
    if settings.langfuse_disabled:
        yield None
        return
    require_langfuse(settings)
    configure_langfuse_environment(settings)
    from langfuse import get_client, propagate_attributes

    session_id = chat_id or job_id
    tags = job_run_config(
        settings,
        job_id=job_id,
        chat_id=chat_id,
        tenant_id=tenant_id,
    )["tags"]
    metadata = {
        "job_id": job_id,
        "code_gen_model": settings.code_gen_model,
        "code_review_model": settings.code_review_model,
        "video_review_model": settings.video_review_model,
    }
    if chat_id:
        metadata["chat_id"] = chat_id
    if tenant_id:
        metadata["tenant_id"] = tenant_id
    client = get_client()
    with client.start_as_current_observation(
        name=f"oscilon-job-{job_id}",
        as_type="span",
        input=input_data,
        metadata=metadata,
    ) as root:
        with propagate_attributes(
            session_id=session_id,
            tags=tags,
            metadata=metadata,
            trace_name=f"oscilon-job-{job_id}",
            environment=settings.environment,
        ):
            yield root


def flush_langfuse(settings: Settings) -> None:
    if not langfuse_enabled(settings):
        return
    try:
        from langfuse import get_client

        get_client().flush()
    except Exception:
        logger.exception("Failed to flush Langfuse events")
