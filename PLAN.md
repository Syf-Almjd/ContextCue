# ContextCue: implementation plan

ContextCue implements Case Study 3, "OCC-Based Emotional Interaction for Social Robots", on top of the reference paper *An Ontology-Grounded Knowledge Graph Framework for Personalized and Explainable Emotional Support in Conversational Systems* (Miccoli et al., AIxIA 2026). The paper models a **user**. The case study asks for the same machinery from the **robot's** side: an assistive robot supporting an older adult picks a communication strategy from its goals, interests, past experiences, artificial emotions and operational state, and it respects the user's preferences, safety and right to decline.

ContextCue is the deterministic reasoning layer in the middle of that loop. A caller (a robot runtime, a dialogue manager, a test) passes in a structured context and gets back a typed decision with a full explanation. ContextCue does not parse language and does not write the robot's reply.

## 1. Architecture

```
caller ──Context──► decide() ──► [3 pathway queries] ─► union ─► feasibility filter ─► stable ordering ─► (optional judge hook) ─► Decision
                                         │                            │
                                    GraphStore  ◄──── enrichment (record_experience, set_robot_state)
                               (Neo4jStore | MemoryStore)
                                         ▲
                     seed dataset ─► Owlready2 ontology (TBox + ABox, validated) ─► GraphDocument ─► load
```

- **Ontology (Owlready2).** The schema (8 classes, object and data properties, admissible values) is built in Owlready2 and exported as OWL. The synthetic seed individuals are asserted into that ontology first, so domain, range and admissible values are checked there. The checked individuals are then extracted, in a stable order, into a plain `GraphDocument` (nodes and relationships).
- **Storage behind an interface.** `GraphStore` is a `Protocol`. `Neo4jStore` runs Cypher against Neo4j, and `MemoryStore` answers the same queries in pure Python from the same `GraphDocument`. Callers, the server and the MCP wrapper never see Cypher or a driver. A parity test checks that both stores return byte-identical decisions.
- **Engine.** `Engine(store).decide(context)` resolves the context, runs the three pathway queries, takes their union, filters it, orders it and returns a `Decision`. The engine also offers `explain(context, strategy_id)` (why or why-not for one strategy) and `what_if(context, changes)` (a hypothetical decision plus a diff), and it writes nothing. The enrichment writes are `record_experience` and `set_robot_state`.
- **Determinism.** The core does no I/O apart from the store, has no clock, no randomness, no global state and no LLM. Every list is sorted by a documented key, and the decision is serialised as canonical JSON (sorted keys, fixed separators). The same context on the same graph snapshot always gives the same bytes.
- **Outer layers.** These depend on the core, and the core never depends on them:
  - `contextcue.server`: FastAPI, installed with the `[server]` extra.
  - `contextcue.mcp`: MCP over stdio, installed with the `[mcp]` extra.
  - `contextcue-client`: a TypeScript client for the HTTP API.
  - A Docker image and a docker compose file (Neo4j plus the server).

## 2. Repository layout

```
ContextCue/
├── packages/
│   ├── contextcue/                 # PyPI: contextcue
│   │   ├── pyproject.toml
│   │   ├── Dockerfile
│   │   ├── src/contextcue/
│   │   │   ├── __init__.py         # public API: Engine, Context, Decision, stores, open_store
│   │   │   ├── vocabulary.py       # admissible values (StrEnums), single source of truth
│   │   │   ├── ontology.py         # Owlready2 TBox, ABox assertion, validation, OWL export
│   │   │   ├── seed.py             # synthetic dataset: assistive robot + older adult
│   │   │   ├── graph.py            # GraphDocument extraction from the Owlready2 world
│   │   │   ├── models.py           # Context, Decision, trace types (pydantic v2)
│   │   │   ├── store/              # base.py (Protocol), memory.py, neo4j.py
│   │   │   ├── engine.py           # decide / explain / what_if, ordering, judge hook
│   │   │   ├── feasibility.py      # hard-exclude and caution rules
│   │   │   ├── enrichment.py       # record_experience, set_robot_state validation
│   │   │   ├── demo.py             # the three scenarios
│   │   │   ├── cli.py              # contextcue seed | demo | decide | export-owl | bench
│   │   │   ├── server/             # FastAPI app (extra: server)
│   │   │   └── mcp/                # MCP wrapper (extra: mcp)
│   │   └── tests/
│   └── contextcue-js/              # npm: contextcue-client
├── docs/                           # architecture, ontology, python/http/mcp/ts API, evaluation
├── scripts/measure.py              # latency + coverage evaluation
├── docker-compose.yml
├── .github/                        # CI, issue templates, PR template, dependabot
└── README.md, CHANGELOG.md, CONTRIBUTING.md, CODE_OF_CONDUCT.md, SECURITY.md, LICENSE
```

