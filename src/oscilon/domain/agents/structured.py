import ast
import json
import re
from typing import Any

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import BaseMessage
from langchain_core.runnables import Runnable

from oscilon.domain.agents.llm import with_structured_output
from oscilon.domain.schemas import (
    BeatKind,
    BriefDepth,
    CodeReviewVerdict,
    DirectorBeat,
    DirectorPlan,
    EditorialRole,
    GeneratedCode,
    MotionDosage,
    RenderProfile,
    ReviewIssue,
    UserBrief,
)
from oscilon.domain.timeline import clamp_plan_for_v1


def build_structured_chain(
    prompt: Runnable,
    model: BaseChatModel,
    schema: type[Any],
    *,
    model_name: str,
) -> Runnable:
    """Build a provider-aware structured-output chain that returns raw + parsed data."""
    return prompt | with_structured_output(
        model,
        schema,
        model_name=model_name,
        include_raw=True,
    )


def _message_text(message: BaseMessage | str) -> str:
    if isinstance(message, str):
        return message
    content = message.content
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts: list[str] = []
        for item in content:
            if isinstance(item, str):
                parts.append(item)
            elif isinstance(item, dict) and item.get("type") == "text":
                parts.append(str(item.get("text", "")))
        return "".join(parts)
    return str(content)


def extract_json_object(text: str) -> dict[str, Any]:
    try:
        payload = json.loads(text)
        if isinstance(payload, dict):
            return payload
    except json.JSONDecodeError:
        pass

    match = re.search(r"\{.*\}", text, flags=re.DOTALL)
    if not match:
        raise ValueError("Model response did not contain a JSON object")
    payload = json.loads(match.group(0))
    if not isinstance(payload, dict):
        raise ValueError("Model JSON payload must be an object")
    return payload


def _extract_scene_name(code: str) -> str | None:
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return None

    for node in tree.body:
        if not isinstance(node, ast.ClassDef):
            continue
        if any(
            (isinstance(base, ast.Name) and base.id.endswith("Scene"))
            or (isinstance(base, ast.Attribute) and base.attr.endswith("Scene"))
            for base in node.bases
        ):
            return node.name
    return None


def _payload_from_structured_result(result: Any) -> Any:
    if isinstance(result, dict) and {"raw", "parsed", "parsing_error"} <= set(result):
        if result["parsed"] is not None:
            return result["parsed"]
        return _message_text(result["raw"])
    return result


def _coerce_brief(raw: Any, *, title: str, prompt: str = "") -> UserBrief:
    if isinstance(raw, UserBrief):
        brief = raw
    elif isinstance(raw, dict):
        depth = raw.get("depth") or BriefDepth.STANDARD
        try:
            depth_value = BriefDepth(str(depth).lower())
        except ValueError:
            depth_value = BriefDepth.STANDARD
        brief = UserBrief(
            topic=str(raw.get("topic") or title or prompt),
            audience=str(raw.get("audience") or ""),
            must_show=[str(item) for item in (raw.get("must_show") or []) if str(item).strip()],
            must_not=[str(item) for item in (raw.get("must_not") or []) if str(item).strip()],
            analogy=str(raw.get("analogy") or ""),
            given_facts=[str(item) for item in (raw.get("given_facts") or []) if str(item).strip()],
            emphasis=str(raw.get("emphasis") or ""),
            depth=depth_value,
        )
    else:
        brief = UserBrief(topic=title or prompt)
    if not brief.topic:
        brief = brief.model_copy(update={"topic": title or prompt})
    return brief


def _coerce_beats(raw: Any, scenes: list[str]) -> list[DirectorBeat]:
    beats: list[DirectorBeat] = []
    if isinstance(raw, list):
        for index, item in enumerate(raw):
            if isinstance(item, DirectorBeat):
                beats.append(item)
                continue
            if isinstance(item, str):
                beats.append(
                    DirectorBeat(
                        id=f"beat-{index + 1}",
                        kind=BeatKind.SCIENCE,
                        visual=item,
                    )
                )
                continue
            if not isinstance(item, dict):
                continue
            kind_text = str(item.get("kind") or "science").strip().lower()
            try:
                kind = BeatKind(kind_text)
            except ValueError:
                kind = BeatKind.SCIENCE
            role = None
            if kind == BeatKind.EDITORIAL:
                role_text = str(item.get("role") or "lower_third").strip().lower()
                try:
                    role = EditorialRole(role_text)
                except ValueError:
                    role = EditorialRole.LOWER_THIRD
            duration = item.get("duration_s") or item.get("duration") or 8
            try:
                duration_s = float(duration)
            except (TypeError, ValueError):
                duration_s = 8.0
            beats.append(
                DirectorBeat(
                    id=str(item.get("id") or f"beat-{index + 1}"),
                    kind=kind,
                    role=role,
                    duration_s=max(0.5, duration_s),
                    visual=str(item.get("visual") or ""),
                    vo=str(item.get("vo") or item.get("narration") or ""),
                )
            )
    if not beats:
        beats = [
            DirectorBeat(id=f"scene-{index + 1}", kind=BeatKind.SCIENCE, visual=str(scene))
            for index, scene in enumerate(scenes)
        ]
    return beats


