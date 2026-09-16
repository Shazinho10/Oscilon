import uuid
from datetime import UTC, datetime

from sqlalchemy import select

from oscilon.domain.jobs.models import ChatMessageRow, ChatRow, JobRow, TenantRow
from oscilon.domain.schemas import (
    AnimationRequest,
    ChatMessageRecord,
    ChatRecord,
    JobRecord,
    JobStatus,
    RenderArtifact,
    TenantRecord,
)
from shared.config import Settings, get_settings
from shared.database.session import get_engine, session_scope

DEFAULT_TENANT_ID = "local"
DEFAULT_USER_ID = "local-user"
CHAT_TITLE_MAX_LENGTH = 200


class JobStore:
    """Postgres-backed store for tenants, chats, jobs, and chat history."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        get_engine(self.settings)
        self.ensure_tenant(DEFAULT_TENANT_ID, "Local tenant")

    def ensure_tenant(self, tenant_id: str, name: str | None = None) -> TenantRecord:
        with session_scope(self.settings) as session:
            row = session.get(TenantRow, tenant_id)
            if row is None:
                row = TenantRow(id=tenant_id, name=name or tenant_id)
                session.add(row)
                session.flush()
            return TenantRecord(
                id=row.id,
                name=row.name,
                created_at=row.created_at,
            )

    def create_chat(
        self,
        chat_id: str,
        *,
        tenant_id: str,
        user_id: str,
        title: str,
    ) -> ChatRecord:
        self.ensure_tenant(tenant_id)
        now = datetime.now(UTC)
        stored_title = title.strip()[:CHAT_TITLE_MAX_LENGTH] or "Untitled video"
        with session_scope(self.settings) as session:
            row = ChatRow(
                id=chat_id,
                tenant_id=tenant_id,
                user_id=user_id,
                title=stored_title,
                created_at=now,
                updated_at=now,
            )
            session.add(row)
            session.flush()
            return self._chat_from_row(row)

    def delete_chat(self, chat_id: str, *, tenant_id: str) -> bool:
        with session_scope(self.settings) as session:
            chat = session.scalars(
                select(ChatRow).where(ChatRow.id == chat_id, ChatRow.tenant_id == tenant_id)
            ).first()

            if not chat:
                return False

            messages = session.scalars(
                select(ChatMessageRow).where(ChatMessageRow.chat_id == chat_id)
            ).all()
            for msg in messages:
                session.delete(msg)

            jobs = session.scalars(select(JobRow).where(JobRow.chat_id == chat_id)).all()
            for job in jobs:
                session.delete(job)
            session.delete(chat)
            session.flush()
            return True

    def get_chat(self, chat_id: str, *, tenant_id: str | None = None) -> ChatRecord | None:
        with session_scope(self.settings) as session:
            query = select(ChatRow).where(ChatRow.id == chat_id)
            if tenant_id is not None:
                query = query.where(ChatRow.tenant_id == tenant_id)
            row = session.scalars(query).first()
            return None if row is None else self._chat_from_row(row)

    def list_chats(self, *, tenant_id: str, user_id: str | None = None) -> list[ChatRecord]:
        with session_scope(self.settings) as session:
            query = select(ChatRow).where(ChatRow.tenant_id == tenant_id)
            if user_id is not None:
                query = query.where(ChatRow.user_id == user_id)
            query = query.order_by(ChatRow.updated_at.desc())
            return [self._chat_from_row(row) for row in session.scalars(query).all()]

    def touch_chat(self, chat_id: str) -> None:
        with session_scope(self.settings) as session:
            row = session.get(ChatRow, chat_id)
            if row is not None:
                row.updated_at = datetime.now(UTC)

    def create(
        self,
        job_id: str,
        request: AnimationRequest,
        *,
        chat_id: str | None = None,
        tenant_id: str | None = None,
        user_id: str | None = None,
    ) -> JobRecord:
        now = datetime.now(UTC)
        with session_scope(self.settings) as session:
            row = JobRow(
                id=job_id,
                request_json=request.model_dump_json(),
                status=JobStatus.QUEUED.value,
                error=None,
                artifact_json=None,
                chat_id=chat_id,
                tenant_id=tenant_id,
                user_id=user_id,
                created_at=now,
                updated_at=now,
            )
            session.add(row)
            if chat_id and tenant_id and user_id:
                message = ChatMessageRow(
                    id=uuid.uuid4().hex,
                    chat_id=chat_id,
                    job_id=job_id,
                    tenant_id=tenant_id,
                    user_id=user_id,
                    user_question=request.prompt,
                    assistant_response=None,
                    created_at=now,
                    updated_at=now,
                )
                session.add(message)
                chat = session.get(ChatRow, chat_id)
                if chat is not None:
                    chat.updated_at = now
            session.flush()
            return self._job_from_row(row)

    def update(
        self,
        job_id: str,
        *,
        status: JobStatus,
        error: str | None = None,
        artifact: RenderArtifact | None = None,
    ) -> JobRecord:
        now = datetime.now(UTC)
        with session_scope(self.settings) as session:
            row = session.get(JobRow, job_id)
            if row is None:
                raise KeyError(job_id)
            row.status = status.value
            row.error = error
            if artifact is not None:
                row.artifact_json = artifact.model_dump_json()
            row.updated_at = now
            resolved_artifact = artifact
            if resolved_artifact is None and row.artifact_json:
                resolved_artifact = RenderArtifact.model_validate_json(row.artifact_json)
            if row.chat_id:
                chat = session.get(ChatRow, row.chat_id)
                if chat is not None:
                    chat.updated_at = now
                message = session.scalars(
                    select(ChatMessageRow).where(ChatMessageRow.job_id == job_id)
                ).first()
                if message is not None and status in {JobStatus.COMPLETED, JobStatus.FAILED}:
                    message.assistant_response = self._assistant_response_text(
                        status=status,
                        error=error,
                        artifact=resolved_artifact,
                    )
                    message.updated_at = now
            session.flush()
            return self._job_from_row(row)

    def get(self, job_id: str, *, tenant_id: str | None = None) -> JobRecord | None:
        with session_scope(self.settings) as session:
            query = select(JobRow).where(JobRow.id == job_id)
            if tenant_id is not None:
                query = query.where(JobRow.tenant_id == tenant_id)
            row = session.scalars(query).first()
            return None if row is None else self._job_from_row(row)

    def list_jobs_for_chat(self, chat_id: str, *, tenant_id: str) -> list[JobRecord]:
        with session_scope(self.settings) as session:
            rows = session.scalars(
                select(JobRow)
                .where(JobRow.chat_id == chat_id, JobRow.tenant_id == tenant_id)
                .order_by(JobRow.created_at.asc())
            ).all()
            return [self._job_from_row(row) for row in rows]

    def list_messages_for_chat(self, chat_id: str, *, tenant_id: str) -> list[ChatMessageRecord]:
        with session_scope(self.settings) as session:
            rows = session.scalars(
                select(ChatMessageRow)
                .where(
                    ChatMessageRow.chat_id == chat_id,
                    ChatMessageRow.tenant_id == tenant_id,
                )
                .order_by(ChatMessageRow.created_at.asc())
            ).all()
            return [self._message_from_row(row) for row in rows]

    def _assistant_response_text(
        self,
        *,
        status: JobStatus,
        error: str | None,
        artifact: RenderArtifact | None,
    ) -> str:
        if status == JobStatus.COMPLETED and artifact is not None:
            return (
                f"Animation completed.\nScene: {artifact.scene_name}\nVideo: {artifact.video_path}"
            )
        if status == JobStatus.FAILED:
            return f"Animation failed: {error or 'unknown error'}"
        return f"Status: {status.value}"

    def _chat_from_row(self, row: ChatRow) -> ChatRecord:
        return ChatRecord(
            id=row.id,
            tenant_id=row.tenant_id,
            user_id=row.user_id,
            title=row.title,
            created_at=row.created_at,
            updated_at=row.updated_at,
        )

    def _job_from_row(self, row: JobRow) -> JobRecord:
        return JobRecord(
            id=row.id,
            request=AnimationRequest.model_validate_json(row.request_json),
            status=JobStatus(row.status),
            error=row.error,
            artifact=(
                RenderArtifact.model_validate_json(row.artifact_json) if row.artifact_json else None
            ),
            chat_id=row.chat_id,
            tenant_id=row.tenant_id,
            user_id=row.user_id,
            created_at=row.created_at,
            updated_at=row.updated_at,
        )

    def _message_from_row(self, row: ChatMessageRow) -> ChatMessageRecord:
        return ChatMessageRecord(
            id=row.id,
            chat_id=row.chat_id,
            job_id=row.job_id,
            tenant_id=row.tenant_id,
            user_id=row.user_id,
            user_question=row.user_question,
            assistant_response=row.assistant_response,
            created_at=row.created_at,
            updated_at=row.updated_at,
        )
