"""Graph stores. The engine reads and writes the graph only through these."""

from __future__ import annotations

import os
from collections.abc import Mapping

from contextcue.store.base import (
    GraphStore,
    StoreNotEmptyError,
    UnknownEntityError,
)
from contextcue.store.memory import MemoryStore
from contextcue.store.neo4j import Neo4jStore


def open_store(env: Mapping[str, str] | None = None) -> GraphStore:
    """Open the store named by ``CONTEXTCUE_STORE``: ``neo4j`` (default) or ``memory``.

    ``memory`` gives a fresh in-process store holding the synthetic seed.
    """
    env = os.environ if env is None else env
    kind = env.get("CONTEXTCUE_STORE", "neo4j").strip().lower()
    if kind == "memory":
        return MemoryStore.from_seed()
    if kind == "neo4j":
        return Neo4jStore.from_env(env)
    raise ValueError(f"CONTEXTCUE_STORE must be 'neo4j' or 'memory', not {kind!r}")


__all__ = [
    "GraphStore",
    "MemoryStore",
    "Neo4jStore",
    "StoreNotEmptyError",
    "UnknownEntityError",
    "open_store",
]