def coerce_director_plan(
    payload: Any,
    *,
    voiceover: bool = False,
    prompt: str = "",
) -> DirectorPlan:
    """Normalize provider structured output into a valid DirectorPlan object."""
    payload = _payload_from_structured_result(payload)
    if isinstance(payload, DirectorPlan):
        return clamp_plan_for_v1(payload, voiceover=voiceover)
    if isinstance(payload, str):
        data = extract_json_object(payload)
    elif isinstance(payload, dict):
        data = dict(payload)
    else:
        raise TypeError(f"Unsupported director-plan payload type: {type(payload)!r}")

    script = str(data.get("script") or "")
    if not script:
        raise ValueError("Director plan is missing the required script")

    title = str(data.get("title") or "Untitled animation")
    scenes = [str(item) for item in (data.get("scenes") or [])]
    dosage_raw = str(data.get("dosage") or MotionDosage.WRAPPER).strip().lower()
    try:
        dosage = MotionDosage(dosage_raw)
    except ValueError:
        dosage = MotionDosage.WRAPPER
    brief = _coerce_brief(data.get("brief"), title=title, prompt=prompt)
    beats = _coerce_beats(data.get("beats"), scenes)
    plan = DirectorPlan(
        title=title,
        script=script,
        scenes=scenes,
        brief=brief,
        dosage=dosage,
        beats=beats,
    )
    return clamp_plan_for_v1(plan, voiceover=voiceover)


def coerce_generated_code(payload: Any) -> GeneratedCode:
    """Normalize provider structured output into a valid GeneratedCode object."""
    payload = _payload_from_structured_result(payload)
    if isinstance(payload, GeneratedCode):
        return payload
    if isinstance(payload, str):
        data = extract_json_object(payload)
    elif isinstance(payload, dict):
        data = dict(payload)
    else:
        raise TypeError(f"Unsupported generated-code payload type: {type(payload)!r}")

    code = str(data.get("code") or "")
    imports = str(data.get("imports") or "from manim import *")
    scene_name = data.get("scene_name") or _extract_scene_name(code)
    if not scene_name:
        raise ValueError("Generated code is missing scene_name and no Scene subclass was found")

    explanation = data.get("explanation") or f"Animation scene implemented by {scene_name}."
    profile = data.get("render_profile") or RenderProfile.CORE
    return GeneratedCode(
        explanation=str(explanation),
        imports=imports,
        code=code,
        scene_name=str(scene_name),
        render_profile=RenderProfile(profile),
    )


def coerce_code_review_verdict(payload: Any) -> CodeReviewVerdict:
    """Normalize provider structured output into a valid CodeReviewVerdict object."""
    payload = _payload_from_structured_result(payload)
    if isinstance(payload, CodeReviewVerdict):
        return payload
    if isinstance(payload, str):
        data = extract_json_object(payload)
    elif isinstance(payload, dict):
        data = dict(payload)
    else:
        raise TypeError(f"Unsupported code-review payload type: {type(payload)!r}")

    issues_payload = data.get("issues") or []
    issues: list[ReviewIssue] = []
    for item in issues_payload:
        if isinstance(item, ReviewIssue):
            issues.append(item)
            continue
        if not isinstance(item, dict):
            continue
        issues.append(
            ReviewIssue(
                severity=str(item.get("severity") or "error"),
                message=str(item.get("message") or "Unspecified review issue"),
                timestamp_seconds=item.get("timestamp_seconds"),
            )
        )

    approved = bool(data.get("approved", False))
    summary = str(data.get("summary") or ("Approved" if approved else "Rejected"))
    return CodeReviewVerdict(approved=approved, summary=summary, issues=issues)
