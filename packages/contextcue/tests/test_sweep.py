"""Constraint sweep: over every event, many emotions and every state combination,
the chosen strategy never breaks a hard constraint (cf. the paper's persona sweep)."""

from __future__ import annotations

import itertools

from contextcue import Engine, MemoryStore
from contextcue.seed import EVENTS, STATES

EMOTIONS = [None, "sadness", "grief", "joy", "boredom", "annoyance", "fear", "apprehension", "remorse", "love"]
STATE_SETS = [list(c) for r in range(0, 3) for c in itertools.combinations([s["id"] for s in STATES], r)]


def test_no_chosen_strategy_breaks_a_hard_constraint() -> None:
    engine = Engine(MemoryStore.from_seed())
    robot = engine.store.get_robot("aria")
    assert robot is not None
    n = 0
    for event, emotion, states in itertools.product([e["id"] for e in EVENTS], EMOTIONS, STATE_SETS):
        for declined in ([], ["walk"], ["music", "reading"]):
            d = engine.decide(
                {
                    "robot_id": "aria",
                    "event": {"type": event},
                    "user_emotion": emotion,
                    "robot_states": states,
                    "declined_activities": declined,
                }
            )
            n += 1
            if d.chosen is None:
                assert d.status == "no_feasible_strategy"
                continue
            c = d.chosen
            assert c.verdict != "excluded"
            assert c.type == "adaptive"
            assert c.target_activity not in declined
            limits = engine.store.query_limits(states, [c.id])
            assert all(lim.level != "complete" for lim in limits)
            strategy = engine.store.get_strategies([c.id])[c.id]
            assert set(strategy.required_capabilities) <= set(robot.capabilities)
    assert n > 1000