## 3. Ontology design (robot-centred)

### Classes and attributes

All values are lowercase snake_case. **R** marks a required attribute and **O** an optional one.

| Class | Attributes (admissible values) |
|---|---|
| **Robot** | `id` R, `name` R, `role` R ∈ {assistive_companion, health_monitor, social_mediator}, `personality` R ∈ {warm, calm, playful, formal}, `capabilities` R ⊆ {speech, mobility, display, audio_playback, video_call, gesture, reminder_scheduling} |
| **Interest** | `id` R, `name` R, `context` R ∈ {sporting, relational_social, family, work, academic, leisure, art_culture, technology, other} (Table 1 of the paper), `origin` R ∈ {robot, inherited_from_user}, `active` R (bool) |
| **Goal** | `id` R, `name` R, `priority` R ∈ {low, medium, high}, `description` O |
| **Experience** | `id` R, `description` R, `context` R ∈ EventContext, `outcome` R ∈ {accepted, declined, ignored}, `emotional_load` R ∈ {positive, negative, neutral}, `observed_at` O (ISO-8601 string supplied by the caller) |
| **RobotState** | `id` R, `name` R, `category` R ∈ {energy, mobility, availability, communication} |
| **Event** | `id` R (the event type), `name` R, `actor` R ∈ {user, robot, environment}, `default_context` R ∈ EventContext = {health, daily_living, family, social, leisure, other} |
| **Emotion** | `id` R (Plutchik name), `intensity` R ∈ {low, medium, high}, `kind` R ∈ {basic, intensity_variant, dyad}: the 32 emotions from the previous assignment (copingAgent) |
| **CommunicationStrategy** | `id` R, `name` R, `kind` R ∈ {encouragement, reminder, reassurance, suggestion, help_offer, companionship, acknowledgement, check_in, state_disclosure}, `focus` R ∈ {problem, emotion}, `type` R ∈ {adaptive, maladaptive}, `target_activity` O ∈ Activity, `required_capabilities` R ⊆ capabilities, `description` R |

Activity = {gardening, music, reading, walk, video_call_family, medication, hydration, memory_game, rest}. It is a value domain, not a class, because the case study lists exactly eight entities.

### Relationships (Owlready2 object properties mapped to Neo4j relationship types)

| Relationship | Meaning | Paper analogue |
|---|---|---|
| `Robot -HAS_INTEREST-> Interest` | interests the robot holds, own or inherited from the user | hasInterestIn |
| `Robot -PURSUES-> Goal` | assistive objectives | (new: case-study Goal) |
| `Robot -HAS_EXPERIENCE-> Experience` | longitudinal memory | hasExperience |
| `Robot -IN_STATE-> RobotState` | current operational state (enrichment writes this) | person has Symptom |
| `Experience -OF_EVENT-> Event` | what happened | Situation → Experience |
| `Experience -USED_STRATEGY-> CommunicationStrategy` | what the robot did, with the outcome stored on the Experience | |
| `Event -ELICITS-> Emotion` | OCC appraisal: the robot's emotion when it observes the event | Situation causes Emotion |
| `Event -CONCERNS-> Goal` | which goals the event bears on (OCC desirability) | (new) |
| `Emotion -MOTIVATES-> CommunicationStrategy` | the robot's own emotion motivates a strategy | Emotion triggers Strategy |
| `CommunicationStrategy -MANAGES-> Emotion` | the strategy addresses the user's detected emotion | Strategy manages Emotion |
| `Interest -TRIGGERS-> CommunicationStrategy` | interest-aligned activity strategies | Interest triggers Strategy |
| `CommunicationStrategy -SERVES-> Goal` | goal alignment (used in ordering) | (new) |
| `RobotState -LIMITS{level}-> CommunicationStrategy` | level ∈ {partial, significant, complete}. In OWL these are three sub-properties of `limits` | reducesResourcesFor |
| `Emotion -INTENSITY_OF-> Emotion`, `-COMPOSED_OF->`, `-HAS_OPPOSITE->` | Plutchik structure | descends / composes / hasOpposite |

### Seed (synthetic only)

