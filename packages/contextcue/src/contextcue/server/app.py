"""FastAPI app exposing decide, explain, what-if and the two enrichment writes.

Configuration (environment):

* ``CONTEXTCUE_STORE``: ``neo4j`` (default) or ``memory``.
* ``CONTEXTCUE_NEO4J_URI``, ``CONTEXTCUE_NEO4J_USER``, ``CONTEXTCUE_NEO4J_PASSWORD``,
  ``CONTEXTCUE_NEO4J_DATABASE``: the Neo4j connection.
* ``CONTEXTCUE_API_TOKEN``: when set, every ``/v1`` request needs
  ``Authorization: Bearer <token>``. Unset, the API is open, so bind it to
  127.0.0.1 (the default) or put it behind your own gateway.
"""

from __future__ import annotations

import hmac
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated, Any

from fastapi import Depends, FastAPI, Header, HTTPException, Request, Response, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from contextcue._version import __version__
from contextcue.engine import Engine
from contextcue.models import (
    Context,
    ContextChanges,
    Decision,
    ExperienceInput,
    ExperienceRecorded,
    Explanation,
    RobotStateResult,
    RobotStateUpdate,
    WhatIf,
)
from contextcue.ontology import schema_summary
from contextcue.store import open_store
from contextcue.store.base import GraphStore, UnknownEntityError

DESCRIPTION = """\
ContextCue chooses how a social robot should respond (its communication strategy)
from a structured context: what happened, the user's detected emotion, and the
robot's own state. It is deterministic: the same context on the same graph always
returns the same decision, with a full explanation trace. It does not process
language and does not write the robot's reply.
"""


class ExplainRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    context: Context
    strategy_id: str = Field(pattern=r"^[a-z][a-z0-9_]*$")


class WhatIfRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    context: Context
    changes: ContextChanges


class StateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    states: list[str] = Field(description="The complete set of active RobotState ids.")


class RobotView(BaseModel):
    id: str
    name: str
    role: str
    personality: str
    capabilities: list[str]
    states: list[str]


class Health(BaseModel):
    status: str
    version: str


class ErrorBody(BaseModel):
    detail: str
    label: str | None = None
    id: str | None = None


def get_engine(request: Request) -> Engine:
    engine: Engine = request.app.state.engine
    return engine


def authorize(request: Request, authorization: Annotated[str | None, Header()] = None) -> None:
    token: str | None = request.app.state.api_token
    if token is None:
        return
    expected = f"Bearer {token}"
    if authorization is None or not hmac.compare_digest(authorization.encode(), expected.encode()):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "missing or wrong bearer token")


EngineDep = Annotated[Engine, Depends(get_engine)]

_ERRORS: dict[int | str, dict[str, Any]] = {
    404: {"model": ErrorBody, "description": "An id in the request is not in the graph."},
    401: {"model": ErrorBody, "description": "Missing or wrong bearer token (only when a token is configured)."},
}


def create_app(store: GraphStore | None = None, *, api_token: str | None = None) -> FastAPI:
    """Build the app. Without ``store``, one is opened from the environment at startup."""
    token = (api_token if api_token is not None else os.environ.get("CONTEXTCUE_API_TOKEN")) or None

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        owned = store is None
        s = store if store is not None else open_store()
        app.state.engine = Engine(s)
        try:
            yield
        finally:
            if owned:
                s.close()

    app = FastAPI(
        title="ContextCue",
        version=__version__,
        description=DESCRIPTION,
        lifespan=lifespan,
        license_info={"name": "MIT", "identifier": "MIT"},
    )
    app.state.api_token = token

    @app.exception_handler(UnknownEntityError)
    async def _unknown(_: Request, err: UnknownEntityError) -> JSONResponse:
        return JSONResponse(status_code=404, content={"detail": str(err), "label": err.label, "id": err.ident})

    v1: dict[str, Any] = {"dependencies": [Depends(authorize)], "responses": _ERRORS}

    @app.get("/health", response_model=Health, tags=["meta"])
    def health() -> Health:
        """Liveness: the process is up. Does not touch the graph."""
        return Health(status="ok", version=__version__)

    @app.post("/v1/decide", response_model=Decision, tags=["decide"], **v1)
    def decide(context: Context, eng: EngineDep) -> Decision:
        """Choose a communication strategy for the context, with the full explanation trace."""
        return eng.decide(context)

    @app.post("/v1/explain", response_model=Explanation, tags=["decide"], **v1)
    def explain(body: ExplainRequest, eng: EngineDep) -> Explanation:
        """Why (or why not) one strategy for the context."""
        return eng.explain(body.context, body.strategy_id)

    @app.post("/v1/what-if", response_model=WhatIf, tags=["decide"], **v1)
    def what_if(body: WhatIfRequest, eng: EngineDep) -> WhatIf:
        """The decision for the context and for the context with changes. Writes nothing."""
        return eng.what_if(body.context, body.changes)

    @app.post(
        "/v1/experiences",
        response_model=ExperienceRecorded,
        status_code=status.HTTP_201_CREATED,
        tags=["enrichment"],
        **v1,
    )
    def record_experience(body: ExperienceInput, eng: EngineDep, response: Response) -> ExperienceRecorded:
        """Archive a finished interaction as an Experience. 201 when created, 200 when it already existed."""
        result = eng.record_experience(body)
        if not result.created:
            response.status_code = status.HTTP_200_OK
        return result

    @app.put("/v1/robots/{robot_id}/state", response_model=RobotStateResult, tags=["enrichment"], **v1)
    def update_state(robot_id: str, body: StateRequest, eng: EngineDep) -> RobotStateResult:
        """Replace the robot's active states."""
        return eng.set_robot_state(RobotStateUpdate(robot_id=robot_id, states=body.states))

    @app.get("/v1/robots/{robot_id}", response_model=RobotView, tags=["graph"], **v1)
    def get_robot(robot_id: str, eng: EngineDep) -> RobotView:
        """The robot's identity, capabilities and current states."""
        with eng.store.snapshot():
            r = eng.store.get_robot(robot_id)
        if r is None:
            raise UnknownEntityError("Robot", robot_id)
        return RobotView(
            id=r.id,
            name=r.name,
            role=r.role,
            personality=r.personality,
            capabilities=list(r.capabilities),
            states=list(r.states),
        )

    @app.get("/v1/schema", tags=["graph"], **v1)
    def schema() -> dict[str, Any]:
        """The ontology: classes, attributes with admissible values, relationships."""
        return schema_summary()

    return app
