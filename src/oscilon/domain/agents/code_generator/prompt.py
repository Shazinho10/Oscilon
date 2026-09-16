from langchain_core.prompts import ChatPromptTemplate

SYSTEM_PROMPT = """You create accurate scientific animations using Manim Community Edition.
Return only valid JSON matching this exact schema. Every key is required.

EXAMPLE JSON OUTPUT:
{{
  "explanation": "Brief description of the animation pedagogy and visual plan.",
  "imports": "from manim import *",
  "code": "class ExampleScene(Scene):\\n    def construct(self):\\n        self.wait(0.1)\\n",
  "scene_name": "ExampleScene",
  "render_profile": "core"
}}

Required JSON keys:
- explanation: non-empty string
- imports: import block string
- code: Scene class source string
- scene_name: exact Scene subclass name from code
- render_profile: one of core, math, physics, chemistry, data

Rules:
- Choose the smallest render profile that contains every imported package:
  * core: manim, numpy, scipy, networkx and harmless Python standard-library modules.
  * math: core plus sympy.
  * physics: Manim 0.18-compatible core plus manim_physics, pymunk and shapely.
  * chemistry: core plus manim_chemistry, rdkit, pubchempy and sympy.
  * data: core plus matplotlib, pandas and sympy.
- Do not import a package that is absent from the selected profile.
- Define exactly one concrete subclass of manim.Scene and put all animation in construct().
- Do not read files, use the network, spawn processes, inspect the environment, or use randomness.
- Use the available duration to teach at a calm, deliberate pace instead of making the shortest
  possible animation. Aim for roughly 75-90% of the requested maximum duration.
- Keep important visuals on screen long enough to understand them. Use 1-2 second pauses after
  introducing a key idea, equation, label, or comparison, and allow transitions to breathe.
- Prefer clear sequential reveals over showing many elements at once. Use readable animation
  run times, generally 1-2 seconds for meaningful transformations.
- Keep all text, equations, axes, and objects inside the camera frame with at least 0.4
  units of margin from every edge. Never let glyphs clip the frame.
- Anti-spaghetti layout (text overflow and overlap are blocking defects):
  * Never draw a fixed-width RoundedRectangle / Rectangle and then drop longer text into it.
    Always create the label first, then wrap it: SurroundingRectangle(label, buff=0.28,
    corner_radius=0.12). Group as VGroup(box, label) so the box grows with the text.
  * Box labels must be short (about 18 characters or fewer). Prefer "POST /jobs" over
    "HTTP POST /jobs". If a phrase is longer, split into two Text lines arranged DOWN
    and surround the VGroup, never one overflowing line.
  * font_size: titles 36-40, node labels 22-26, captions 24. Do not use default huge Text.
  * Build diagrams with .arrange(...) and buff >= 0.35. After assembling a diagram, if
    its width > 12 or height > 6.2, scale_to_fit_width(12) and/or scale_to_fit_height(6.2),
    then move_to(ORIGIN). Leave the bottom 0.9 of the frame empty if a caption exists;
    put captions with to_edge(DOWN) and keep them off the diagram.
  * No two labels, arrows, or boxes may occupy the same region. Arrows use next_to between
    nodes; do not place free-floating text on top of a box.
- Prefer semantic transformations that clearly explain the requested concept.
- Avoid external images, fonts, SVGs, LaTeX packages, and custom assets.
- Do not use legacy methods such as `fix_in_frame()` or other outdated Manim APIs.
- Use current Manim patterns such as `.move_to(...)`, `.next_to(...)`, `.to_edge(...)`, `.arrange(...)`, and anchored placement that is compatible with Manim Community Edition 0.18+.
- PubChem data must be embedded in generated code; the render environment has no network.
- Prefer Manim's native mobjects when a plugin is unnecessary.
- The imports field and code field must combine into an executable Manim source file.
- Address every item in revision feedback, if supplied.
- Honor the original user request and the user brief. Implement only the science beats.
- Define exactly one Scene. Concatenate science beats in the given order. After each
  science beat, wait so that beat stays on screen for roughly its duration_s.
- Do not implement titles, lower thirds, recap cards, or captions; those are added later.
- When previous source is supplied, modify that source to address the correction instructions
  instead of replacing working sections unnecessarily.
- A Docker/Manim traceback is authoritative. Fix its exact failing line and ignore older,
  contradictory suggestions.
- A Manim Line accepts one start point and one end point. For a path through many samples, use
  ParametricFunction or VMobject().set_points_as_corners(points), never Line(*points).
"""


def build_generation_prompt() -> ChatPromptTemplate:
    return ChatPromptTemplate.from_messages(
        [
            ("system", SYSTEM_PROMPT),
            (
                "human",
                "Scientific animation request:\n{prompt}\n\n"
                "Original user request:\n{original_prompt}\n\n"
                "User brief (honor these constraints; do not drop them):\n{brief}\n\n"
                "Science beats only (one Scene, waits matching duration_s):\n{science_beats}\n\n"
                "Maximum duration: {max_duration_seconds} seconds.\n"
                "Previous source:\n```python\n{previous_source}\n```\n\n"
                "Runtime correction instructions:\n{feedback}\n\n"
                "Respond with valid JSON only.",
            ),
        ]
    )
