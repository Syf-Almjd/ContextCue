"""The robot-centred ContextCue ontology, built with Owlready2.

* :func:`build_ontology` creates the TBox: the eight classes, their typed data
  properties (enumerated attributes get an OWL ``DataOneOf`` range holding their
  admissible values) and the object properties that link them.
* :func:`assert_dataset` adds individuals and validates them against the TBox:
  required attributes, datatypes, admissible values read back from the OWL
  ranges, relationship domains and ranges.
* :func:`extract_graph` reads the individuals back out as a :class:`GraphDocument`
  that the stores load.

Each call works on its own ``owlready2.World``, so nothing is shared between
calls.
"""

from __future__ import annotations

import io
import re
import types
from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Any

from owlready2 import (
    DataProperty,
    FunctionalProperty,
    ObjectProperty,
    OneOf,
    Ontology,
    Thing,
    World,
)

from contextcue import vocabulary as v
from contextcue.graph import LABELS, GraphDocument, Node, Relationship

ONTOLOGY_IRI = "urn:contextcue:ontology#"


@dataclass(frozen=True)
class Attribute:
    """One data property of a class."""

    name: str
    datatype: type = str
    required: bool = True
    many: bool = False
    values: type[StrEnum] | None = None
    doc: str = ""


@dataclass(frozen=True)
class Relation:
    """One object property, and the Neo4j relationship type it maps to."""

    owl: str
    type: str
    domain: str
    range: str
    doc: str = ""
    functional: bool = False


def _a(name: str, **kw: Any) -> Attribute:
    return Attribute(name, **kw)


CLASSES: dict[str, tuple[Attribute, ...]] = {
    "Robot": (
        _a("name", doc="Display name of the robot."),
        _a("role", values=v.RobotRole),
        _a("personality", values=v.Personality),
        _a("capabilities", many=True, values=v.Capability),
    ),
    "Interest": (
        _a("name"),
        _a("context", values=v.InterestContext),
        _a("origin", values=v.InterestOrigin),
        _a("active", datatype=bool, doc="Whether the interest feeds the interest pathway."),
    ),
    "Goal": (
        _a("name"),
        _a("priority", values=v.Priority),
        _a("description", required=False),
    ),
    "Experience": (
        _a("description"),
        _a("context", values=v.EventContext),
        _a("outcome", values=v.Outcome),
        _a("emotional_load", values=v.EmotionalLoad),
        _a("observed_at", required=False, doc="ISO-8601 time supplied by the caller."),
    ),
    "RobotState": (
        _a("name"),
        _a("category", values=v.StateCategory),
    ),
    "Event": (
        _a("name"),
        _a("actor", values=v.Actor),
        _a("default_context", values=v.EventContext),
    ),
    "Emotion": (
        _a("intensity", values=v.Intensity),
        _a("kind", values=v.EmotionKind),
    ),
    "CommunicationStrategy": (
        _a("name"),
        _a("description"),
        _a("kind", values=v.StrategyKind),
        _a("focus", values=v.Focus),
        _a("type", values=v.StrategyType),
        _a("target_activity", required=False, values=v.Activity),
        _a("required_capabilities", many=True, values=v.Capability),
    ),
}

