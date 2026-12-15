# Security policy

## Supported versions

| Version | Supported |
|---|---|
| 0.1.x | yes |

## Reporting a vulnerability

Please do not open a public issue. Report it privately through [GitHub security advisories](https://github.com/Syf-Almjd/ContextCue/security/advisories/new). Include the version, the steps to reproduce, and the impact you expect. We aim to answer within a week.

## Deployment notes

- The compose stack is for local use. It binds every port to 127.0.0.1 and runs Neo4j with authentication **off** (`NEO4J_AUTH=none`). Do not expose it to a network as is.
- To serve ContextCue to other machines:
  - turn Neo4j authentication on and pass `CONTEXTCUE_NEO4J_USER` and `CONTEXTCUE_NEO4J_PASSWORD` from your secret store;
  - set `CONTEXTCUE_API_TOKEN`;
  - put a TLS-terminating proxy in front of the server.
- The HTTP API and the MCP server offer no raw query access. Writes are limited to adding experiences and replacing the robot's state set.
- Use synthetic data for tests and bug reports. ContextCue may hold information about vulnerable people. Keep the graph on infrastructure you control.
