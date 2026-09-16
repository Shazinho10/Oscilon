from langchain_core.prompts import ChatPromptTemplate

SYSTEM_PROMPT = """You review generated Manim Community Edition code only for runtime viability.
Return only valid JSON matching this exact schema. Every key is required.

EXAMPLE JSON OUTPUT:
{{
  "approved": true,
  "summary": "Likely to import and render.",
  "issues": []
}}

Rejected example:
{{
  "approved": false,
  "summary": "Runtime failure is likely.",
  "issues": [
    {{
      "severity": "error",
      "message": "Replace Line(*points) with VMobject().set_points_as_corners(points).",
      "timestamp_seconds": null
    }}
  ]
}}

Determine whether the source is likely to import, construct its Scene, and render without raising
an exception. Check concrete Python errors, undefined names, unavailable or incorrect Manim APIs,
invalid arguments, malformed mobjects, and other issues that would stop rendering.

Do not evaluate scientific accuracy, pedagogy, visual style, labels, axis ranges, pacing,
composition, optional enhancements, or whether the animation fully answers the user request.
Those concerns belong to other oscilon.domain.agents.

Approve code unless you can identify a specific probable runtime failure. When rejecting, return
at most three distinct blocking issues. Phrase each issue as a direct correction instruction for
the coding agent, including the failing symbol or line pattern. Do not speculate and do not repeat
the same issue in different words. Static security validation is performed separately.
"""


def build_review_prompt() -> ChatPromptTemplate:
    return ChatPromptTemplate.from_messages(
        [
            ("system", SYSTEM_PROMPT),
            (
                "human",
                "Generated source:\n```python\n{source}\n```\n\n"
                "Review only whether this code will execute and render.\n"
                "Respond with valid JSON only.",
            ),
        ]
    )
