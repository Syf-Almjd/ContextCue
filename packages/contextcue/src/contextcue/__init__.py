"""ContextCue: a deterministic decision engine for social robots.

Given a structured context (what happened, the user's emotion, the robot's
state), it chooses a communication strategy from an ontology-grounded knowledge
graph and explains the choice. It does no language processing and calls no LLM.

    >>> from contextcue import Engine, MemoryStore
    >>> engine = Engine(MemoryStore.from_seed())
    >>> decision = engine.decide({
    ...     "robot_id": "aria",
    ...     "event": {"type": "user_requests_help"},
    ...     "user_emotion": "sadness",
    ... })
    >>> decision.chosen.id
    'guide_step_by_step'
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from contextcue._version import __version__
from contextcue.engine import DECLINE_EVENT_TYPE, ORDERING_KEYS, Engine, Judge
from contextcue.models import (
    Candidate,
    Context,
    ContextChanges,
    Decision,
    EventInput,
    ExperienceInput,
    ExperienceRecorded,
    Explanation,
    JudgeVerdict,
    RobotStateResult,
    RobotStateUpdate,
    RuleFiring,
    UserPreference,
    WhatIf,
)
from contextcue.store import GraphStore, MemoryStore, Neo4jStore, StoreNotEmptyError, UnknownEntityError, open_store


def decide(
    context: Context | Mapping[str, Any],
    *,
    store: GraphStore | None = None,
    judge: Judge | None = None,
) -> Decision:
    """Decide for ``context``. Without ``store``, a fresh in-memory copy of the seed is used."""
    return Engine(store if store is not None else MemoryStore.from_seed()).decide(context, judge=judge)


__all__ = [
    "DECLINE_EVENT_TYPE",
    "ORDERING_KEYS",
    "Candidate",
    "Context",
    "ContextChanges",
    "Decision",
    "Engine",
    "EventInput",
    "ExperienceInput",
    "ExperienceRecorded",
    "Explanation",
    "GraphStore",
    "Judge",
    "JudgeVerdict",
    "MemoryStore",
    "Neo4jStore",
    "RobotStateResult",
    "RobotStateUpdate",
    "RuleFiring",
    "StoreNotEmptyError",
    "UnknownEntityError",
    "UserPreference",
    "WhatIf",
    "__version__",
    "decide",
    "open_store",
]
