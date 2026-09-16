from __future__ import annotations

from oscilon.domain.schemas import (
    WRAPPER_EDITORIAL_ROLES,
    BeatKind,
    DirectorBeat,
    DirectorPlan,
    EditorialRole,
    MotionDosage,
    UserBrief,
)

TITLE_MAX_SECONDS = 5.0
RECAP_MAX_SECONDS = 6.0
LOWER_THIRD_DEFAULT_SECONDS = 3.0
WRAPPER_EDITORIAL_SHARE = 0.25


def science_beats(plan: DirectorPlan) -> list[DirectorBeat]:
    return [beat for beat in plan.beats if beat.kind == BeatKind.SCIENCE]


def editorial_beats(plan: DirectorPlan) -> list[DirectorBeat]:
    return [beat for beat in plan.beats if beat.kind == BeatKind.EDITORIAL]


def format_brief_for_prompt(brief: UserBrief | None) -> str:
    if brief is None:
        return "None"
    lines = [
        f"topic: {brief.topic or '(inferred from request)'}",
        f"audience: {brief.audience or '(unspecified)'}",
        f"must_show: {'; '.join(brief.must_show) or '(none)'}",
        f"must_not: {'; '.join(brief.must_not) or '(none)'}",
        f"analogy: {brief.analogy or '(none)'}",
        f"given_facts: {'; '.join(brief.given_facts) or '(none)'}",
        f"emphasis: {brief.emphasis or '(none)'}",
        f"depth: {brief.depth.value}",
    ]
    return "\n".join(lines)


def format_science_beats_for_prompt(plan: DirectorPlan | None) -> str:
    beats = science_beats(plan) if plan else []
    if not beats:
        return "None; implement the director script as a single scientific scene."
    lines = []
    for beat in beats:
        lines.append(
            f"- [{beat.id}] {beat.duration_s:.1f}s "
            f"(t={beat.t0:.1f}-{beat.t1:.1f}): {beat.visual or beat.vo}"
        )
    return "\n".join(lines)


def brief_coverage_issues(plan: DirectorPlan) -> list[str]:
    """Return human-readable issues when beats ignore the user brief."""
    issues: list[str] = []
    haystack = " ".join(
        part.lower()
        for beat in plan.beats
        for part in (beat.visual, beat.vo, plan.script, plan.title)
        if part
    )
    for item in plan.brief.must_show:
        token = item.strip().lower()
        if token and token not in haystack:
            issues.append(f"must_show constraint was not mapped to a beat: {item}")
    for item in plan.brief.must_not:
        token = item.strip().lower()
        if token and token in haystack:
            issues.append(f"must_not constraint leaked into the plan: {item}")
    return issues


def _parse_role(value: object) -> EditorialRole | None:
    if value is None or value == "":
        return None
    text = str(value).strip().lower().replace("-", "_").replace(" ", "_")
    aliases = {
        "end_card": EditorialRole.RECAP,
        "endcard": EditorialRole.RECAP,
        "takeaway": EditorialRole.RECAP,
        "hook": EditorialRole.TITLE,
        "caption": EditorialRole.CAPTIONS,
        "statburst": EditorialRole.STAT,
        "myth_truth": EditorialRole.MYTH,
    }
    if text in aliases:
        return aliases[text]
    try:
        return EditorialRole(text)
    except ValueError:
        return EditorialRole.LOWER_THIRD


def stamp_timestamps(beats: list[DirectorBeat]) -> list[DirectorBeat]:
    cursor = 0.0
    stamped: list[DirectorBeat] = []
    for index, beat in enumerate(beats):
        duration = float(beat.duration_s)
        beat_id = beat.id or f"beat-{index + 1}"
        stamped.append(
            beat.model_copy(
                update={
                    "id": beat_id,
                    "t0": cursor,
                    "t1": cursor + duration,
                    "duration_s": duration,
                }
            )
        )
        cursor += duration
    return stamped


