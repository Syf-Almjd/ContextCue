"""Phase 2: the synthetic seed populates the graph."""

from __future__ import annotations

import pytest

from contextcue.graph import GraphDocument
from contextcue.seed import ROBOT_ID, seed_graph
from contextcue.store import MemoryStore, StoreNotEmptyError
from contextcue.store.base import GraphStore


def test_seed_is_valid_and_stable(seed_doc: GraphDocument) -> None:
    assert seed_graph() == seed_doc


def test_seed_contents(seed_doc: GraphDocument) -> None:
    c = seed_doc.counts()
    assert c["Robot"] == 1
    assert c["Emotion"] == 32  # Plutchik, as in the previous assignment
    assert c["Goal"] == 3
    assert c["Event"] >= 8
    assert c["CommunicationStrategy"] >= 20
    assert c["RobotState"] >= 5
    assert c["Experience"] >= 10
    assert c["INTENSITY_OF"] == 16 and c["COMPOSED_OF"] == 16 and c["HAS_OPPOSITE"] == 8


def test_every_adaptive_strategy_serves_a_goal(seed_doc: GraphDocument) -> None:
    serves = {r.start for r in seed_doc.relationships if r.type == "SERVES"}
    for n in seed_doc.nodes:
        if n.label == "CommunicationStrategy":
            assert (n.id in serves) == (n.properties["type"] == "adaptive"), n.id


def test_seed_populates_the_store(store: GraphStore, seed_doc: GraphDocument) -> None:
    assert store.counts() == seed_doc.counts()
    robot = store.get_robot(ROBOT_ID)
    assert robot is not None and robot.states == ("available",)


def test_loading_over_data_needs_reset(store: GraphStore, seed_doc: GraphDocument) -> None:
    with pytest.raises(StoreNotEmptyError):
        store.load(seed_doc)
    store.load(seed_doc, reset=True)
    assert store.counts() == seed_doc.counts()


def test_memory_store_document_round_trips(seed_doc: GraphDocument) -> None:
    assert MemoryStore(seed_doc).document() == seed_doc
