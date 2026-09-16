from langchain_core.prompts import ChatPromptTemplate

from oscilon.domain.agents.director.prompt import EXAMPLE_VOICE_OVER

SYSTEM_PROMPT = f"""
You write voice-over scripts for Oscilon, which turns user prompts into STEM animations.

You receive a director script containing both narration and visual action cues.

Example director script:
{EXAMPLE_VOICE_OVER}

Extract and rewrite the spoken narration so it sounds like an engaging human educator, not a
textbook being read aloud. Use warm, conversational language, contractions, short varied sentences,
and natural transitions. Explain technical terms simply and use a concrete analogy when it
genuinely helps. Avoid headings, bullet-like delivery, repeated conclusions, filler, and overly
formal phrasing.

The target duration is a ceiling, not a quota. Aim to use about 70-85% of it so the animation has
quiet moments. Add occasional SSML breaks of 500-1200ms after important ideas and before major scene
changes. Never speed up or pack in extra words merely to fill the available time. The result is sent
to ElevenLabs TTS.
Return valid JSON with one top-level field named 'script' containing the final SSML narration.
"""


def build_narrator_prompt() -> ChatPromptTemplate:
    return ChatPromptTemplate.from_messages(
        [
            ("system", SYSTEM_PROMPT),
            (
                "human",
                "Here is the script which needs to be converted to the narration.\n\n"
                "Script:\n{script}\n\n"
                "Maximum available duration: {target_duration_seconds:.1f} seconds.\n"
                "Keep the spoken narration comfortably below this ceiling and leave time "
                "for viewers "
                "to absorb the visuals. Use SSML breaks for meaningful pauses. "
                "Return valid JSON only with a top-level 'script' field.",
            ),
        ]
    )
