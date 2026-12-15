"""Command line: ``contextcue seed | demo | decide | explain | schema | export-owl | serve``."""

from __future__ import annotations

import argparse
import json
import os
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from contextcue._version import __version__


def _store(kind: str | None) -> Any:
    from contextcue.store import open_store

    env = dict(os.environ)
    if kind:
        env["CONTEXTCUE_STORE"] = kind
    return open_store(env)


def _read_json(path: str) -> Any:
    text = sys.stdin.read() if path == "-" else Path(path).read_text(encoding="utf-8")
    return json.loads(text)


def _cmd_seed(args: argparse.Namespace) -> int:
    from contextcue.graph import LABELS
    from contextcue.seed import seed_graph
    from contextcue.store import Neo4jStore, StoreNotEmptyError

    doc = seed_graph()
    with Neo4jStore.from_env() as store:
        try:
            store.load(doc, reset=args.reset)
        except StoreNotEmptyError as err:
            print(f"error: {err}. Run 'contextcue seed --reset' to replace them.", file=sys.stderr)
            return 1
        counts = store.counts()
    nodes = sum(n for k, n in counts.items() if k in LABELS)
    rels = sum(n for k, n in counts.items() if k not in LABELS)
    print(f"Seeded {nodes} nodes and {rels} relationships.")
    for key, n in counts.items():
        print(f"  {key:24s} {n}")
    return 0


def _cmd_demo(args: argparse.Namespace) -> int:
    from contextcue.demo import run_demo
    from contextcue.engine import Engine

    store = _store(args.store)
    try:
        run_demo(Engine(store), as_json=args.json)
    finally:
        store.close()
    return 0


def _cmd_decide(args: argparse.Namespace) -> int:
    from contextcue.engine import Engine

    store = _store(args.store)
    try:
        decision = Engine(store).decide(_read_json(args.context))
    finally:
        store.close()
    print(decision.to_json() if args.canonical else decision.model_dump_json(indent=2))
    return 0


def _cmd_explain(args: argparse.Namespace) -> int:
    from contextcue.engine import Engine

    store = _store(args.store)
    try:
        explanation = Engine(store).explain(_read_json(args.context), args.strategy)
    finally:
        store.close()
    print(explanation.model_dump_json(indent=2))
    return 0


def _cmd_schema(args: argparse.Namespace) -> int:
    from contextcue.ontology import schema_summary

    print(json.dumps(schema_summary(), indent=2))
    return 0


def _cmd_export_owl(args: argparse.Namespace) -> int:
    from contextcue.ontology import export_owl
    from contextcue.seed import seed_dataset

    data = export_owl(seed_dataset() if args.with_seed else None)
    if args.output == "-":
        sys.stdout.write(data.decode("utf-8"))
    else:
        Path(args.output).write_bytes(data)
        print(f"Wrote {args.output} ({len(data)} bytes).")
    return 0


def _cmd_serve(args: argparse.Namespace) -> int:
    try:
        import uvicorn
    except ImportError:
        print("error: the server needs the extra: pip install 'contextcue[server]'", file=sys.stderr)
        return 1
    if args.store:
        os.environ["CONTEXTCUE_STORE"] = args.store
    uvicorn.run("contextcue.server.app:create_app", factory=True, host=args.host, port=args.port)
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="contextcue", description="Deterministic communication-strategy engine.")
    p.add_argument("--version", action="version", version=f"contextcue {__version__}")
    sub = p.add_subparsers(dest="command", required=True)

    def store_opt(sp: argparse.ArgumentParser) -> None:
        sp.add_argument(
            "--store",
            choices=["neo4j", "memory"],
            help="graph store (default: $CONTEXTCUE_STORE, else neo4j). 'memory' uses the seed in process.",
        )

    s = sub.add_parser("seed", help="load the synthetic seed into Neo4j ($CONTEXTCUE_NEO4J_URI)")
    s.add_argument("--reset", action="store_true", help="replace existing ContextCue nodes")
    s.set_defaults(func=_cmd_seed)

    s = sub.add_parser("demo", help="run the three demo scenarios and print decisions and traces")
    store_opt(s)
    s.add_argument("--json", action="store_true", help="print full JSON decisions")
    s.set_defaults(func=_cmd_demo)

    s = sub.add_parser("decide", help="decide for a context JSON file ('-' for stdin)")
    store_opt(s)
    s.add_argument("context")
    s.add_argument("--canonical", action="store_true", help="print canonical one-line JSON")
    s.set_defaults(func=_cmd_decide)

    s = sub.add_parser("explain", help="why (or why not) a strategy for a context")
    store_opt(s)
    s.add_argument("context")
    s.add_argument("strategy")
    s.set_defaults(func=_cmd_explain)

    s = sub.add_parser("schema", help="print the ontology schema with admissible values")
    s.set_defaults(func=_cmd_schema)

    s = sub.add_parser("export-owl", help="write the ontology as OWL (RDF/XML)")
    s.add_argument("-o", "--output", default="contextcue.owl")
    s.add_argument("--with-seed", action="store_true", help="include the synthetic individuals")
    s.set_defaults(func=_cmd_export_owl)

    s = sub.add_parser("serve", help="run the HTTP server (needs the [server] extra)")
    store_opt(s)
    s.add_argument("--host", default="127.0.0.1")
    s.add_argument("--port", type=int, default=8000)
    s.set_defaults(func=_cmd_serve)
    return p


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return int(args.func(args))
    except Exception as err:
        from pydantic import ValidationError

        from contextcue.store.base import UnknownEntityError

        if isinstance(err, (UnknownEntityError, ValidationError, json.JSONDecodeError, FileNotFoundError)):
            print(f"error: {err}", file=sys.stderr)
            return 2
        raise


if __name__ == "__main__":
    raise SystemExit(main())
