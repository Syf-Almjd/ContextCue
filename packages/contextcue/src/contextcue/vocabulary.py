"""Admissible values for every enumerated attribute of the ontology.

This module is the single source of truth: the Owlready2 ontology records these
values as annotations, the seed is checked against them, and the public models
use them as field types. Values are lowercase snake_case strings.
"""

from __future__ import annotations

from enum import StrEnum


class RobotRole(StrEnum):
    ASSISTIVE_COMPANION = "assistive_companion"
    HEALTH_MONITOR = "health_monitor"
    SOCIAL_MEDIATOR = "social_mediator"


class Personality(StrEnum):
    WARM = "warm"
    CALM = "calm"
    PLAYFUL = "playful"
    FORMAL = "formal"


class Capability(StrEnum):
    SPEECH = "speech"
    MOBILITY = "mobility"
    DISPLAY = "display"
    AUDIO_PLAYBACK = "audio_playback"
    VIDEO_CALL = "video_call"
    GESTURE = "gesture"
    REMINDER_SCHEDULING = "reminder_scheduling"


class InterestContext(StrEnum):
    """Interest contexts, as in Table 1 of the reference paper."""

    SPORTING = "sporting"
    RELATIONAL_SOCIAL = "relational_social"
    FAMILY = "family"
    WORK = "work"
    ACADEMIC = "academic"
    LEISURE = "leisure"
    ART_CULTURE = "art_culture"
    TECHNOLOGY = "technology"
    OTHER = "other"


class InterestOrigin(StrEnum):
    ROBOT = "robot"
    INHERITED_FROM_USER = "inherited_from_user"


class Priority(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class EventContext(StrEnum):
    """Situational contexts for events and experiences of an assistive robot."""

    HEALTH = "health"
    DAILY_LIVING = "daily_living"
    FAMILY = "family"
    SOCIAL = "social"
    LEISURE = "leisure"
    OTHER = "other"


class Outcome(StrEnum):
    ACCEPTED = "accepted"
    DECLINED = "declined"
    IGNORED = "ignored"


class EmotionalLoad(StrEnum):
    POSITIVE = "positive"
    NEGATIVE = "negative"
    NEUTRAL = "neutral"


class StateCategory(StrEnum):
    ENERGY = "energy"
    MOBILITY = "mobility"
    AVAILABILITY = "availability"
    COMMUNICATION = "communication"


class Actor(StrEnum):
    USER = "user"
    ROBOT = "robot"
    ENVIRONMENT = "environment"


class Intensity(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class EmotionKind(StrEnum):
    """Position of an emotion in Plutchik's model."""

    BASIC = "basic"
    INTENSITY_VARIANT = "intensity_variant"
    DYAD = "dyad"


class StrategyKind(StrEnum):
    ENCOURAGEMENT = "encouragement"
    REMINDER = "reminder"
    REASSURANCE = "reassurance"
    SUGGESTION = "suggestion"
    HELP_OFFER = "help_offer"
    COMPANIONSHIP = "companionship"
    ACKNOWLEDGEMENT = "acknowledgement"
    CHECK_IN = "check_in"


class Focus(StrEnum):
    PROBLEM = "problem"
    EMOTION = "emotion"


class StrategyType(StrEnum):
    ADAPTIVE = "adaptive"
    MALADAPTIVE = "maladaptive"


class Activity(StrEnum):
    GARDENING = "gardening"
    MUSIC = "music"
    READING = "reading"
    WALK = "walk"
    VIDEO_CALL_FAMILY = "video_call_family"
    MEDICATION = "medication"
    HYDRATION = "hydration"
    MEMORY_GAME = "memory_game"
    REST = "rest"


class LimitLevel(StrEnum):
    """How far a robot state reduces the resources a strategy needs.

    ``complete`` hard-excludes the strategy; ``partial`` and ``significant`` keep
    it with a caution flag (significant is the more severe of the two).
    """

    PARTIAL = "partial"
    SIGNIFICANT = "significant"
    COMPLETE = "complete"


class PreferenceStrength(StrEnum):
    """``avoid`` hard-excludes; ``dislike`` keeps the strategy with a caution flag."""

    AVOID = "avoid"
    DISLIKE = "dislike"


# Attribute name -> its value domain, for every enumerated data property.
# The ontology module turns this table into OWL annotations.
ADMISSIBLE: dict[str, dict[str, type[StrEnum]]] = {
    "Robot": {"role": RobotRole, "personality": Personality, "capabilities": Capability},
    "Interest": {"context": InterestContext, "origin": InterestOrigin},
    "Goal": {"priority": Priority},
    "Experience": {"context": EventContext, "outcome": Outcome, "emotional_load": EmotionalLoad},
    "RobotState": {"category": StateCategory},
    "Event": {"actor": Actor, "default_context": EventContext},
    "Emotion": {"intensity": Intensity, "kind": EmotionKind},
    "CommunicationStrategy": {
        "kind": StrategyKind,
        "focus": Focus,
        "type": StrategyType,
        "target_activity": Activity,
        "required_capabilities": Capability,
    },
}
