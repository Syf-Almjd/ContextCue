# MCP server

`contextcue-mcp` exposes the engine to MCP clients (agents and assistants) over stdio. It is a thin wrapper with the least privilege the job needs: five tools, no raw graph access, no queries and no admin operations.

```bash
pip install "contextcue[mcp]"
```

| Tool | Kind | Arguments |
|---|---|---|
| `decide` | read-only | `context` |
| `explain` | read-only | `context`, `strategy_id` |
| `what_if` | read-only | `context`, `changes` |
| `record_experience` | write, additive, idempotent | `experience` |
| `update_robot_state` | write, replaces the state set, idempotent | `robot_id`, `states` |

Each tool declares MCP annotations (`readOnlyHint`, `destructiveHint`, `idempotentHint`, and `openWorldHint: false`). The arguments use the same schemas as the [Python API](api-python.md). An unknown id comes back as a tool error naming it, such as `unknown Event: 'user_sings'`.

The server's instructions tell the model that ContextCue chooses a strategy and does not write the reply, that ids must exist in the graph, and that declined activities go in `declined_activities`.

## Configuration

The store comes from the environment, as for the HTTP server: `CONTEXTCUE_STORE` (`neo4j` or `memory`) and `CONTEXTCUE_NEO4J_URI`.

Claude Desktop, Claude Code and other clients take a configuration like this:

```json
{
  "mcpServers": {
    "contextcue": {
      "command": "contextcue-mcp",
      "env": {
        "CONTEXTCUE_STORE": "neo4j",
        "CONTEXTCUE_NEO4J_URI": "bolt://127.0.0.1:7687"
      }
    }
  }
}
```

To try it without Neo4j, use `"CONTEXTCUE_STORE": "memory"`. Writes then last only for the life of the process.

It works with `mcp` 1.x (`FastMCP`) and 2.x (`MCPServer`).
