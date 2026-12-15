"""Small helpers shared by the tests."""

from __future__ import annotations


def ctx(event: str, **kw: object) -> dict[str, object]:
    """A context for the seeded robot."""
    ev: dict[str, object] = {"type": event}
    for key in ("context", "target_activity"):
        if key in kw:
            ev[key] = kw.pop(key)
    return {"robot_id": "aria", "event": ev, **kw}
