"""Determinism: same context and graph -> byte-identical decisions."""

from __future__ import annotations

import pytest

from contextcue import Engine, MemoryStore
from contextcue.demo import SCENARIOS
from contextcue.graph import GraphDocument
from contextcue.store.base import GraphStore
from helpers import ctx

CONTEXTS = [s.context for s in SCENARIOS] + [
    ctx("user_requests_help", user_emotion="grief", robot_states=["limited_mobility", "low_battery"]),
    ctx("user_expresses_loneliness", user_emotion="remorse", declined_activities=["music", "walk"]),
    ctx("family_visit_cancelled", user_preferences=[{"strategy_kind": "suggestion", "strength": "dislike"}]),
]


@pytest.mark.parametrize("context", CONTEXTS)
def test_same_input_twice_gives_byte_identical_decisions(engine: Engine, context: dict[str, object]) -> None:
    assert engine.decide(context).to_json() == engine.decide(context).to_json()


@pytest.mark.parametrize("context", CONTEXTS)
def test_fresh_engine_and_store_give_the_same_bytes(context: dict[str, object], seed_doc: GraphDocument) -> None:
    a = Engine(MemoryStore(seed_doc)).decide(context).to_json()
    b = Engine(MemoryStore.from_seed()).decide(context).to_json()
    assert a == b


def test_list_order_in_the_input_does_not_matter(engine: Engine) -> None:
    a = ctx(
        "user_expresses_boredom",
        robot_states=["low_battery", "limited_mobility"],
        declined_activities=["walk", "music"],
        user_preferences=[
            {"activity": "reading", "strength": "dislike"},
            {"strategy_kind": "reminder", "strength": "avoid"},
        ],
    )
    b = ctx(
        "user_expresses_boredom",
        robot_states=["limited_mobility", "low_battery", "low_battery"],
        declined_activities=["music", "walk"],
        user_preferences=[
            {"strategy_kind": "reminder", "strength": "avoid"},
            {"activity": "reading", "strength": "dislike"},
        ],
    )
    assert engine.decide(a).to_json() == engine.decide(b).to_json()


def test_canonical_json_is_sorted_and_compact(engine: Engine) -> None:
    text = engine.decide(CONTEXTS[0]).to_json()
    assert ", " not in text[:200] and ": " not in text[:200]
    assert text.startswith('{"alternatives":')


@pytest.mark.neo4j
@pytest.mark.parametrize("context", CONTEXTS)
def test_neo4j_and_memory_stores_agree(
    neo4j_store: GraphStore, seed_doc: GraphDocument, context: dict[str, object]
) -> None:
    assert Engine(neo4j_store).decide(context).to_json() == Engine(MemoryStore(seed_doc)).decide(context).to_json()
