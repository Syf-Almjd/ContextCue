"""Feasibility filter: secondary appraisal from the robot's side.

Rules run in a fixed order and every rule that fires is recorded, so the trace
explains each exclusion and caution, not just the first one.

Hard exclusions:
  maladaptive         the strategy's type is maladaptive (never proactively chosen)
  missing_capability  the robot lacks a capability the strategy requires
  state_limit         an active RobotState LIMITS the strategy at level ``complete``
  right_to_decline    the strategy targets an activity the user declined
  user_preference     the strategy's activity or kind is marked ``avoid``

Caution flags (the strategy stays a candidate):
  state_limit         level ``partial`` or ``significant``
  user_preference     the strategy's activity or kind is marked ``dislike``
"""

from __future__ import annotations

from collections.abc import Iterable

from contextcue.models import NodeRef, RuleFiring, UserPreference, Verdict
from contextcue.store.base import LimitRecord, RobotRecord, StrategyRecord
from contextcue.vocabulary import LimitLevel, PreferenceStrength, StrategyType

# Ordering weight of each caution: higher is more severe.
CAUTION_SEVERITY: dict[str, int] = {
    LimitLevel.PARTIAL: 1,
    PreferenceStrength.DISLIKE: 1,
    LimitLevel.SIGNIFICANT: 2,
}


def evaluate(
    strategy: StrategyRecord,
    *,
    robot: RobotRecord,
    limits: Iterable[LimitRecord],
    declined: Iterable[str],
    preferences: Iterable[UserPreference],
) -> list[RuleFiring]:
    """Every rule that fires for ``strategy``, in rule order."""
    firings: list[RuleFiring] = []
    sref = NodeRef(label="CommunicationStrategy", id=strategy.id)

    if strategy.type == StrategyType.MALADAPTIVE:
        firings.append(
            RuleFiring(
                rule="maladaptive",
                effect="exclude",
                source=sref,
                detail="maladaptive strategies are kept for why-not explanations and never chosen",
            )
        )

    missing = sorted(set(strategy.required_capabilities) - set(robot.capabilities))
    if missing:
        firings.append(
            RuleFiring(
                rule="missing_capability",
                effect="exclude",
                source=NodeRef(label="Robot", id=robot.id),
                detail=f"robot lacks required capabilities: {', '.join(missing)}",
            )
        )

    for lim in sorted(limits, key=lambda x: x.state):
        complete = lim.level == LimitLevel.COMPLETE
        firings.append(
            RuleFiring(
                rule="state_limit",
                effect="exclude" if complete else "caution",
                level=lim.level,
                source=NodeRef(label="RobotState", id=lim.state),
                detail=f"robot state {lim.state} limits this strategy ({lim.level})",
            )
        )

    if strategy.target_activity is not None and strategy.target_activity in set(declined):
        firings.append(
            RuleFiring(
                rule="right_to_decline",
                effect="exclude",
                detail=f"the user declined {strategy.target_activity}; the robot does not push it again",
            )
        )

    for pref in preferences:
        hit = (pref.activity is not None and pref.activity == strategy.target_activity) or (
            pref.strategy_kind is not None and pref.strategy_kind == strategy.kind
        )
        if not hit:
            continue
        target = f"activity {pref.activity}" if pref.activity else f"strategy kind {pref.strategy_kind}"
        avoid = pref.strength == PreferenceStrength.AVOID
        firings.append(
            RuleFiring(
                rule="user_preference",
                effect="exclude" if avoid else "caution",
                level=pref.strength,
                detail=f"the user prefers to {pref.strength} {target}",
            )
        )
    return firings


def verdict(firings: Iterable[RuleFiring]) -> Verdict:
    effects = {f.effect for f in firings}
    if "exclude" in effects:
        return "excluded"
    if "caution" in effects:
        return "caution"
    return "feasible"


def caution_severity(firings: Iterable[RuleFiring]) -> int:
    return max((CAUTION_SEVERITY.get(f.level or "", 0) for f in firings if f.effect == "caution"), default=0)
