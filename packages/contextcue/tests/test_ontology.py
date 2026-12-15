"""Phase 1: the ontology loads, is typed, and enforces admissible values."""

from __future__ import annotations

import io

import pytest
from owlready2 import World

from contextcue import vocabulary as v
from contextcue.graph import LABELS
from contextcue.ontology import (
    CLASSES,
    ONTOLOGY_IRI,
    RELATIONS,
    Dataset,
    OntologyValidationError,
    admissible_values,
    assert_dataset,
    build_graph,
    build_ontology,
    data_property_name,
    export_owl,
    schema_summary,
)
from contextcue.seed import seed_dataset


def test_ontology_has_the_eight_robot_centred_classes() -> None:
    onto = build_ontology()
    names = sorted(c.name for c in onto.classes())
    assert names == sorted(LABELS)
    assert sorted(LABELS) == sorted(
        ["Robot", "Interest", "Goal", "Experience", "RobotState", "Event", "Emotion", "CommunicationStrategy"]
    )


def test_every_attribute_is_a_typed_data_property_with_a_domain() -> None:
    onto = build_ontology()
    for cls, attrs in CLASSES.items():
        for attr in attrs:
            prop = onto[data_property_name(cls, attr.name)]
            assert prop is not None, f"{cls}.{attr.name}"
            assert [d.name for d in prop.domain] == [cls]
            assert prop.range, f"{cls}.{attr.name} has no range"


def test_admissible_values_are_stored_in_the_owl_ranges() -> None:
    onto = build_ontology()
    for cls, attrs in v.ADMISSIBLE.items():
        for attr, enum in attrs.items():
            assert sorted(admissible_values(onto, cls, attr) or []) == sorted(m.value for m in enum)
    assert admissible_values(onto, "Robot", "name") is None


def test_object_properties_have_domain_and_range() -> None:
    onto = build_ontology()
    for rel in RELATIONS:
        prop = onto[rel.owl]
        assert [d.name for d in prop.domain] == [rel.domain]
        assert [r.name for r in prop.range] == [rel.range]
    assert {p.name for p in onto["limits"].subclasses()} == {
        "limitsPartially",
        "limitsSignificantly",
        "limitsCompletely",
    }


def test_elicits_is_functional() -> None:
    from owlready2 import FunctionalProperty

    onto = build_ontology()
    assert FunctionalProperty in onto["elicits"].is_a


def test_owl_export_round_trips_with_individuals() -> None:
    data = export_owl(seed_dataset())
    world = World()
    onto = world.get_ontology(ONTOLOGY_IRI).load(fileobj=io.BytesIO(data))
    assert len(list(onto["Emotion"].instances())) == 32
    assert onto["aria"].robot_role == "assistive_companion"


def test_schema_summary_lists_classes_and_relations() -> None:
    s = schema_summary()
    assert set(s["classes"]) == set(LABELS)
    assert s["classes"]["Emotion"]["intensity"]["values"] == ["low", "medium", "high"]
    assert {r["type"] for r in s["relations"]} >= {"MANAGES", "MOTIVATES", "TRIGGERS", "LIMITS"}


def _one(cls: str, data: dict[str, object], rels: list[tuple[str, ...]] | None = None) -> Dataset:
    return Dataset(individuals={cls: [data]}, relationships=rels or [])


@pytest.mark.parametrize(
    ("dataset", "problem"),
    [
        (_one("Emotion", {"id": "joy", "intensity": "extreme", "kind": "basic"}), "is not one of"),
        (_one("Emotion", {"id": "joy", "kind": "basic"}), "missing required attribute 'intensity'"),
        (_one("Emotion", {"id": "joy", "intensity": "low", "kind": "basic", "colour": "y"}), "unknown attribute"),
        (_one("Emotion", {"id": "Joy!", "intensity": "low", "kind": "basic"}), "invalid id"),
        (
            _one("Interest", {"id": "i", "name": "x", "context": "leisure", "origin": "robot", "active": "yes"}),
            "must be bool",
        ),
        (
            _one(
                "Robot",
                {
                    "id": "r",
                    "name": "R",
                    "role": "assistive_companion",
                    "personality": "warm",
                    "capabilities": "speech",
                },
            ),
            "must be a list",
        ),
        (_one("Planet", {"id": "mars"}), "unknown class"),
        (
            _one("Emotion", {"id": "joy", "intensity": "low", "kind": "basic"}, [("MANAGES", "joy", "joy")]),
            "start must be a CommunicationStrategy",
        ),
        (
            _one("Emotion", {"id": "joy", "intensity": "low", "kind": "basic"}, [("LOVES", "joy", "joy")]),
            "unknown relationship type",
        ),
    ],
)
def test_invalid_individuals_are_rejected(dataset: Dataset, problem: str) -> None:
    with pytest.raises(OntologyValidationError) as err:
        assert_dataset(build_ontology(), dataset)
    assert any(problem in p for p in err.value.problems), err.value.problems


def test_limits_needs_a_valid_level_and_elicits_at_most_one() -> None:
    base = seed_dataset()
    bad = Dataset(
        individuals=base.individuals,
        relationships=[
            *base.relationships,
            ("LIMITS", "low_battery", "reassure", "total"),
            ("ELICITS", "user_requests_help", "joy"),
        ],
    )
    with pytest.raises(OntologyValidationError) as err:
        build_graph(bad)
    text = str(err.value)
    assert "level 'total'" in text
    assert "only one ELICITS" in text


def test_duplicate_ids_across_classes_are_rejected() -> None:
    ds = Dataset(
        individuals={
            "Emotion": [{"id": "x", "intensity": "low", "kind": "basic"}],
            "Goal": [{"id": "x", "name": "X", "priority": "low"}],
        },
        relationships=[],
    )
    with pytest.raises(OntologyValidationError, match="duplicate id"):
        assert_dataset(build_ontology(), ds)


def test_each_build_uses_its_own_world() -> None:
    a, b = build_ontology(), build_ontology()
    assert a.world is not b.world