The seed is one robot, "Aria" (assistive_companion, warm), supporting a synthetic older adult. No real user data is used. It contains:
- three goals (well_being: high, autonomy: high, social_engagement: medium);
- about 8 interests (gardening, music and reading inherited from the user, plus robot interests), one of them inactive;
- about 10 event types (requests_help, expresses_sadness, expresses_loneliness, declines_activity, accepts_activity, expresses_boredom, missed_medication, inactive_for_long, robot_battery_low, …);
- the 32 emotions with their Plutchik structure;
- about 20 communication strategies, two of them maladaptive (kept only for why-not explanations, as in the paper);
- about 6 robot states;
- about 10 past experiences with mixed outcomes.

## 4. Strategy selection

1. **Resolve.** Validate every id against the graph and the vocabulary. An unknown value raises `UnknownEntityError`, which mirrors the paper's out-of-domain rejection. Then derive:
   - the robot's emotion: `Event -ELICITS-> Emotion`, unless the caller supplies one;
   - the active states: from the context if it gives them, otherwise the stored `IN_STATE`;
   - the declined set: the current event's target activity if the event is `user_declines_activity`, plus `context.declined_activities`.
2. **Three pathways.** The queries are independent and each returns hits with their graph path.
   - (i) **Emotion.** `Strategy -MANAGES-> user_emotion`, and `robot_emotion -MOTIVATES-> Strategy`. When the emotion is an intensity variant or a dyad, the query also takes strategies linked to its basic emotion or its components, one hop away, with the hop recorded.
   - (ii) **Interest.** `Robot -HAS_INTEREST-> Interest{active} -TRIGGERS-> Strategy`.
   - (iii) **Experience/context.** `Robot -HAS_EXPERIENCE-> Experience{context = current context, outcome = accepted} -USED_STRATEGY-> Strategy`.
3. **Union.** One candidate per strategy, carrying every hit that supports it.
4. **Feasibility.** Rules apply in a fixed order, and every rule that fires is recorded.
   - **Hard exclude** when any of these hold:
     - the strategy is `maladaptive`;
     - a required capability is missing on the robot;
     - an active state `LIMITS` it at level `complete`;
     - it targets an activity the user declined (**right to decline**);
     - it targets an activity or strategy kind that a user preference marks `avoid`.
   - **Caution flag** (kept) when an active state `LIMITS` it at level `partial` or `significant`, or a user preference marks its activity or kind `dislike`.
5. **Stable ordering**, replacing the paper's uniform random draw. The sort key is `(max caution severity ascending, number of distinct supporting pathways descending, serves a goal the event concerns: yes first, strategy id ascending)`. The first strategy is chosen and the rest are returned as ranked alternatives, with the excluded ones and their reasons.
6. **Optional judge hook** (caller side). `decide(context, judge=fn)` walks the ranked feasible list and takes the first candidate the judge approves. The judge can only veto: it never adds a candidate, so safety stays symbolic. With no judge, the first candidate is chosen. Verdicts go into the trace.
7. **No feasible candidate** gives `status = "no_feasible_strategy"`, `chosen = null`, and the full trace. The paper does the same: it returns no recommendation rather than an unsafe one.

`Decision = {status, chosen, caution_flags, robot_emotion, alternatives[], trace{inputs, resolved, pathways, union, feasibility, ordering, judge}}`, typed with pydantic and serialised as canonical JSON.

## 5. Milestones and acceptance checks

| # | Deliverable | Acceptance check |
|---|---|---|
| M1 | PLAN.md | Committed. You asked for implementation in the same request, so I proceed and you review each milestone's commits |
| M2 | vocabulary, Owlready2 ontology, seed, GraphDocument, MemoryStore + Neo4jStore pathway queries, feasibility incl. decline | `pytest`: the ontology loads with 8 classes and typed properties; admissible values are enforced; the seed populates Neo4j (node and relationship counts); each pathway returns its expected hits; hard-exclude and caution; the decline constraint |
| M3 | `decide()`, Decision + trace, explain, what_if, enrichment, judge hook, demo with 3 scenarios | tests: determinism (byte-identical JSON twice, and across stores), enrichment changes later decisions, what-if writes nothing; `contextcue demo` prints three decisions and traces |
| M4 | FastAPI server + OpenAPI, Dockerfile, compose, MCP wrapper, TS client | server tests (TestClient), an import-isolation test (the core never imports server, mcp or fastapi), MCP tool-list test, TS client tests (`node --test`), `docker compose up` + seed + demo against Neo4j |
| M5 | docs/, README, evaluation (latency on seeded Neo4j, coverage), CHANGELOG, CONTRIBUTING, CoC, SECURITY, templates, CI | CI workflow runs ruff, mypy, pytest (with a Neo4j service) and the TS tests; README quickstart verified from a clean checkout; **stop before any publish** |

