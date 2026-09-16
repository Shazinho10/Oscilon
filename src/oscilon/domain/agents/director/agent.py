from langchain_core.language_models.chat_models import BaseChatModel

from oscilon.domain.agents.director.prompt import build_director_prompt
from oscilon.domain.agents.llm import create_chat_model
from oscilon.domain.agents.state import AnimationState
from oscilon.domain.agents.structured import build_structured_chain, coerce_director_plan
from oscilon.domain.schemas import DirectorPlan, JobStatus
from oscilon.observability import agent_run_config
from shared.config import Settings, get_settings
from shared.logging import get_logger

logger = get_logger(__name__)


class DirectorAgent:
    def __init__(
        self,
        model: BaseChatModel | None = None,
        settings: Settings | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.model_name = self.settings.director_model
        self.model = model or create_chat_model(self.settings, self.model_name)
        self.chain = build_structured_chain(
            build_director_prompt(),
            self.model,
            DirectorPlan,
            model_name=self.model_name,
        )

    def direct(self, state: AnimationState) -> dict:
        request = state["request"]
        logger.info("Directing scene plan for job %s", state["job_id"])
        raw_result = self.chain.invoke(
            {
                "prompt": request.prompt,
                "voiceover": "yes" if request.enable_voiceover else "no",
                "max_duration_seconds": request.max_duration_seconds,
            },
            config=agent_run_config(
                self.settings,
                job_id=state["job_id"],
                agent="director",
                model_name=self.model_name,
                chat_id=state.get("chat_id"),
                tenant_id=state.get("tenant_id"),
            ),
        )
        plan = coerce_director_plan(
            raw_result,
            voiceover=request.enable_voiceover,
            prompt=request.prompt,
        )
        return {
            "script": plan.script,
            "narration": None,
            "director_plan": plan,
            "brief": plan.brief,
            "status": JobStatus.GENERATING,
            "error": None,
        }
