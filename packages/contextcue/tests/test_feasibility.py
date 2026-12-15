"""Feasibility: hard exclusions, caution flags, and the right to decline."""

from __future__ import annotations

import pytest

from contextcue import Engine, UserPreference
from contextcue.feasibility import caution_severity, evaluate, verdict
from contextcue.store.base import LimitRecord, RobotRecord, StrategyRecord
from helpers import ctx

ROBOT = RobotRecord("aria", "Aria", "assistive_companion", "warm", ("display", "mobility", "speech"), ())


def strat(**kw: object) -> StrategyRecord:
    base: dict[str, object] = dict(
        id="s",
        name="S",
        description="d",
        kind="suggestion",
        focus="problem",
        type="adaptive",
        target_activity="walk",
        required_capabilities=("speech",),
        serves=(),
    )
    base.update(kw)
    return StrategyRecord(**base)  # type: ignore[arg-type]


def run(s: StrategyRecord, **kw: object) -> list:  # type: ignore[type-arg]
    args: dict[str, object] = {"robot": ROBOT, "limits": [], "declined": [], "preferences": []}
    args.update(kw)
    return evaluate(s, **args)  # type: ignore[arg-type]


def test_feasible_by_default() -> None:
    assert verdict(run(strat())) == "feasible"


def test_maladaptive_is_excluded() -> None:
    f = run(strat(type="maladaptive"))
    assert [x.rule for x in f] == ["maladaptive"] and verdict(f) == "excluded"


def test_missing_capability_is_excluded() -> None:
    f = run(strat(required_capabilities=("speech", "gesture")))
    assert f[0].rule == "missing_capability" and "gesture" in f[0].detail


@pytest.mark.parametrize(
    ("level", "expected", "severity"),
    [
        ("complete", "excluded", 0),
        ("significant", "caution", 2),
        ("partial", "caution", 1),
    ],
)
def test_state_limits(level: str, expected: str, severity: int) -> None:
    f = run(strat(), limits=[LimitRecord("low_battery", "s", level)])
    assert verdict(f) == expected
    assert caution_severity(f) == severity
    assert f[0].source is not None and f[0].source.id == "low_battery"


def test_declined_activity_is_excluded() -> None:
    f = run(strat(target_activity="gardening"), declined=["gardening"])
    assert [x.rule for x in f] == ["right_to_decline"]
    assert verdict(run(strat(target_activity="walk"), declined=["gardening"])) == "feasible"


def test_user_preferences() -> None:
    avoid = UserPreference(activity="walk", strength="avoid")
    dislike = UserPreference(strategy_kind="suggestion", strength="dislike")
    assert verdict(run(strat(), preferences=[avoid])) == "excluded"
    f = run(strat(), preferences=[dislike])
    assert verdict(f) == "caution" and caution_severity(f) == 1


def test_every_firing_is_recorded_in_rule_order() -> None:
    f = run(
        strat(type="maladaptive", required_capabilities=("gesture",), target_activity="gardening"),
        limits=[LimitRecord("low_battery", "s", "complete")],
        declined=["gardening"],
        preferences=[UserPreference(activity="gardening", strength="avoid")],
    )
    assert [x.rule for x in f] == [
        "maladaptive",
        "missing_capability",
        "state_limit",
        "right_to_decline",
        "user_preference",
    ]


def test_preference_needs_exactly_one_target() -> None:
    with pytest.raises(ValueError):
        UserPreference(strength="avoid")
    with pytest.raises(ValueError):
        UserPreference(activity="walk", strategy_kind="reminder", strength="avoid")


# through the engine -----------------------------------------------------------------


def test_low_battery_hard_excludes_and_cautions(engine: Engine) -> None:
    d = engine.decide(ctx("user_expresses_boredom", user_emotion="boredom", robot_states=["low_battery"]))
    by_id = {c.id: c for c in d.alternatives}
    assert by_id["suggest_walk"].verdict == "excluded"
    assert by_id["suggest_gardening"].verdict == "excluded"
    assert by_id["suggest_music"].verdict == "caution"
    assert by_id["suggest_music"].cautions[0].level == "partial"
    assert d.chosen is not None and d.chosen.verdict == "feasible"


def test_decline_constraint_never_pushes_the_declined_activity(engine: Engine) -> None:
    d = engine.decide(ctx("user_declines_activity", target_activity="gardening", user_emotion="annoyance"))
    assert d.chosen is not None
    assert d.chosen.target_activity != "gardening"
    garden = next(c for c in d.alternatives if c.id == "suggest_gardening")
    assert garden.verdict == "excluded" and garden.exclusions[0].rule == "right_to_decline"
    assert "gardening" in d.trace.resolved.declined_activities


def test_decline_from_earlier_in_the_session(engine: Engine) -> None:
    # Bored, no battery problem: a walk would win, but the user declined it earlier.
    free = engine.decide(ctx("user_expresses_boredom", user_emotion="boredom"))
    assert free.chosen is not None and free.chosen.id == "suggest_walk"
    d = engine.decide(ctx("user_expresses_boredom", user_emotion="boredom", declined_activities=["walk"]))
    assert d.chosen is not None and d.chosen.target_activity != "walk"


def test_decline_holds_for_every_event_and_emotion(engine: Engine) -> None:
    events = ["user_requests_help", "user_expresses_boredom", "user_expresses_sadness", "user_accepts_activity"]
    for activity in ["gardening", "walk", "music", "reading", "memory_game", "video_call_family"]:
        for event in events:
            for emotion in ["sadness", "boredom", "joy", None]:
                d = engine.decide(ctx(event, user_emotion=emotion, declined_activities=[activity]))
                if d.chosen:
                    assert d.chosen.target_activity != activity, (activity, event, emotion)