RELATIONS: tuple[Relation, ...] = (
    Relation("hasInterest", "HAS_INTEREST", "Robot", "Interest", "Interests the robot holds."),
    Relation("pursues", "PURSUES", "Robot", "Goal", "Assistive objectives of the robot."),
    Relation("hasExperience", "HAS_EXPERIENCE", "Robot", "Experience", "Longitudinal memory."),
    Relation("inState", "IN_STATE", "Robot", "RobotState", "Current operational state."),
    Relation("ofEvent", "OF_EVENT", "Experience", "Event", "What happened."),
    Relation("usedStrategy", "USED_STRATEGY", "Experience", "CommunicationStrategy", "What the robot did."),
    Relation(
        "elicits",
        "ELICITS",
        "Event",
        "Emotion",
        "OCC appraisal: the robot's emotion on observing the event.",
        functional=True,
    ),
    Relation("concerns", "CONCERNS", "Event", "Goal", "Goals the event bears on."),
    Relation("motivates", "MOTIVATES", "Emotion", "CommunicationStrategy", "The robot's emotion motivates a strategy."),
    Relation("manages", "MANAGES", "CommunicationStrategy", "Emotion", "The strategy addresses the user's emotion."),
    Relation("triggers", "TRIGGERS", "Interest", "CommunicationStrategy", "Interest-aligned activity strategy."),
    Relation("serves", "SERVES", "CommunicationStrategy", "Goal", "Goal alignment."),
    Relation("intensityOf", "INTENSITY_OF", "Emotion", "Emotion", "Plutchik intensity variant of a basic emotion."),
    Relation("composedOf", "COMPOSED_OF", "Emotion", "Emotion", "Plutchik dyad made of two basic emotions."),
    Relation("hasOpposite", "HAS_OPPOSITE", "Emotion", "Emotion", "Plutchik opposite."),
)

# RobotState -LIMITS{level}-> CommunicationStrategy is three OWL sub-properties of
# ``limits``, one per level, because OWL properties carry no edge attributes.
LIMITS_TYPE = "LIMITS"
LIMIT_SUBPROPERTIES: dict[str, str] = {
    v.LimitLevel.PARTIAL: "limitsPartially",
    v.LimitLevel.SIGNIFICANT: "limitsSignificantly",
    v.LimitLevel.COMPLETE: "limitsCompletely",
}

RELATION_TYPES: tuple[str, ...] = tuple(sorted([r.type for r in RELATIONS] + [LIMITS_TYPE]))

_ID = re.compile(r"^[a-z][a-z0-9_]*$")


class OntologyValidationError(ValueError):
    """Raised when individuals do not fit the ontology. ``problems`` lists every issue."""

    def __init__(self, problems: list[str]) -> None:
        self.problems = problems
        super().__init__("; ".join(problems))


def _lower_camel(name: str) -> str:
    return name[0].lower() + name[1:]


def data_property_name(cls: str, attr: str) -> str:
    """OWL name of a data property: class-qualified, e.g. ``robot_role``."""
    return f"{_lower_camel(cls)}_{attr}"


@dataclass(frozen=True)
class Dataset:
    """Individuals and relationships to assert into the ontology.

    ``individuals`` maps a class name to dicts holding ``id`` plus attributes.
    ``relationships`` holds ``(type, start_id, end_id)`` tuples; ``LIMITS``
    takes a fourth item, the level.
    """

    individuals: Mapping[str, list[dict[str, Any]]]
    relationships: list[tuple[str, ...]]


def build_ontology(world: World | None = None) -> Ontology:
    """Create the TBox in ``world`` (a fresh one when omitted)."""
    world = world or World()
    onto = world.get_ontology(ONTOLOGY_IRI)
    with onto:
        classes = {name: types.new_class(name, (Thing,)) for name in LABELS}
        for cls_name, attrs in CLASSES.items():
            for attr in attrs:
                bases = (DataProperty,) if attr.many else (DataProperty, FunctionalProperty)
                prop: Any = types.new_class(data_property_name(cls_name, attr.name), bases)
                prop.domain = [classes[cls_name]]
                if attr.values is not None:
                    prop.range = [OneOf([m.value for m in attr.values])]
                else:
                    prop.range = [attr.datatype]
        for rel in RELATIONS:
            obases = (ObjectProperty, FunctionalProperty) if rel.functional else (ObjectProperty,)
            oprop: Any = types.new_class(rel.owl, obases)
            oprop.domain = [classes[rel.domain]]
            oprop.range = [classes[rel.range]]
        limits: Any = types.new_class("limits", (ObjectProperty,))
        limits.domain = [classes["RobotState"]]
        limits.range = [classes["CommunicationStrategy"]]
        for sub in LIMIT_SUBPROPERTIES.values():
            types.new_class(sub, (limits,))
    return onto


