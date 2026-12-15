## What and why

<!-- A short summary of the change and its reason. -->

## Checklist

- [ ] `ruff check`, `ruff format --check` and `mypy` pass in `packages/contextcue`
- [ ] `pytest` passes, with `CONTEXTCUE_NEO4J_URI` set so the Neo4j tests run too
- [ ] `npm test` passes in `packages/contextcue-js` (if the API changed)
- [ ] `openapi.json` regenerated with `python scripts/export_openapi.py` (if the API changed)
- [ ] Decisions stay deterministic: no clock, randomness, network or LLM in the core
- [ ] Ontology or seed changes come with tests, and seed data stays synthetic
- [ ] Docs and CHANGELOG updated
