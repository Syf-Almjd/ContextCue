"""The MCP wrapper: exactly five tools, read-only where it should be, no raw graph access."""

from __future__ import annotations

import asyncio
import json
from typing import Any

import pytest

pytest.importorskip("mcp")
from contextcue import MemoryStore
from contextcue.mcp.server import TOOL_NAMES, build_server
from helpers import ctx

SAD_HELP = ctx("user_requests_help", user_emotion="sadness")


def run(coro: Any) -> Any:
    return asyncio.run(coro)


@pytest.fixture
def server() -> Any:
    return build_server(MemoryStore.from_seed())


def test_exactly_the_five_tools(server: Any) -> None:
    tools = {t.name: t for t in run(server.list_tools())}
    assert set(tools) == set(TOOL_NAMES)
    for name in ("decide", "explain", "what_if"):
        hints = tools[name].annotations.model_dump(by_alias=True)
        assert hints["readOnlyHint"] is True and hints["openWorldHint"] is False
    for name in ("record_experience", "update_robot_state"):
        assert tools[name].annotations.model_dump(by_alias=True)["readOnlyHint"] is False


def test_no_raw_graph_or_admin_tools(server: Any) -> None:
    names = " ".join(t.name for t in run(server.list_tools()))
    for word in ("cypher", "query", "seed", "delete", "reset", "load"):
        assert word not in names


def _payload(result: Any) -> dict[str, Any]:
    structured = getattr(result, "structured_content", None) or getattr(result, "structuredContent", None)
    if structured:
        return structured.get("result", structured)  # type: ignore[no-any-return]
    if isinstance(result, tuple):  # mcp 1.x returns (content, structured)
        return result[1].get("result", result[1])  # type: ignore[no-any-return]
    return json.loads(result.content[0].text)  # type: ignore[no-any-return]


def test_decide_tool(server: Any) -> None:
    out = _payload(run(server.call_tool("decide", {"context": SAD_HELP})))
    assert out["chosen"]["id"] == "guide_step_by_step"


def test_write_tools(server: Any) -> None:
    out = _payload(run(server.call_tool("update_robot_state", {"robot_id": "aria", "states": ["low_battery"]})))
    assert out["states"] == ["low_battery"]
    exp = {
        "robot_id": "aria",
        "event_type": "user_requests_help",
        "strategy_id": "offer_help",
        "outcome": "accepted",
        "emotional_load": "positive",
        "description": "Fetched the glasses.",
    }
    assert _payload(run(server.call_tool("record_experience", {"experience": exp})))["created"] is True


def test_unknown_ids_are_tool_errors(server: Any) -> None:
    with pytest.raises(Exception, match="unknown Event"):
        run(server.call_tool("decide", {"context": {"robot_id": "aria", "event": {"type": "nope"}}}))
