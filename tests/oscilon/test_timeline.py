from oscilon.domain.agents.structured import coerce_director_plan
from oscilon.domain.schemas import (
    BeatKind,
    DirectorBeat,
    DirectorPlan,
    EditorialRole,
    MotionDosage,
    UserBrief,
)
from oscilon.domain.timeline import (
    brief_coverage_issues,
    build_wrapper_props,
    clamp_plan_for_v1,
    science_beats,
)


def test_coerce_director_plan_accepts_legacy_title_script_scenes() -> None:
    plan = coerce_director_plan(
        {
            "title": "Sine wave",
            "script": "Show a wave moving.",
            "scenes": ["A transverse wave on a string"],
        }
    )
    assert plan.title == "Sine wave"
    assert plan.dosage == MotionDosage.WRAPPER
    assert science_beats(plan)
    assert any(beat.role == EditorialRole.TITLE for beat in plan.beats)


def test_coerce_clamps_mixed_dosage_and_insert_roles_to_wrapper() -> None:
    plan = coerce_director_plan(
        {
            "title": "Newton",
            "script": "Action and reaction.",
            "dosage": "mixed",
            "brief": {"topic": "Newton 3", "must_show": ["skateboard"]},
            "beats": [
                {
                    "id": "open",
                    "kind": "editorial",
                    "role": "title",
                    "duration_s": 8,
                    "visual": "Newton's third law",
                },
                {
                    "id": "stat",
                    "kind": "editorial",
                    "role": "stat",
                    "duration_s": 6,
                    "visual": "F = -F",
                },
                {
                    "id": "science",
                    "kind": "science",
                    "duration_s": 20,
                    "visual": "Two skateboards push apart",
                },
            ],
        }
    )
    assert plan.dosage == MotionDosage.WRAPPER
    editorial_roles = {beat.role for beat in plan.beats if beat.kind == BeatKind.EDITORIAL}
    assert EditorialRole.STAT not in editorial_roles
    assert EditorialRole.LOWER_THIRD in editorial_roles
    title = next(beat for beat in plan.beats if beat.role == EditorialRole.TITLE)
    assert title.duration_s <= 5


def test_brief_coverage_detects_missing_must_show_and_must_not_leak() -> None:
    plan = DirectorPlan(
        title="Newton",
        script="Bowling balls collide.",
        brief=UserBrief(
            topic="Newton",
            must_show=["skateboard"],
            must_not=["bowling"],
        ),
        beats=[
            DirectorBeat(kind=BeatKind.SCIENCE, visual="Bowling balls collide", duration_s=8),
        ],
    )
    issues = brief_coverage_issues(plan)
    assert any("must_show" in item for item in issues)
    assert any("must_not" in item for item in issues)


def test_clamp_assigns_monotonic_timestamps() -> None:
    plan = clamp_plan_for_v1(
        DirectorPlan(
            title="Wave",
            script="A wave.",
            dosage=MotionDosage.WRAPPER,
            beats=[
                DirectorBeat(kind=BeatKind.SCIENCE, visual="wave", duration_s=10),
            ],
        )
    )
    assert plan.beats[0].t0 == 0
    for previous, current in zip(plan.beats, plan.beats[1:], strict=False):
        assert current.t0 == previous.t1


def test_wrapper_props_place_lower_thirds_on_science_clock() -> None:
    plan = clamp_plan_for_v1(
        DirectorPlan(
            title="Maxwell",
            script="Four equations.",
            dosage=MotionDosage.WRAPPER,
            beats=[
                DirectorBeat(
                    kind=BeatKind.EDITORIAL,
                    role=EditorialRole.TITLE,
                    duration_s=4,
                    visual="Four equations",
                ),
                DirectorBeat(
                    kind=BeatKind.EDITORIAL,
                    role=EditorialRole.LOWER_THIRD,
                    duration_s=3,
                    visual="Gauss’s law",
                ),
                DirectorBeat(kind=BeatKind.SCIENCE, duration_s=12, visual="Gaussian surface"),
                DirectorBeat(
                    kind=BeatKind.EDITORIAL,
                    role=EditorialRole.RECAP,
                    duration_s=5,
                    visual="One theory",
                ),
            ],
        )
    )
    props = build_wrapper_props(
        plan,
        science_path="/input/science.mp4",
        science_duration_seconds=12,
    )
    assert props["title"] == "Maxwell"
    assert props["lowerThirds"][0]["text"] == "Gauss’s law"
    assert props["lowerThirds"][0]["startSeconds"] == 0
    assert props["sciencePath"] == "/input/science.mp4"
