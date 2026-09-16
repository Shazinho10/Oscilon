import base64
import json
import mimetypes
from abc import ABC, abstractmethod
from pathlib import Path

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import HumanMessage

from oscilon.domain.agents.llm import (
    ModelProvider,
    create_chat_model,
    model_provider,
    resolve_model_name,
    with_structured_output,
)
from oscilon.domain.agents.state import AnimationState
from oscilon.domain.agents.visual_reviewer.prompt import review_text
from oscilon.domain.schemas import (
    JobStatus,
    VisualReviewVerdict,
)
from oscilon.domain.timeline import format_brief_for_prompt
from oscilon.observability import agent_run_config, model_metadata, observe_span
from shared.config import Settings, get_settings
from shared.logging import get_logger

logger = get_logger(__name__)


class VisualReviewer(ABC):
    @abstractmethod
    def review_artifact(
        self,
        prompt: str,
        video_path: str,
        frame_paths: list[str],
        diagnostics: list[str],
        *,
        job_id: str,
        chat_id: str | None = None,
        tenant_id: str | None = None,
        brief: str | None = None,
    ) -> VisualReviewVerdict:
        raise NotImplementedError

    def review(self, state: AnimationState) -> dict:
        artifact = state["preview"]
        diagnostics = list(state.get("feedback", []))
        plan = state.get("director_plan")
        brief = state.get("brief") or (plan.brief if plan is not None else None)
        verdict = self.review_artifact(
            state["request"].prompt,
            artifact.video_path,
            artifact.frame_paths,
            diagnostics,
            job_id=state["job_id"],
            chat_id=state.get("chat_id"),
            tenant_id=state.get("tenant_id"),
            brief=format_brief_for_prompt(brief) if brief is not None else None,
        )
        feedback = list(state.get("feedback", []))
        if not verdict.approved:
            feedback.extend(issue.message for issue in verdict.issues)
            if not verdict.issues:
                feedback.append(verdict.summary)
            logger.warning("Visual review rejected job %s: %s", state["job_id"], verdict.summary)
            for issue in verdict.issues:
                logger.warning("Visual review issue: %s", issue.message)
        else:
            logger.info(
                "Visual review approved job %s with score %.2f",
                state["job_id"],
                verdict.score,
            )
        return {
            "visual_review": verdict,
            "visual_attempts": state.get("visual_attempts", 0) + 1,
            "feedback": feedback,
            "status": JobStatus.REVIEWING_VISUALS,
        }


class OpenAIFrameReviewer(VisualReviewer):
    def __init__(
        self,
        model: BaseChatModel | None = None,
        settings: Settings | None = None,
        model_name: str | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.model_name = model_name or self.settings.video_review_model
        model = model or create_chat_model(self.settings, self.model_name)
        self.model = with_structured_output(
            model,
            VisualReviewVerdict,
            model_name=self.model_name,
        )

    def review_artifact(
        self,
        prompt: str,
        video_path: str,
        frame_paths: list[str],
        diagnostics: list[str],
        *,
        job_id: str,
        chat_id: str | None = None,
        tenant_id: str | None = None,
        brief: str | None = None,
    ) -> VisualReviewVerdict:
        content: list[dict] = [{"type": "text", "text": review_text(prompt, diagnostics, brief)}]
        for index, frame_path in enumerate(frame_paths):
            mime = mimetypes.guess_type(frame_path)[0] or "image/jpeg"
            encoded = base64.b64encode(Path(frame_path).read_bytes()).decode("ascii")
            content.extend(
                [
                    {"type": "text", "text": f"Sampled frame {index + 1}"},
                    {
                        "type": "image_url",
                        "image_url": {"url": f"data:{mime};base64,{encoded}", "detail": "high"},
                    },
                ]
            )
        return self.model.invoke(
            [HumanMessage(content=content)],
            config=agent_run_config(
                self.settings,
                job_id=job_id,
                agent="video_review",
                model_name=self.model_name,
                chat_id=chat_id,
                tenant_id=tenant_id,
            ),
        )


class GeminiVideoReviewer(VisualReviewer):
    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self.model_name = resolve_model_name(self.settings.video_review_model)

    def review_artifact(
        self,
        prompt: str,
        video_path: str,
        frame_paths: list[str],
        diagnostics: list[str],
        *,
        job_id: str,
        chat_id: str | None = None,
        tenant_id: str | None = None,
        brief: str | None = None,
    ) -> VisualReviewVerdict:
        if not self.settings.google_api_key:
            raise RuntimeError("OSCILON_GOOGLE_API_KEY is required for Gemini review")

        from google import genai
        from google.genai import types

        metadata = {
            "job_id": job_id,
            **model_metadata(
                self.settings,
                agent="video_review",
                model_name=self.model_name,
            ),
        }
        if chat_id:
            metadata["chat_id"] = chat_id
        if tenant_id:
            metadata["tenant_id"] = tenant_id
        with observe_span(
            self.settings,
            name="oscilon-video_review",
            metadata=metadata,
            input_data={"prompt": prompt, "video_path": video_path},
            as_type="generation",
        ) as span:
            client = genai.Client(api_key=self.settings.google_api_key)
            uploaded = client.files.upload(file=video_path)
            response = client.models.generate_content(
                model=self.model_name,
                contents=[uploaded, review_text(prompt, diagnostics, brief)],
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    response_schema=VisualReviewVerdict,
                ),
            )
            verdict = VisualReviewVerdict.model_validate(json.loads(response.text))
            if span is not None:
                span.update(
                    model=self.model_name,
                    output=verdict.model_dump(),
                )
            return verdict


def build_visual_reviewer(
    settings: Settings | None = None,
) -> VisualReviewer | None:
    settings = settings or get_settings()
    provider = model_provider(settings.video_review_model)
    if provider == ModelProvider.GEMINI:
        if not settings.google_api_key:
            logger.warning(
                "Gemini visual review is configured but OSCILON_GOOGLE_API_KEY is empty"
            )
            return None
        return GeminiVideoReviewer(settings=settings)
    return OpenAIFrameReviewer(settings=settings) if settings.openai_api_key else None
