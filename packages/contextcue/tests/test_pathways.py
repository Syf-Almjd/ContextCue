"""Phase 3a: each of the three pathway queries, on every store."""

from __future__ import annotations

from contextcue.store.base import GraphStore


def strategies(hits: list) -> set[str]:  # type: ignore[type-arg]
    return {h.strategy for h in hits}


# (i) emotion-based ---------------------------------------------------------------


def test_emotion_pathway_user_emotion_uses_manages(store: GraphStore) -> None:
    hits = store.query_emotion_pathway("sadness", None)
    assert {h.via for h in hits} == {"user_emotion"}
    assert strategies(hits) == {
        "reassure",
        "keep_company",
        "suggest_music",
        "suggest_video_call_family",
        "offer_comforting_gesture",
        "change_subject",
    }
    assert all(h.hop is None and h.matched == "sadness" for h in hits)


def test_emotion_pathway_robot_emotion_uses_motivates(store: GraphStore) -> None:
    hits = store.query_emotion_pathway(None, "apprehension")
    assert {h.via for h in hits} == {"robot_emotion"}
    assert strategies(hits) == {"guide_step_by_step", "offer_help", "check_in"}


def test_emotion_pathway_reaches_the_basic_emotion_of_an_intensity_variant(store: GraphStore) -> None:
    hits = store.query_emotion_pathway("grief", None)
    direct = {h.strategy for h in hits if h.hop is None}
    via_basic = {h.strategy for h in hits if h.hop == "INTENSITY_OF"}
    assert direct == {"keep_company"}
    assert {h.matched for h in hits if h.hop} == {"sadness"}
    assert "reassure" in via_basic


def test_emotion_pathway_reaches_the_components_of_a_dyad(store: GraphStore) -> None:
    hits = store.query_emotion_pathway("remorse", None)  # sadness + disgust
    assert {h.hop for h in hits} == {"COMPOSED_OF"}
    assert {h.matched for h in hits} == {"sadness"}


def test_emotion_pathway_with_both_emotions(store: GraphStore) -> None:
    hits = store.query_emotion_pathway("sadness", "pensiveness")
    assert {h.via for h in hits} == {"user_emotion", "robot_emotion"}
    assert hits == sorted(hits, key=lambda h: (h.via, h.strategy, h.matched))


def test_emotion_pathway_without_emotions_is_empty(store: GraphStore) -> None:
    assert store.query_emotion_pathway(None, None) == []


# (ii) interest-based -------------------------------------------------------------


def test_interest_pathway_maps_active_interests_to_activities(store: GraphStore) -> None:
    hits = store.query_interest_pathway("aria")
    assert strategies(hits) == {
        "suggest_gardening",
        "suggest_music",
        "suggest_reading",
        "suggest_video_call_family",
        "suggest_walk",
        "suggest_memory_game",
    }


def test_interest_pathway_skips_inactive_interests(store: GraphStore) -> None:
    assert "interest_choir" not in {h.interest for h in store.query_interest_pathway("aria")}


# (iii) experience/context-based ---------------------------------------------------


def test_experience_pathway_returns_accepted_strategies_of_the_same_context(store: GraphStore) -> None:
    hits = store.query_experience_pathway("aria", "leisure")
    assert strategies(hits) == {
        "suggest_gardening",
        "suggest_walk",
        "suggest_reading",
        "insist_on_activity",
        "acknowledge_choice",
    }
    assert all(h.context == "leisure" and h.outcome == "accepted" for h in hits)


def test_experience_pathway_ignores_declined_and_ignored_outcomes(store: GraphStore) -> None:
    leisure = strategies(store.query_experience_pathway("aria", "leisure"))
    assert "suggest_memory_game" not in leisure  # exp_010 was declined
    daily = strategies(store.query_experience_pathway("aria", "daily_living"))
    assert daily == {"guide_step_by_step", "reassure"}  # offer_help (exp_002) was declined
    assert strategies(store.query_experience_pathway("aria", "health")) == {"remind_medication"}


def test_experience_hits_carry_their_event(store: GraphStore) -> None:
    hits = store.query_experience_pathway("aria", "daily_living")
    assert {(h.experience, h.event) for h in hits} == {
        ("exp_001", "user_requests_help"),
        ("exp_011", "user_requests_help"),
    }


# constraints ----------------------------------------------------------------------


def test_limits_query(store: GraphStore) -> None:
    lims = store.query_limits(["low_battery"], ["suggest_walk", "suggest_music", "reassure"])
    assert [(x.strategy, x.level) for x in lims] == [("suggest_music", "partial"), ("suggest_walk", "complete")]
    assert store.query_limits([], ["suggest_walk"]) == []
