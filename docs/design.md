# Design decisions

This page records the choices behind ContextCue's model and selection rules, and why each was made. It complements [architecture.md](architecture.md), which describes how the system is built.

ContextCue builds on the framework of Miccoli et al., *An Ontology-Grounded Knowledge Graph Framework for Personalized and Explainable Emotional Support in Conversational Systems* (AIxIA 2026). The paper models a user and their coping strategies. ContextCue puts the robot at the centre instead: an assistive robot supporting an older adult picks a communication strategy from its goals, interests, past experiences, artificial emotion and operational state, and it respects the user's preferences, safety and right to decline.

## Goals

- **Deterministic.** The same context on the same graph snapshot returns the same decision, byte for byte.
- **Explainable by construction.** Every choice, exclusion and caution traces back to graph nodes and relationships.
- **A reasoning layer only.** No natural-language understanding or generation, and no LLM, in the core.
- **Storage behind an interface.** Callers never talk to the database directly.

## Decisions

1. **Two roles for Emotion.** The robot has an artificial affective state, but strategy selection also needs the user's detected emotion. Both are modelled on the same Emotion nodes:
   - the user's detected emotion is an input, reached through `MANAGES`;
   - the robot's own emotion is derived by OCC-style appraisal of the event (`ELICITS`) or passed explicitly, and it `MOTIVATES` strategies.

   Both feed the emotion pathway, and the trace says which one each hit came from.
2. **The emotion set.** The 32 emotions of Plutchik's model: 8 basic emotions, 16 intensity variants and 8 dyads, with opposites and compositions. Dyads carry no intensity in Plutchik's wheel, so they are recorded as medium.
3. **One hop through emotion structure.** An intensity variant also reaches its basic emotion, and a dyad reaches its components, so grief also finds the strategies for sadness. The hop is recorded in the path.
4. **Activities are a value domain, not a class.** "Interests mapped to activities" and "the user declines an activity" need a notion of activity. It is carried as an admissible value (`CommunicationStrategy.target_activity` and the event's `target_activity`), which keeps the ontology to eight classes.
5. **User preferences travel with the request.** The ontology is centred on the robot and has no User class. Preferences arrive in the context as `{activity | strategy_kind, strength: avoid | dislike}`, and interests inherited from the user live on the robot's Interest nodes (`origin = inherited_from_user`).
6. **Scope of the right to decline.** Activities declined in the current event, or listed in `declined_activities` by the caller for the current interaction, are hard-excluded. A past `declined` experience is not a lifelong ban, but the experience pathway only returns strategies whose past outcome was `accepted`.
7. **Reduction levels.** `complete` excludes a strategy. `partial` and `significant` keep it with a caution flag, and `significant` is the more severe of the two in ordering.
8. **"Similar context" for experiences** means the same context category.
9. **Active interests** are the robot's interests with `active = true`. The interest pathway does not depend on the event, as in the reference framework.
10. **Robot state from the context or the graph.** When the context gives `robot_states`, exactly those are used, which also makes what-if questions possible. Otherwise the robot's stored `IN_STATE` edges are used. The trace records which source applied.
11. **A stable ordering instead of a random draw.** The reference framework draws uniformly at random among the filtered candidates. ContextCue must be deterministic, so it orders them by:
    1. caution severity, ascending;
    2. number of distinct supporting pathways, descending;
    3. number of the event's goals the strategy serves, descending;
    4. strategy id, ascending.
12. **The judge is optional and veto-only.** The reference framework validates the drawn strategy with an LLM judge. ContextCue exposes that step as a caller-side hook that sees the ranked candidates in order. It can approve or veto them, never add one, so safety stays in the symbolic layer.
13. **No Situation node.** The request context is the active situation. `record_experience` archives a finished interaction as an Experience node, which is the reference framework's Situation → Experience transition. The id is caller-supplied or a hash of the content, so recording the same experience twice is a no-op.
14. **Maladaptive strategies stay in the graph** so the trace can explain why they are never chosen, for example insisting on a declined activity.
15. **Goals in selection.** Goals enter through appraisal (an event `CONCERNS` goals) and through the third ordering key (the strategy `SERVES` them).
16. **No secrets in the local stack.** The compose stack runs Neo4j with authentication off, bound to 127.0.0.1. Deployments that turn authentication on pass credentials through the environment.

## Risks and mitigations

| Risk | Mitigation |
|---|---|
| The two store implementations drift apart | A parity test compares canonical decision JSON from both stores, and CI runs it against a real Neo4j |
| Owlready2's default world is global state | Each build uses a fresh `World()` |
| Neo4j does not guarantee result order | Every query is sorted, and the engine sorts again |
| The MCP SDK API changes between major versions | A thin wrapper that supports both 1.x and 2.x, with a test that lists the tools |
| Scope creep from the full OCC model (22 emotion types) | OCC appraisal stays a declarative `ELICITS` / `CONCERNS` mapping over the Plutchik set |