def admissible_values(onto: Ontology, cls: str, attr: str) -> list[str] | None:
    """Admissible values of an enumerated attribute, read from its OWL range."""
    prop = onto[data_property_name(cls, attr)]
    if prop is None:
        raise KeyError(f"{cls}.{attr}")
    for rng in prop.range:
        if isinstance(rng, OneOf):
            return [str(x) for x in rng.instances]
    return None


def _check_individual(onto: Ontology, cls: str, data: Mapping[str, Any]) -> list[str]:
    problems: list[str] = []
    ident = data.get("id")
    where = f"{cls}:{ident}"
    known = {a.name for a in CLASSES[cls]} | {"id"}
    for extra in sorted(set(data) - known):
        problems.append(f"{where}: unknown attribute {extra!r}")
    for attr in CLASSES[cls]:
        value = data.get(attr.name)
        if value is None:
            if attr.required:
                problems.append(f"{where}: missing required attribute {attr.name!r}")
            continue
        items = value if attr.many else [value]
        if attr.many and not isinstance(value, (list, tuple)):
            problems.append(f"{where}: {attr.name!r} must be a list")
            continue
        allowed = admissible_values(onto, cls, attr.name)
        for item in items:
            if not isinstance(item, attr.datatype):
                problems.append(f"{where}: {attr.name!r} must be {attr.datatype.__name__}, got {item!r}")
            elif allowed is not None and item not in allowed:
                problems.append(f"{where}: {attr.name!r} value {item!r} is not one of {allowed}")
    return problems


def assert_dataset(onto: Ontology, dataset: Dataset) -> None:
    """Assert and validate individuals. Raises :class:`OntologyValidationError`."""
    problems: list[str] = []
    owner: dict[str, str] = {}
    for cls in dataset.individuals:
        if cls not in CLASSES:
            problems.append(f"unknown class {cls!r}")
            continue
        for data in dataset.individuals[cls]:
            ident = data.get("id")
            if not isinstance(ident, str) or not _ID.match(ident):
                problems.append(f"{cls}: invalid id {ident!r} (use lowercase snake_case)")
                continue
            if ident in owner:
                problems.append(f"duplicate id {ident!r} ({owner[ident]} and {cls})")
                continue
            owner[ident] = cls
            problems.extend(_check_individual(onto, cls, data))

    by_type = {r.type: r for r in RELATIONS}
    seen_functional: set[tuple[str, str]] = set()
    for rel in dataset.relationships:
        rtype, start, end, *rest = rel
        if rtype == LIMITS_TYPE:
            domain, rng = "RobotState", "CommunicationStrategy"
            level = rest[0] if rest else None
            if level not in LIMIT_SUBPROPERTIES:
                problems.append(f"LIMITS {start}->{end}: level {level!r} is not one of {list(LIMIT_SUBPROPERTIES)}")
        elif rtype in by_type:
            domain, rng = by_type[rtype].domain, by_type[rtype].range
            if rest:
                problems.append(f"{rtype} {start}->{end}: takes no properties")
            if by_type[rtype].functional:
                if (rtype, start) in seen_functional:
                    problems.append(f"{rtype}: {start} may have only one {rtype} relationship")
                seen_functional.add((rtype, start))
        else:
            problems.append(f"unknown relationship type {rtype!r}")
            continue
        if owner.get(start) != domain:
            problems.append(f"{rtype} {start}->{end}: start must be a {domain}")
        if owner.get(end) != rng:
            problems.append(f"{rtype} {start}->{end}: end must be a {rng}")

    if problems:
        raise OntologyValidationError(problems)

    with onto:
        individuals: dict[str, Thing] = {}
        for cls, items in dataset.individuals.items():
            klass = onto[cls]
            for data in items:
                ind = klass(data["id"])
                individuals[data["id"]] = ind
                for attr in CLASSES[cls]:
                    value = data.get(attr.name)
                    if value is None:
                        continue
                    prop = onto[data_property_name(cls, attr.name)]
                    setattr(ind, prop.python_name, list(value) if attr.many else value)
        for rel in dataset.relationships:
            rtype, start, end, *rest = rel
            owl = LIMIT_SUBPROPERTIES[rest[0]] if rtype == LIMITS_TYPE else by_type[rtype].owl
            prop = onto[owl]
            if rtype != LIMITS_TYPE and by_type[rtype].functional:
                setattr(individuals[start], prop.python_name, individuals[end])
            else:
                getattr(individuals[start], prop.python_name).append(individuals[end])