def clamp_plan_for_v1(plan: DirectorPlan, *, voiceover: bool = False) -> DirectorPlan:
    """Keep the interleaved beat order but only realize wrapper-capable chrome."""
    dosage = plan.dosage
    if dosage in {MotionDosage.MIXED, MotionDosage.HEAVY}:
        dosage = MotionDosage.WRAPPER
    if voiceover and dosage == MotionDosage.NONE:
        dosage = MotionDosage.WRAPPER

    beats = list(plan.beats)
    if not beats and plan.scenes:
        beats = [
            DirectorBeat(
                id=f"scene-{index + 1}",
                kind=BeatKind.SCIENCE,
                visual=str(scene),
                duration_s=8,
            )
            for index, scene in enumerate(plan.scenes)
        ]

    clamped: list[DirectorBeat] = []
    for beat in beats:
        if beat.kind == BeatKind.SCIENCE:
            clamped.append(beat.model_copy(update={"role": None}))
            continue
        role = beat.role or _parse_role(None)
        if role is None or role not in WRAPPER_EDITORIAL_ROLES:
            role = EditorialRole.LOWER_THIRD
        duration = beat.duration_s
        if role == EditorialRole.TITLE:
            duration = min(duration, TITLE_MAX_SECONDS)
        elif role == EditorialRole.RECAP:
            duration = min(duration, RECAP_MAX_SECONDS)
        elif role == EditorialRole.LOWER_THIRD:
            duration = min(duration, LOWER_THIRD_DEFAULT_SECONDS)
        clamped.append(beat.model_copy(update={"role": role, "duration_s": duration}))

    if dosage == MotionDosage.WRAPPER:
        has_title = any(
            beat.kind == BeatKind.EDITORIAL and beat.role == EditorialRole.TITLE
            for beat in clamped
        )
        has_recap = any(
            beat.kind == BeatKind.EDITORIAL and beat.role == EditorialRole.RECAP
            for beat in clamped
        )
        if not has_title:
            clamped.insert(
                0,
                DirectorBeat(
                    id="title",
                    kind=BeatKind.EDITORIAL,
                    role=EditorialRole.TITLE,
                    duration_s=4,
                    visual=plan.title or "Oscilon",
                    vo="",
                ),
            )
        if not has_recap:
            clamped.append(
                DirectorBeat(
                    id="recap",
                    kind=BeatKind.EDITORIAL,
                    role=EditorialRole.RECAP,
                    duration_s=5,
                    visual=plan.title or "Takeaway",
                    vo="",
                ),
            )
        science_runtime = sum(
            beat.duration_s for beat in clamped if beat.kind == BeatKind.SCIENCE
        )
        editorial_runtime = sum(
            beat.duration_s for beat in clamped if beat.kind == BeatKind.EDITORIAL
        )
        limit = max(
            science_runtime * WRAPPER_EDITORIAL_SHARE,
            TITLE_MAX_SECONDS + RECAP_MAX_SECONDS,
        )
        if science_runtime > 0 and editorial_runtime > limit:
            scale = limit / editorial_runtime
            reduced: list[DirectorBeat] = []
            for beat in clamped:
                if beat.kind != BeatKind.EDITORIAL:
                    reduced.append(beat)
                    continue
                reduced.append(
                    beat.model_copy(
                        update={"duration_s": max(0.8, beat.duration_s * scale)}
                    )
                )
            clamped = reduced

    stamped = stamp_timestamps(clamped)
    scenes = [beat.visual or beat.vo or beat.id for beat in stamped]
    brief = plan.brief
    if not brief.topic:
        brief = brief.model_copy(update={"topic": plan.title})
    return plan.model_copy(
        update={
            "dosage": dosage,
            "beats": stamped,
            "scenes": scenes or list(plan.scenes),
            "brief": brief,
        }
    )


def should_wrap_plan(plan: DirectorPlan | None, *, voiceover: bool) -> bool:
    if voiceover:
        return True
    if plan is None:
        return False
    return plan.dosage != MotionDosage.NONE


def build_wrapper_props(
    plan: DirectorPlan,
    *,
    science_path: str,
    science_duration_seconds: float,
    caption_script: str | None = None,
) -> dict:
    title_beat = next(
        (
            beat
            for beat in plan.beats
            if beat.kind == BeatKind.EDITORIAL and beat.role == EditorialRole.TITLE
        ),
        None,
    )
    recap_beat = next(
        (
            beat
            for beat in reversed(plan.beats)
            if beat.kind == BeatKind.EDITORIAL and beat.role == EditorialRole.RECAP
        ),
        None,
    )
    science = science_beats(plan)
    science_origin = science[0].t0 if science else 0.0
    lower_thirds: list[dict[str, float | str]] = []
    pending_label: str | None = None
    for beat in plan.beats:
        if beat.kind == BeatKind.EDITORIAL and beat.role == EditorialRole.LOWER_THIRD:
            pending_label = beat.visual or beat.vo
            continue
        if beat.kind == BeatKind.SCIENCE and pending_label:
            lower_thirds.append(
                {
                    "text": pending_label,
                    "startSeconds": max(0.0, beat.t0 - science_origin),
                    "durationSeconds": min(LOWER_THIRD_DEFAULT_SECONDS, beat.duration_s),
                }
            )
            pending_label = None

    captions: list[dict[str, float | str]] = []
    if caption_script:
        captions.append(
            {
                "text": caption_script,
                "startSeconds": 0.0,
                "endSeconds": max(science_duration_seconds, 1.0),
            }
        )

    return {
        "title": plan.title or (title_beat.visual if title_beat else "Oscilon"),
        "hook": (title_beat.visual or title_beat.vo) if title_beat else plan.title,
        "takeaway": (recap_beat.visual or recap_beat.vo) if recap_beat else plan.title,
        "sciencePath": science_path,
        "scienceDurationSeconds": float(science_duration_seconds),
        "titleDurationSeconds": float(title_beat.duration_s) if title_beat else 4.0,
        "endCardDurationSeconds": float(recap_beat.duration_s) if recap_beat else 5.0,
        "lowerThirds": lower_thirds,
        "captions": captions,
    }
