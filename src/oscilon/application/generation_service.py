import uuid
from collections.abc import Callable

from langgraph.checkpoint.postgres import PostgresSaver
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from oscilon.application.execution_service import DockerExecutionService
from oscilon.application.job_service import (
    DEFAULT_TENANT_ID,
    DEFAULT_USER_ID,
    JobStore,
)
from oscilon.application.motion_service import MotionWrapService
from oscilon.application.render_service import RenderService
from oscilon.application.resume_service import build_resume_state_update, resolve_resume_as_node
from oscilon.domain.agents.code_generator.agent import CodeGenerator
from oscilon.domain.agents.code_reviewer.agent import CodeReviewer
from oscilon.domain.agents.visual_reviewer.agent import build_visual_reviewer
from oscilon.domain.schemas import (
    AnimationRequest,
    ChatRecord,
    JobRecord,
    JobStatus,
    RetryPolicy,
    TenantContext,
)
from oscilon.domain.workflows.graph import build_graph
from oscilon.observability import (
    create_langfuse_handler,
    flush_langfuse,
    job_run_config,
    observe_job,
    require_langfuse,
)
from shared.config import Settings, get_settings
from shared.logging import get_logger
from shared.storage.local_storage import LocalStorageService

logger = get_logger(__name__)


class AppServices:
    """Application orchestration for local CLI animation jobs."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        require_langfuse(self.settings)
        if not self.settings.database_url.startswith(("postgresql", "postgres")):
            raise RuntimeError(
                "OSCILON_DATABASE_URL must point at PostgreSQL "
                "(e.g. postgresql+psycopg://oscilon:oscilon@localhost:5432/oscilon)."
            )
        self.storage = LocalStorageService(self.settings)
        self.jobs = JobStore(self.settings)
        executor = DockerExecutionService(self.storage, self.settings)
        self.renderer = RenderService(executor, self.settings)

        self._checkpoint_pool = ConnectionPool(
            conninfo=self.settings.psycopg_database_url,
            kwargs={
                "autocommit": True,
                "prepare_threshold": 0,
                "row_factory": dict_row,
            },
            open=True,
        )
        checkpointer = PostgresSaver(self._checkpoint_pool)
        checkpointer.setup()
        self.graph = build_graph(
            CodeGenerator(settings=self.settings),
            CodeReviewer(settings=self.settings),
            self.renderer,
            build_visual_reviewer(self.settings),
            status_callback=self._update_status,
            checkpointer=checkpointer,
            settings=self.settings,
            motion_wrapper=MotionWrapService(executor, self.storage, self.settings),
        )

    def _update_status(self, job_id, status, error=None, artifact=None) -> None:
        self.jobs.update(job_id, status=status, error=error, artifact=artifact)

    def create_chat(
        self,
        *,
        tenant: TenantContext,
        title: str,
        chat_id: str | None = None,
    ) -> ChatRecord:
        return self.jobs.create_chat(
            chat_id or uuid.uuid4().hex,
            tenant_id=tenant.tenant_id,
            user_id=tenant.user_id,
            title=title,
        )

    def create_job(
        self,
        request: AnimationRequest,
        *,
        tenant: TenantContext,
        chat_id: str,
        job_id: str | None = None,
    ) -> JobRecord:
        chat = self.jobs.get_chat(chat_id, tenant_id=tenant.tenant_id)
        if chat is None:
            raise KeyError(chat_id)
        job_id = job_id or uuid.uuid4().hex
        record = self.jobs.create(
            job_id,
            request,
            chat_id=chat_id,
            tenant_id=tenant.tenant_id,
            user_id=tenant.user_id,
        )
        self.storage.job_directory(job_id)
        return record

    def run_job(self, job_id: str, request: AnimationRequest | None = None) -> JobRecord:
        record = self.jobs.get(job_id)
        if record is None:
            raise KeyError(job_id)
        request = request or record.request
        initial_state = {
            "job_id": job_id,
            "chat_id": record.chat_id or job_id,
            "tenant_id": record.tenant_id or DEFAULT_TENANT_ID,
            "request": request,
            "status": JobStatus.QUEUED,
            "messages": [],
            "generation_attempts": 0,
            "code_review_attempts": 0,
            "render_attempts": 0,
            "visual_attempts": 0,
            "static_validation_passed": False,
            "retry_policy": RetryPolicy(),
            "feedback": [],
            "error": None,
        }
        return self._invoke_graph(job_id, record, initial_state=initial_state)

    def resume_job(self, job_id: str, *, tenant: TenantContext | None = None) -> JobRecord:
        record = self.jobs.get(
            job_id,
            tenant_id=tenant.tenant_id if tenant else None,
        )
        if record is None:
            raise KeyError(job_id)
        if record.status == JobStatus.COMPLETED:
            raise ValueError("Completed jobs cannot be resumed")
        if record.status != JobStatus.FAILED:
            raise ValueError("Only failed jobs can be resumed")

        config = job_run_config(
            self.settings,
            job_id=job_id,
            chat_id=record.chat_id,
            tenant_id=record.tenant_id,
        )
        snapshot = self.graph.get_state(config)
        if not snapshot.values:
            raise ValueError("No checkpoint found for this job; create a new run instead")

        values = dict(snapshot.values)
        as_node = resolve_resume_as_node(values)
        update = build_resume_state_update(values, previous_error=record.error)
        self.graph.update_state(config, update, as_node=as_node)
        self.jobs.update(job_id, status=JobStatus.QUEUED, error=None)
        logger.info(
            "Resuming job %s from as_node=%s (chat=%s)",
            job_id,
            as_node,
            record.chat_id,
        )
        return self._invoke_graph(job_id, record, initial_state=None)

    def _invoke_graph(
        self,
        job_id: str,
        record: JobRecord,
        *,
        initial_state: dict | None,
    ) -> JobRecord:
        handler = create_langfuse_handler(self.settings)
        config = job_run_config(
            self.settings,
            job_id=job_id,
            chat_id=record.chat_id,
            tenant_id=record.tenant_id,
            callbacks=[handler] if handler is not None else None,
        )
        try:
            with observe_job(
                self.settings,
                job_id=job_id,
                chat_id=record.chat_id,
                tenant_id=record.tenant_id,
                input_data={
                    "prompt": record.request.prompt,
                    "enable_director": record.request.enable_director,
                    "enable_visual_review": record.request.enable_visual_review,
                    "enable_voiceover": record.request.enable_voiceover,
                    "final_quality": record.request.final_quality,
                    "max_duration_seconds": record.request.max_duration_seconds,
                    "chat_id": record.chat_id,
                    "resume": initial_state is None,
                },
            ) as root:
                result = self.graph.invoke(initial_state, config=config)
                status = result.get("status", JobStatus.FAILED)
                if root is not None:
                    root.update(
                        output={
                            "status": getattr(status, "value", status),
                            "error": result.get("error"),
                            "generation_attempts": result.get("generation_attempts"),
                            "code_review_attempts": result.get("code_review_attempts"),
                            "render_attempts": result.get("render_attempts"),
                            "visual_attempts": result.get("visual_attempts"),
                        }
                    )
            return self.jobs.update(
                job_id,
                status=result.get("status", JobStatus.FAILED),
                error=result.get("error"),
                artifact=result.get("artifact"),
            )
        except Exception as exc:
            logger.exception("Unhandled failure while running job %s", job_id)
            return self.jobs.update(job_id, status=JobStatus.FAILED, error=str(exc))
        finally:
            flush_langfuse(self.settings)

    def run_local_cli_job(
        self,
        request: AnimationRequest,
        *,
        on_created: Callable[[JobRecord], None] | None = None,
        chat_id: str | None = None,
    ) -> JobRecord:
        """Single-tenant CLI path: create an implicit chat + job and run to completion."""
        tenant = TenantContext(tenant_id=DEFAULT_TENANT_ID, user_id=DEFAULT_USER_ID)
        if not chat_id:
            chat = self.create_chat(tenant=tenant, title=request.prompt[:80])
            chat_id = chat.id

        record = self.create_job(request, tenant=tenant, chat_id=chat_id)
        if on_created is not None:
            on_created(record)
        return self.run_job(record.id, request)
