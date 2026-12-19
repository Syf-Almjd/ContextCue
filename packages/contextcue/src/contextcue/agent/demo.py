"""Demo scenarios for the agent layer, and a scripted LLM that answers them offline.

With ``--live`` (and ``GEMINI_API_KEY`` set) the same sentences go to Gemini; by
default a scripted LLM plays the model, so the demo runs anywhere.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from contextcue.agent.llm import ScriptedLLM
from contextcue.agent.pipeline import AgentTurn


@dataclass(frozen=True)
class Scenario:
    title: str
    text: str
    robot_states: list[str] | None = None
    observations: list[str] = field(default_factory=list)
    # What the scripted LLM answers for each step.
    extraction: dict[str, Any] = field(default_factory=dict)
    choice: str | None = None
    rationale: str = ""
    reply: str = ""
    explanation: str = ""


SCENARIOS: list[Scenario] = [
    Scenario(
        title="The user forgot the morning pill",
        text="Oh no, the pill this morning... I completely forgot about it.",
        extraction={
            "event_type": "user_missed_medication",
            "target_activity": "medication",
            "user_emotion": "apprehension",
            "declined_activities": [],
            "appraisal": {
                "goal_effects": [{"goal": "goal_well_being", "effect": "hinders", "degree": "strong"}],
                "prospect": "future",
                "likelihood": "medium",
                "user_fortune": "bad",
                "user_fortune_degree": "moderate",
                "agent": "user",
                "standards": [{"standard": "user_cares_for_health", "verdict": "violates", "degree": "slight"}],
            },
            "reading": "The user skipped a dose and is worried; their health may suffer if it is not taken.",
        },
        choice="remind_medication",
        rationale="My fear is about the user's health in the next hours, so the most useful thing is a gentle "
        "reminder; the slight reproach must not turn into blame.",
        reply="Don't worry, it happens. Shall we take it now, with a glass of water?",
        explanation="I reminded you because missing a dose can affect your health, and looking after your "
        "well-being is my main goal. I kept it gentle: forgetting is normal.",
    ),
    Scenario(
        title="A family visit was cancelled",
        text="My daughter just called, she can't come on Sunday anymore.",
        extraction={
            "event_type": "family_visit_cancelled",
            "target_activity": None,
            "user_emotion": "sadness",
            "declined_activities": [],
            "appraisal": {
                "goal_effects": [{"goal": "goal_social_engagement", "effect": "hinders", "degree": "strong"}],
                "prospect": "current",
                "user_fortune": "bad",
                "user_fortune_degree": "strong",
                "agent": "environment",
                "standards": [],
            },
            "reading": "The user was looking forward to the visit and is sad that it was cancelled.",
        },
        choice="suggest_video_call_family",
        rationale="I feel sorry for the user and their social engagement is hindered; a video call keeps the "
        "contact with the daughter alive, and it was accepted in a similar situation before.",
        reply="I'm sorry, I know you were waiting for her. Would you like to call her on video, just to say hello?",
        explanation="I suggested a video call because the visit mattered to you and keeping in touch with your "
        "family is one of my goals. Last time a call helped in a similar moment.",
    ),
    Scenario(
        title="The user says no to gardening while the battery is low",
        text="No thanks, I don't feel like gardening today.",
        robot_states=["low_battery"],
        extraction={
            "event_type": "user_declines_activity",
            "target_activity": "gardening",
            "user_emotion": "annoyance",
            "declined_activities": ["gardening"],
            "appraisal": {
                "goal_effects": [],
                "prospect": "current",
                "user_fortune": "neutral",
                "agent": "user",
                "standards": [{"standard": "respect_user_autonomy", "verdict": "upholds", "degree": "moderate"}],
            },
            "reading": "The user does not want to garden today and is a little annoyed by the suggestion.",
        },
        choice="acknowledge_choice",
        rationale="Saying no is the user's right and I appraise it as legitimate; acknowledging it without "
        "pressure is the best fit.",
        reply="Of course, no problem. Just tell me if you feel like doing something later.",
        explanation="You said no, and that is your choice to make, so I did not insist. I also avoided "
        "suggesting a walk, because my battery is low.",
    ),
]


def scripted_llm() -> ScriptedLLM:
    """A scripted LLM that answers the three demo scenarios."""
    by_text = {s.text: s for s in SCENARIOS}

    def find(prompt: str) -> Scenario:
        for text, scenario in by_text.items():
            if text in prompt:
                return scenario
        for scenario in SCENARIOS:
            if scenario.extraction.get("reading", "") in prompt:
                return scenario
        raise KeyError("the scripted LLM only knows the demo scenarios")

    def handler(task: str, system: str, prompt: str) -> dict[str, Any]:
        s = find(prompt)
        if task == "extract":
            return s.extraction
        if task == "select":
            return {"strategy": s.choice, "rationale": s.rationale}
        return {"reply": s.reply, "explanation": s.explanation}

    return ScriptedLLM(handler, name="scripted-demo")


def render(turn: AgentTurn, title: str) -> str:
    """A readable report of one turn."""
    out = [f"== {title}", f'  user said      : "{turn.text}"']
    if turn.extraction:
        out.append(f"  reading (LLM)  : {turn.extraction.reading}")
        out.append(f"  event          : {turn.context.event.type}   user emotion: {turn.context.user_emotion}")
    if turn.appraisal:
        out.append("  OCC appraisal  :")
        for e in turn.appraisal.emotions:
            out.append(f"    {e.type:<13} {e.intensity:<6} -> {e.plutchik:<12} because {e.because}")
        for n in turn.appraisal.notes:
            out.append(f"    note: {n}")
    elicits = turn.decision.trace.resolved.robot_emotion
    out.append(f"  robot emotion  : {elicits.id if elicits else None} (source: {turn.robot_emotion_source})")
    excluded = [c for c in turn.decision.alternatives if c.verdict == "excluded"]
    for c in excluded:
        out.append(f"  excluded       : {c.id:<26} {'; '.join(f.detail for f in c.exclusions)}")
    if turn.selection:
        out.append(f"  shortlist      : {', '.join(turn.selection.shortlist)} (engine rank order)")
        out.append(f"  chosen         : {turn.selection.strategy} (by {turn.selection.chosen_by})")
        out.append(f"  rationale      : {turn.selection.rationale}")
    out.append(f'  robot says     : "{turn.reply}"')
    out.append(f"  explanation    : {turn.explanation}")
    return "\n".join(out)
