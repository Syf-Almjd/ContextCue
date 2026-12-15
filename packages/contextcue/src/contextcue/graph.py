"""A plain, ordered description of the knowledge graph: nodes and relationships.

The ontology module produces a :class:`GraphDocument` from validated Owlready2
individuals; every store loads one. Nodes and relationships are kept sorted so
that two documents built from the same data compare equal.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any

# Labels of the eight ontology classes, in a fixed order.
LABELS: tuple[str, ...] = (
    "Robot",
    "Interest",
    "Goal",
    "Experience",
    "RobotState",
    "Event",
    "Emotion",
    "CommunicationStrategy",
)


@dataclass(frozen=True)
class Node:
    label: str
    id: str
    properties: Mapping[str, Any] = field(default_factory=dict)

    def key(self) -> tuple[str, str]:
        return (self.label, self.id)


@dataclass(frozen=True)
class Relationship:
    type: str
    start: str
    end: str
    properties: Mapping[str, Any] = field(default_factory=dict)

    def key(self) -> tuple[str, str, str]:
        return (self.type, self.start, self.end)


@dataclass(frozen=True)
class GraphDocument:
    nodes: tuple[Node, ...]
    relationships: tuple[Relationship, ...]

    @classmethod
    def build(cls, nodes: Iterable[Node], relationships: Iterable[Relationship]) -> GraphDocument:
        return cls(
            nodes=tuple(sorted(nodes, key=lambda n: (LABELS.index(n.label), n.id))),
            relationships=tuple(sorted(relationships, key=Relationship.key)),
        )

    def counts(self) -> dict[str, int]:
        """Number of nodes per label and relationships per type, keys sorted."""
        out: dict[str, int] = {}
        for n in self.nodes:
            out[n.label] = out.get(n.label, 0) + 1
        for r in self.relationships:
            out[r.type] = out.get(r.type, 0) + 1
        return dict(sorted(out.items()))
