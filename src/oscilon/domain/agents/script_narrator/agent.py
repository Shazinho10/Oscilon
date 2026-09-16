from langchain_core.language_models.chat_models import BaseChatModel

from oscilon.domain.agents.llm import create_chat_model
from oscilon.domain.agents.script_narrator.prompt import build_narrator_prompt
from oscilon.domain.agents.state import AnimationState
from oscilon.domain.agents.structured import build_structured_chain, extract_json_object
from oscilon.domain.schemas import JobStatus, Narration
from oscilon.observability import agent_run_config
from shared.config import Settings, get_settings
from shared.logging import get_logger

logger = get_logger(__name__)


class ScriptNarrator:
    def __init__(
        self,
        model: BaseChatModel | None = None,
        settings: Settings | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.model_name = self.settings.script_narrator_model
        self.model = model or create_chat_model(self.settings, self.model_name)
        self.chain = build_structured_chain(
            build_narrator_prompt(),
            self.model,
            Narration,
            model_name=self.model_name,
        )

    def narrate(self, state: AnimationState) -> dict:
        request = state.get("request")
        script = state.get("script") or (request.prompt if request is not None else "")
        preview = state.get("preview")
        target_duration_seconds = (
            preview.duration_seconds if preview else request.max_duration_seconds
        )

        logger.info("Narrating script for job %s", state.get("job_id"))
        raw_result = self.chain.invoke(
            {
                "script": script,
                "target_duration_seconds": target_duration_seconds,
            },
            config=agent_run_config(
                self.settings,
                job_id=state.get("job_id"),
                agent="script_narrator",
                model_name=self.model_name,
                chat_id=state.get("chat_id"),
                tenant_id=state.get("tenant_id"),
            ),
        )

        if isinstance(raw_result, dict) and "parsed" in raw_result:
            result = raw_result["parsed"]
        else:
            result = raw_result

        if isinstance(result, Narration):
            narration = result
        elif isinstance(result, dict):
            narration = Narration.model_validate(result)
        elif isinstance(result, str):
            narration = Narration.model_validate(extract_json_object(result))
        else:
            raise TypeError(f"Unsupported narration payload type: {type(result)!r}")

        return {
            "narration": narration,
            "status": JobStatus.GENERATING,
            "error": None,
        }
