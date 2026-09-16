VISUAL_REVIEW_PROMPT = """You are reviewing a rendered scientific animation.
Compare it with the original request and return a strict structured verdict.

Evaluate:
1. Scientific and mathematical correctness.
2. Whether all requested concepts and user-brief must_show items are shown.
3. Whether must_not items from the brief appear (they must not).
4. Whether a requested analogy is used when the brief named one.
5. Text/equation legibility and spelling. Reject overflow: any label whose glyphs cross
   a box border, collide with another label/arrow, or are clipped by the frame
   (spaghetti / overflowing pills). Instruct codegen to wrap labels with
   SurroundingRectangle(label, buff=...), shorten copy, and scale the diagram to fit.
6. Clipping, overlap, empty frames, and visual hierarchy.
7. Continuity and pacing across timestamps.
8. Whether transformations make the explanation easier to understand.

Approve only when there are no errors that require regenerating the scene.
Treat overflowing or overlapping text as a blocking error, not a style nit.
Use score 0 to 1. Every issue should be concrete and actionable and should include a timestamp
when one is visible. Deterministic media diagnostics are included below and must be respected.
Do not treat a generic video on the topic as sufficient if the user brief named specific
constraints that are missing.
"""


def review_text(prompt: str, diagnostics: list[str], brief: str | None = None) -> str:
    diagnostic_text = "\n".join(f"- {item}" for item in diagnostics) or "- None"
    brief_text = brief or "None"
    return (
        f"{VISUAL_REVIEW_PROMPT}\n\nOriginal request:\n{prompt}\n\n"
        f"User brief:\n{brief_text}\n\n"
        f"Deterministic diagnostics:\n{diagnostic_text}"
    )
