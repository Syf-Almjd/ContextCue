"""A thin, least-privilege MCP wrapper around the engine.

Tools:

* ``decide``, ``explain``, ``what_if``: read-only.
* ``record_experience``, ``update_robot_state``: the two enrichment writes.

There is no tool for raw graph access, queries, seeding or deletion. The store
comes from the environment (``CONTEXTCUE_STORE``, ``CONTEXTCUE_NEO4J_URI``, ...);
run it with ``contextcue-mcp`` (stdio transport).
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any, TypeVar

from contextcue._version import __version__
from contextcue.engine import Engine
from contextcue.models import Context, ContextChanges, ExperienceInput, RobotStateUpdate
from contextcue.store import open_store
from contextcue.store.base import GraphStore, UnknownEntityError

try:  # mcp 2.x
    from mcp.server.mcpserver import MCPServer as _Server
    from mcp.server.mcpserver.exceptions import ToolError
except ImportError:  # mcp 1.x
    from mcp.server.fastmcp import FastMCP as _Server  # type: ignore[no-redef,attr-defined,unused-ignore]
    from mcp.server.fastmcp.exceptions import ToolError  # type: ignore[no-redef,import-not-found,unused-ignore]
from mcp.types import ToolAnnotations

INSTRUCTIONS = """\
ContextCue chooses a social robot's communication strategy from a structured
context (event, the user's detected emotion, the robot's state) and explains
the choice. It does not write the robot's reply: phrase the reply yourself from
the chosen strategy, its caution flags and the robot's personality. Ids such as
event types, emotions and robot states must exist in the graph; an unknown id
is an error, never a guess. Respect the user's right to decline: put activities
the user turned down in `declined_activities`.
"""

READ_ONLY = ToolAnnotations.model_validate(
    {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False}
)
ADDITIVE_WRITE = ToolAnnotations.model_validate(
    {"readOnlyHint": False, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False}
)
REPLACING_WRITE = ToolAnnotations.model_validate(
    {"readOnlyHint": False, "destructiveHint": True, "idempotentHint": True, "openWorldHint": False}
)

TOOL_NAMES = ("decide", "explain", "what_if", "record_experience", "update_robot_state")

T = TypeVar("T")


def _call(fn: Callable[[], T]) -> T:
    try:
        return fn()
    except UnknownEntityError as err:
        raise ToolError(str(err)) from err


def build_server(store: GraphStore) -> Any:
    """An MCP server exposing exactly the five ContextCue tools over ``store``."""
    engine = Engine(store)
    server = _Server(name="contextcue", instructions=INSTRUCTIONS)

    @server.tool(annotations=READ_ONLY)
    def decide(context: Context) -> dict[str, Any]:
        """Choose a communication strategy for the context. Returns the decision with its explanation trace."""
        return _call(lambda: engine.decide(context)).model_dump(mode="json")

    @server.tool(annotations=READ_ONLY)
    def explain(context: Context, strategy_id: str) -> dict[str, Any]:
        """Explain why (or why not) a strategy for the context: chosen, ranked, excluded or not a candidate."""
        return _call(lambda: engine.explain(context, strategy_id)).model_dump(mode="json")

    @server.tool(annotations=READ_ONLY)
    def what_if(context: Context, changes: ContextChanges) -> dict[str, Any]:
        """What would the robot do if the context changed? Compares two decisions; writes nothing."""
        return _call(lambda: engine.what_if(context, changes)).model_dump(mode="json")

    @server.tool(annotations=ADDITIVE_WRITE)
    def record_experience(experience: ExperienceInput) -> dict[str, Any]:
        """Archive a finished interaction (event, strategy used, outcome) as an Experience in the graph."""
        return _call(lambda: engine.record_experience(experience)).model_dump(mode="json")

    @server.tool(annotations=REPLACING_WRITE)
    def update_robot_state(robot_id: str, states: list[str]) -> dict[str, Any]:
        """Replace the robot's active states (e.g. ["low_battery"]) with the given set."""
        update = RobotStateUpdate(robot_id=robot_id, states=states)
        return _call(lambda: engine.set_robot_state(update)).model_dump(mode="json")

    return server


def main() -> None:
    """Entry point of ``contextcue-mcp``: serve over stdio."""
    store = open_store()
    try:
        build_server(store).run("stdio")
    finally:
        store.close()


__all__ = ["TOOL_NAMES", "__version__", "build_server", "main"]
