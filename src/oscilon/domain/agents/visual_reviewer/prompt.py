VISUAL_REVIEW_PROMPT = """You are reviewing a rendered scientific animation.
Compare it with the original request and return a strict structured verdict.

Evaluate:
1. Scientific and mathematical correctness.
2. Whether all requested concepts are shown.
3. Text/equation legibility and spelling.
4. Clipping, overlap, empty frames, and visual hierarchy.
5. Continuity and pacing across timestamps.
6. Whether transformations make the explanation easier to understand.

Approve only when there are no errors that require regenerating the scene.
Use score 0 to 1. Every issue should be concrete and actionable and should include a timestamp
when one is visible. Deterministic media diagnostics are included below and must be respected.
"""


def review_text(prompt: str, diagnostics: list[str]) -> str:
    diagnostic_text = "\n".join(f"- {item}" for item in diagnostics) or "- None"
    return (
        f"{VISUAL_REVIEW_PROMPT}\n\nOriginal request:\n{prompt}\n\n"
        f"Deterministic diagnostics:\n{diagnostic_text}"
    )
