from langchain_core.language_models.chat_models import BaseChatModel

from oscilon.domain.agents.code_generator.prompt import build_generation_prompt
from oscilon.domain.agents.llm import create_chat_model
from oscilon.domain.agents.state import AnimationState
from oscilon.domain.agents.structured import build_structured_chain, coerce_generated_code
from oscilon.domain.schemas import GeneratedCode, JobStatus
from oscilon.domain.timeline import format_brief_for_prompt, format_science_beats_for_prompt
from oscilon.observability import agent_run_config
from shared.config import Settings, get_settings
from shared.logging import get_logger

logger = get_logger(__name__)


class CodeGenerator:
    def __init__(
        self,
        model: BaseChatModel | None = None,
        settings: Settings | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.model_name = self.settings.code_gen_model
        self.model = model or create_chat_model(self.settings, self.model_name)
        self.chain = build_structured_chain(
            build_generation_prompt(),
            self.model,
            GeneratedCode,
            model_name=self.model_name,
        )

    def generate(self, state: AnimationState) -> dict:
        request = state["request"]
        feedback = state.get("feedback", [])
        previous = state.get("generated_code")
        plan = state.get("director_plan")
        script = state.get("script") or request.prompt
        brief = state.get("brief") or (plan.brief if plan is not None else None)
        logger.info("Generating Manim code for job %s", state["job_id"])
        raw_result = self.chain.invoke(
            {
                "prompt": script,
                "original_prompt": request.prompt,
                "brief": format_brief_for_prompt(brief),
                "science_beats": format_science_beats_for_prompt(plan),
                "max_duration_seconds": request.max_duration_seconds,
                "previous_source": previous.source
                if previous
                else "None; create the first version.",
                "feedback": "\n".join(f"- {item}" for item in feedback) or "None",
            },
            config=agent_run_config(
                self.settings,
                job_id=state["job_id"],
                agent="code_gen",
                model_name=self.model_name,
                chat_id=state.get("chat_id"),
                tenant_id=state.get("tenant_id"),
            ),
        )
        result = coerce_generated_code(raw_result)
        return {
            "generated_code": result,
            "generation_attempts": state.get("generation_attempts", 0) + 1,
            "status": JobStatus.GENERATING,
            "error": None,
        }