## 6. Risks

- **Two store implementations drifting.** Mitigation: a parity test compares canonical decision JSON from both stores over every scenario, and CI runs it against a real Neo4j.
- **Owlready2 global state.** Owlready2 keeps a default world. Mitigation: each build uses a fresh `World()`.
- **Neo4j result order is not guaranteed.** Mitigation: every query has `ORDER BY`, and the engine sorts again.
- **MCP SDK API churn** (2.x). Mitigation: a thin wrapper, a test that lists tools, and the SDK pinned to a major version.
- **Scope creep from "OCC".** The full OCC model has 22 emotion types. Mitigation: OCC appraisal stays a declarative `ELICITS`/`CONCERNS` mapping over the Plutchik set the professor told us to reuse.

## 7. Ambiguities and chosen readings

1. **Whose emotion?** The case study defines Emotion as "the artificial affective state of the robot". The paper and the brief select strategies from "the detected emotion" of the user. **Reading:** both are modelled. The user's detected emotion is an input (`MANAGES`). The robot's own emotion is derived by OCC-style appraisal of the event (`ELICITS`) or passed explicitly, and it motivates strategies (`MOTIVATES`). Both feed pathway (i), and the trace says which one each hit came from.
2. **Which emotion set?** The professor said to use the previous assignment's emotions. **Reading:** the 32 Plutchik emotions from copingAgent (8 basic, 16 intensity variants, 8 dyads), with opposites and compositions.
3. **Activities.** "Interests mapped to aligned activities" and "declines an activity" need an activity notion, but there is no Activity entity. **Reading:** an admissible value domain `Activity`, carried by `CommunicationStrategy.target_activity` and by the input event. No ninth class.
4. **User preferences.** The ontology is robot-centred and has no User class. **Reading:** preferences arrive in the context (`user_preferences: [{target, strength: avoid|dislike}]`), and interests inherited from the user live on the robot's Interest nodes (`origin = inherited_from_user`). Persisting preferences is listed as a limitation.
5. **Scope of the right to decline.** **Reading:** activities declined in the current event or listed in `context.declined_activities` (the caller tracks its session) are hard-excluded. A past `declined` experience is not a lifelong ban, but the experience pathway only returns strategies whose past outcome was `accepted`.
6. **Reduction levels.** The paper names partial and complete in §3.3, and "significant" in §4.2 as a cautionary flag. **Reading:** complete means exclude; partial and significant mean caution, with significant ordered after partial.
7. **"Similar context" for experiences.** **Reading:** the same context category, as in the paper's work-stress example.
8. **"Active interests".** **Reading:** the robot's interests with `active = true`. The pathway does not depend on the event, as in the paper's writing → journaling example.
9. **The robot state in the context versus the stored state.** **Reading:** when the context gives `robot_states`, exactly those are used (this also makes what-if possible). When it does not, the robot's stored `IN_STATE` is used. The resolved set is in the trace.
10. **Random draw and LLM judge.** These are replaced by the stable ordering in §4.5 and the optional veto-only judge hook in §4.6, and documented as deviations in the README.
11. **Situation → Experience transition.** There is no separate Situation node, because the context is the active situation. `record_experience` is the transition: it archives the interaction as an Experience node. Its id is caller-supplied, or derived from a hash of its content, so recording the same experience twice is idempotent.
12. **Maladaptive strategies.** As in the paper, they are kept in the graph for why-not explanations and never selected. Example: insisting on a declined activity.
13. **Goals in selection.** The case study says selection uses goals, and the paper's ordering is random. **Reading:** goals enter through OCC appraisal (`CONCERNS`) and as the third ordering key (does the strategy serve a goal the event concerns?).
14. **Credentials.** The compose stack runs Neo4j with `NEO4J_AUTH=none`, bound to 127.0.0.1, so no secret appears anywhere. The server reads optional credentials from the environment for deployments that turn auth on.
15. **Source material.** The course PDFs and their text versions in `docs/` are not committed. The paper is a conference submission and the case study is course material, so they are not ours to redistribute. The README cites them instead.