def extract_graph(onto: Ontology) -> GraphDocument:
    """Read every individual of ``onto`` back as a sorted :class:`GraphDocument`."""
    nodes: list[Node] = []
    rels: list[Relationship] = []
    for cls in LABELS:
        for ind in sorted(onto[cls].instances(), key=lambda i: i.name):
            props: dict[str, Any] = {}
            for attr in CLASSES[cls]:
                prop = onto[data_property_name(cls, attr.name)]
                value = getattr(ind, prop.python_name)
                if attr.many:
                    if value:
                        props[attr.name] = sorted(value)
                elif value is not None:
                    props[attr.name] = value
            nodes.append(Node(cls, ind.name, props))
            for rel in RELATIONS:
                if rel.domain != cls:
                    continue
                value = getattr(ind, onto[rel.owl].python_name)
                targets = ([value] if value is not None else []) if rel.functional else value
                for target in targets:
                    rels.append(Relationship(rel.type, ind.name, target.name))
            if cls == "RobotState":
                for level, owl in LIMIT_SUBPROPERTIES.items():
                    for target in getattr(ind, onto[owl].python_name):
                        rels.append(Relationship(LIMITS_TYPE, ind.name, target.name, {"level": str(level)}))
    return GraphDocument.build(nodes, rels)


def build_graph(dataset: Dataset) -> GraphDocument:
    """Validate ``dataset`` through a fresh ontology and return its graph."""
    onto = build_ontology()
    assert_dataset(onto, dataset)
    return extract_graph(onto)


def export_owl(dataset: Dataset | None = None, *, fmt: str = "rdfxml") -> bytes:
    """Serialise the ontology (and the individuals of ``dataset``, if given)."""
    onto = build_ontology()
    if dataset is not None:
        assert_dataset(onto, dataset)
    buf = io.BytesIO()
    onto.save(file=buf, format=fmt)
    return buf.getvalue()


def write_owl(path: str | Path, dataset: Dataset | None = None) -> Path:
    path = Path(path)
    path.write_bytes(export_owl(dataset))
    return path


def schema_summary() -> dict[str, Any]:
    """The schema as plain data: classes, attributes with admissible values, relations."""
    classes: dict[str, Any] = {}
    for cls, attrs in CLASSES.items():
        classes[cls] = {
            a.name: {
                "type": a.datatype.__name__,
                "required": a.required,
                "many": a.many,
                **({"values": [m.value for m in a.values]} if a.values else {}),
            }
            for a in attrs
        }
    relations = [{"type": r.type, "owl": r.owl, "from": r.domain, "to": r.range, "doc": r.doc} for r in RELATIONS] + [
        {
            "type": LIMITS_TYPE,
            "owl": "limits",
            "from": "RobotState",
            "to": "CommunicationStrategy",
            "doc": "The state reduces the resources the strategy needs.",
            "properties": {"level": [str(x) for x in LIMIT_SUBPROPERTIES]},
        }
    ]
    return {"iri": ONTOLOGY_IRI, "classes": classes, "relations": relations}
