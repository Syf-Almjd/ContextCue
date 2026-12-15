"""Enrichment writes: archive an experience, update the robot's state.

Both validate every id against the graph before writing, so a bad input never
leaves a half-written graph behind.
"""

from __future__ import annotations

import hashlib

from contextcue.models import (
    ExperienceInput,
    ExperienceRecorded,
    RobotStateResult,
    RobotStateUpdate,
    canonical_json,
)
from contextcue.store.base import GraphStore, NewExperience, UnknownEntityError


def experience_id(exp: ExperienceInput, context: str) -> str:
    """A stable id from the experience's content: the same record gives the same id."""
    payload = exp.model_dump(mode="json", exclude={"id"})
    payload["context"] = context
    return "exp_" + hashlib.sha256(canonical_json(payload).encode()).hexdigest()[:16]


def record_experience(store: GraphStore, exp: ExperienceInput) -> ExperienceRecorded:
    if store.get_robot(exp.robot_id) is None:
        raise UnknownEntityError("Robot", exp.robot_id)
    event = store.get_event(exp.event_type)
    if event is None:
        raise UnknownEntityError("Event", exp.event_type)
    if not store.existing_ids("CommunicationStrategy", [exp.strategy_id]):
        raise UnknownEntityError("CommunicationStrategy", exp.strategy_id)
    context = exp.context or event.default_context
    ident = exp.id or experience_id(exp, context)
    created = store.add_experience(
        NewExperience(
            id=ident,
            robot_id=exp.robot_id,
            event_type=exp.event_type,
            strategy_id=exp.strategy_id,
            description=exp.description,
            context=context,
            outcome=exp.outcome,
            emotional_load=exp.emotional_load,
            observed_at=exp.observed_at,
        )
    )
    return ExperienceRecorded(
        id=ident,
        created=created,
        robot_id=exp.robot_id,
        event_type=exp.event_type,
        strategy_id=exp.strategy_id,
        context=context,
        outcome=exp.outcome,
    )


def set_robot_state(store: GraphStore, update: RobotStateUpdate) -> RobotStateResult:
    if store.get_robot(update.robot_id) is None:
        raise UnknownEntityError("Robot", update.robot_id)
    known = store.existing_ids("RobotState", update.states)
    missing = sorted(set(update.states) - set(known))
    if missing:
        raise UnknownEntityError("RobotState", missing[0])
    previous = store.set_robot_states(update.robot_id, update.states)
    return RobotStateResult(robot_id=update.robot_id, previous=sorted(previous), states=update.states)
