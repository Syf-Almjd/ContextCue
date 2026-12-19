"""Command line: ``contextcue-agent demo | say``.

- ``demo`` runs the three demo scenarios. A scripted LLM plays the model unless
  ``--live`` is given, which sends the same sentences to Gemini.
- ``say TEXT`` runs one turn on TEXT with Gemini (needs ``GEMINI_API_KEY``).

The store is chosen as in ``contextcue``: ``--store memory`` or ``neo4j``.
"""

from __future__ import annotations

import argparse
import os
import sys
from collections.abc import Sequence

from contextcue.agent.config import AgentConfig
from contextcue.agent.demo import SCENARIOS, render, scripted_llm
from contextcue.agent.llm import LLMClient, llm_from_env
from contextcue.agent.pipeline import Agent
from contextcue.engine import Engine


def _engine(kind: str | None) -> Engine:
    from contextcue.store import open_store

    env = dict(os.environ)
    if kind:
        env["CONTEXTCUE_STORE"] = kind
    return Engine(open_store(env))


def _live_llm() -> LLMClient:
    llm = llm_from_env()
    if llm is None:
        raise SystemExit("error: set GEMINI_API_KEY to use a live LLM")
    return llm


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="contextcue-agent", description=__doc__.splitlines()[0])
    parser.add_argument("--store", choices=["memory", "neo4j"], default=None)
    parser.add_argument("--language", default="English", help="language of the robot's replies")
    parser.add_argument("--json", action="store_true", help="print the full turn as JSON")
    sub = parser.add_subparsers(dest="cmd", required=True)
    demo = sub.add_parser("demo", help="run the demo scenarios")
    demo.add_argument("--live", action="store_true", help="use Gemini instead of the scripted LLM")
    say = sub.add_parser("say", help="one turn with a live LLM")
    say.add_argument("text")
    say.add_argument("--state", action="append", dest="states", help="active robot state (repeatable)")
    say.add_argument("--declined", action="append", default=[], help="activity the user declined (repeatable)")
    args = parser.parse_args(argv)

    config = AgentConfig.from_seed(language=args.language)
    if args.cmd == "demo":
        llm = _live_llm() if args.live else scripted_llm()
        agent = Agent(_engine(args.store), llm, config)
        for i, s in enumerate(SCENARIOS, start=1):
            turn = agent.respond(s.text, observations=s.observations, robot_states=s.robot_states)
            print(turn.model_dump_json(indent=2) if args.json else render(turn, f"{i}. {s.title}"))
            print()
        return 0

    agent = Agent(_engine(args.store), _live_llm(), config)
    turn = agent.respond(args.text, robot_states=args.states, declined_activities=args.declined)
    print(turn.model_dump_json(indent=2) if args.json else render(turn, "turn"))
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
