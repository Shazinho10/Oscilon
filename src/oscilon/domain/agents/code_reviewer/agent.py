import ast

from langchain_core.language_models.chat_models import BaseChatModel

from oscilon.domain.agents.code_reviewer.prompt import build_review_prompt
from oscilon.domain.agents.llm import create_chat_model
from oscilon.domain.agents.state import AnimationState
from oscilon.domain.agents.structured import build_structured_chain, coerce_code_review_verdict
from oscilon.domain.schemas import CodeReviewVerdict, JobStatus, RenderProfile, ReviewIssue
from oscilon.observability import agent_run_config
from shared.config import Settings, get_settings
from shared.logging import get_logger

logger = get_logger(__name__)

SAFE_STANDARD_LIBRARY_ROOTS = {
    "collections",
    "dataclasses",
    "decimal",
    "fractions",
    "functools",
    "itertools",
    "math",
    "statistics",
    "typing",
}
PROFILE_IMPORT_ROOTS = {
    RenderProfile.CORE: {"manim", "numpy", "scipy", "networkx"},
    RenderProfile.MATH: {"manim", "numpy", "scipy", "networkx", "sympy"},
    RenderProfile.PHYSICS: {
        "manim",
        "numpy",
        "scipy",
        "networkx",
        "manim_physics",
        "pymunk",
        "shapely",
    },
    RenderProfile.CHEMISTRY: {
        "manim",
        "numpy",
        "scipy",
        "networkx",
        "sympy",
        "pandas",
        "manim_chemistry",
        "rdkit",
        "pubchempy",
    },
    RenderProfile.DATA: {
        "manim",
        "numpy",
        "scipy",
        "networkx",
        "sympy",
        "matplotlib",
        "pandas",
    },
}
BLOCKED_CALLS = {
    "eval",
    "exec",
    "compile",
    "open",
    "input",
    "__import__",
    "breakpoint",
}
BLOCKED_ATTRIBUTE_ROOTS = {
    "os",
    "sys",
    "subprocess",
    "socket",
    "pathlib",
    "shutil",
    "requests",
}


def static_review(
    source: str,
    profile: RenderProfile = RenderProfile.CORE,
    scene_name: str | None = None,
) -> list[ReviewIssue]:
    issues: list[ReviewIssue] = []
    allowed_imports = SAFE_STANDARD_LIBRARY_ROOTS | PROFILE_IMPORT_ROOTS[profile]
    try:
        tree = ast.parse(source)
    except SyntaxError as exc:
        return [ReviewIssue(severity="error", message=f"Syntax error: {exc}")]

    scene_classes: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            names = (
                [alias.name for alias in node.names]
                if isinstance(node, ast.Import)
                else [node.module or ""]
            )
            for name in names:
                root = name.split(".", 1)[0]
                if root not in allowed_imports:
                    issues.append(
                        ReviewIssue(
                            severity="error",
                            message=(
                                f"Import '{name}' is not available in the "
                                f"'{profile.value}' renderer profile."
                            ),
                        )
                    )
        elif isinstance(node, ast.Call):
            call_name = (
                node.func.id
                if isinstance(node.func, ast.Name)
                else node.func.attr
                if isinstance(node.func, ast.Attribute)
                else None
            )
            if isinstance(node.func, ast.Name) and node.func.id in BLOCKED_CALLS:
                issues.append(
                    ReviewIssue(
                        severity="error",
                        message=f"Call to '{node.func.id}' is not allowed.",
                    )
                )
            if isinstance(node.func, ast.Attribute):
                root = node.func.value
                while isinstance(root, ast.Attribute):
                    root = root.value
                if isinstance(root, ast.Name) and root.id in BLOCKED_ATTRIBUTE_ROOTS:
                    issues.append(
                        ReviewIssue(
                            severity="error",
                            message=f"Calls through '{root.id}' are not allowed.",
                        )
                    )
            if call_name in {"Line", "CubicBezier"} and any(
                isinstance(argument, ast.Starred) for argument in node.args
            ):
                issues.append(
                    ReviewIssue(
                        severity="error",
                        message=(
                            f"Replace {call_name}(*points): this constructor has fixed arity and "
                            "will fail for a sampled path. Use ParametricFunction or "
                            "VMobject().set_points_as_corners(points)."
                        ),
                    )
                )
        elif isinstance(node, ast.ClassDef):
            if any(
                (isinstance(base, ast.Name) and base.id.endswith("Scene"))
                or (isinstance(base, ast.Attribute) and base.attr.endswith("Scene"))
                for base in node.bases
            ):
                scene_classes.add(node.name)

    if not scene_classes:
        issues.append(
            ReviewIssue(
                severity="error",
                message="Define at least one concrete Manim Scene subclass.",
            )
        )
    elif scene_name and scene_name not in scene_classes:
        issues.append(
            ReviewIssue(
                severity="error",
                message=(
                    f"Declared scene_name '{scene_name}' is not a Scene subclass. "
                    f"Available scenes: {', '.join(sorted(scene_classes))}."
                ),
            )
        )
    return issues


class CodeReviewer:
    def __init__(
        self,
        model: BaseChatModel | None = None,
        settings: Settings | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.model_name = self.settings.code_review_model
        self.model = model or create_chat_model(self.settings, self.model_name)
        self.chain = build_structured_chain(
            build_review_prompt(),
            self.model,
            CodeReviewVerdict,
            model_name=self.model_name,
        )

    def review(self, state: AnimationState) -> dict:
        generated = state["generated_code"]
        issues = static_review(
            generated.source,
            generated.render_profile,
            generated.scene_name,
        )
        if issues:
            verdict = CodeReviewVerdict(
                approved=False,
                summary="Static safety or structure checks failed.",
                issues=issues,
            )
        elif state.get("render_attempts", 0) > 0:
            verdict = CodeReviewVerdict(
                approved=True,
                summary=(
                    "Static checks passed after a render failure; Docker will validate "
                    "the targeted revision."
                ),
            )
        else:
            verdict = coerce_code_review_verdict(
                self.chain.invoke(
                    {"source": generated.source},
                    config=agent_run_config(
                        self.settings,
                        job_id=state["job_id"],
                        agent="code_review",
                        model_name=self.model_name,
                        chat_id=state.get("chat_id"),
                        tenant_id=state.get("tenant_id"),
                    ),
                )
            )
            if not verdict.approved:
                verdict = verdict.model_copy(update={"issues": verdict.issues[:3]})

        feedback: list[str] = []
        if not verdict.approved:
            feedback.extend(issue.message for issue in verdict.issues)
            if not verdict.issues:
                feedback.append(verdict.summary)
            logger.warning("Code review rejected job %s: %s", state["job_id"], verdict.summary)
            for issue in verdict.issues:
                logger.warning("Code review issue: %s", issue.message)
        else:
            logger.info("Code review approved job %s", state["job_id"])
        return {
            "code_review": verdict,
            "feedback": feedback,
            "status": JobStatus.REVIEWING_CODE,
            "error": None if verdict.approved else verdict.summary,
            "code_review_attempts": state.get("code_review_attempts", 0) + 1,
            "static_validation_passed": not issues,
        }
