# Releasing

Releases are made by the maintainers. **Nothing is published automatically from a branch**: publishing starts only when a maintainer pushes a version tag.

## Checklist

1. Make sure CI is green on `main`.
2. Set the version in three places:
   - `packages/contextcue/src/contextcue/_version.py`;
   - `packages/contextcue-js/package.json`;
   - `CHANGELOG.md`, by moving *Unreleased* under the new version with today's date.
3. Regenerate the schema (`python packages/contextcue/scripts/export_openapi.py`) and the evaluation (`python scripts/measure.py --http http://127.0.0.1:8000 --coverage`). Update the README numbers if they changed.
4. Build and check locally:

   ```bash
   cd packages/contextcue && python -m build && twine check dist/*
   cd ../contextcue-js && npm ci && npm test && npm pack --dry-run
   ```

5. Commit, then tag: `git tag v0.1.0 && git push origin v0.1.0`.
6. `.github/workflows/release.yml` builds the wheel and sdist and publishes them to PyPI through **trusted publishing**, so no token is stored. It then publishes the npm package with provenance. Before the first release:
   - configure the PyPI project `contextcue` with this repository and workflow as a trusted publisher;
   - add an `NPM_TOKEN` secret, or configure npm trusted publishing.
7. Create the GitHub release from the tag, with the CHANGELOG section as its notes.

## Versioning

Versions follow semantic versioning:

- **major**: the `Decision` schema or a public API changes incompatibly (`Decision.schema_version` changes with it);
- **minor**: new features, strategies or relationships;
- **patch**: fixes.

Because decisions are byte-for-byte deterministic, a change to the seed or to the ordering can change decisions. Call it out in the CHANGELOG.
