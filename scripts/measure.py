"""Measure ContextCue on the seeded graph and write docs/evaluation.{json,md}.

    docker compose up -d neo4j
    python scripts/measure.py [--runs 200] [--http http://127.0.0.1:8000] [--coverage]

Latencies are wall-clock times on this machine, end to end from Python through
the Neo4j driver; they include the network hop into the Neo4j container.
"""

from __future__ import annotations

import argparse
import itertools
import json
import os
import platform
import statistics
import subprocess
import sys
import time
import urllib.request
from collections.abc import Callable
from pathlib import Path
from typing import Any

from contextcue import Engine, MemoryStore, Neo4jStore, __version__
from contextcue.demo import SCENARIOS
from contextcue.seed import EVENTS, STATES, seed_graph

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"


def stats(samples: list[float]) -> dict[str, float]:
    s = sorted(samples)
    return {
        "p50_ms": round(statistics.median(s), 2),
        "p95_ms": round(s[max(0, int(len(s) * 0.95) - 1)], 2),
        "max_ms": round(s[-1], 2),
        "runs": len(s),
    }


def timed(fn: Callable[[], Any], runs: int, warmup: int = 10) -> dict[str, float]:
    for _ in range(warmup):
        fn()
    out = []
    for _ in range(runs):
        t = time.perf_counter()
        fn()
        out.append((time.perf_counter() - t) * 1000)
    return stats(out)


def cpu_name() -> str:
    if sys.platform == "darwin":
        r = subprocess.run(
            ["sysctl", "-n", "machdep.cpu.brand_string"],
            check=False,
            capture_output=True,
            text=True,
        )
        if r.stdout.strip():
            return r.stdout.strip()
    return platform.processor() or platform.machine()


def sweep() -> dict[str, int]:
    engine = Engine(MemoryStore.from_seed())
    emotions = [
        None,
        "sadness",
        "grief",
        "joy",
        "boredom",
        "annoyance",
        "fear",
        "apprehension",
        "remorse",
        "love",
    ]
    state_sets = [
        list(c)
        for r in range(3)
        for c in itertools.combinations([s["id"] for s in STATES], r)
    ]
    n = violations = empty = 0
    for event, emotion, states, declined in itertools.product(
        [e["id"] for e in EVENTS],
        emotions,
        state_sets,
        ([], ["walk"], ["music", "reading"]),
    ):
        d = engine.decide(
            {
                "robot_id": "aria",
                "event": {"type": event},
                "user_emotion": emotion,
                "robot_states": states,
                "declined_activities": declined,
            }
        )
        n += 1
        if d.chosen is None:
            empty += 1
            continue
        lims = engine.store.query_limits(states, [d.chosen.id])
        if (
            d.chosen.verdict == "excluded"
            or d.chosen.type != "adaptive"
            or d.chosen.target_activity in declined
            or any(x.level == "complete" for x in lims)
        ):
            violations += 1
    return {"contexts": n, "violations": violations, "no_feasible_strategy": empty}


def coverage() -> float | None:
    pkg = ROOT / "packages" / "contextcue"
    out = pkg / "coverage.json"
    subprocess.run(
        [
            sys.executable,
            "-m",
            "pytest",
            "-q",
            "--cov=contextcue",
            f"--cov-report=json:{out}",
        ],
        cwd=pkg,
        check=True,
        capture_output=True,
    )
    total = json.loads(out.read_text())["totals"]["percent_covered"]
    out.unlink()
    return round(float(total), 1)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", type=int, default=200)
    ap.add_argument("--http", help="also time POST /v1/decide on this server")
    ap.add_argument(
        "--coverage", action="store_true", help="run the tests with coverage"
    )
    args = ap.parse_args()

    store = Neo4jStore.from_env()
    store.verify()
    doc = seed_graph()
    t = time.perf_counter()
    store.load(doc, reset=True)
    load_ms = round((time.perf_counter() - t) * 1000, 1)
    neo4j_version = store._read(
        "CALL dbms.components() YIELD versions RETURN versions[0] AS v"
    )[0]["v"]

    queries = {
        "emotion pathway (i)": lambda: store.query_emotion_pathway(
            "sadness", "apprehension"
        ),
        "interest pathway (ii)": lambda: store.query_interest_pathway("aria"),
        "experience pathway (iii)": lambda: store.query_experience_pathway(
            "aria", "leisure"
        ),
        "feasibility constraints (LIMITS)": lambda: store.query_limits(
            ["low_battery"], ["suggest_walk", "suggest_music", "reassure"]
        ),
    }
    query_stats = {name: timed(fn, args.runs) for name, fn in queries.items()}

    neo, mem = Engine(store), Engine(MemoryStore.from_seed())
    decide_stats = {}
    for s in SCENARIOS:
        decide_stats[s.title] = {
            "neo4j": timed(lambda c=s.context: neo.decide(c), args.runs),
            "memory": timed(lambda c=s.context: mem.decide(c), args.runs),
        }

    http_stats = None
    if args.http:
        body = json.dumps(SCENARIOS[0].context).encode()

        def post() -> None:
            req = urllib.request.Request(
                f"{args.http.rstrip('/')}/v1/decide",
                data=body,
                headers={"content-type": "application/json"},
            )
            urllib.request.urlopen(req, timeout=10).read()

        http_stats = timed(post, args.runs)

    result = {
        "contextcue": __version__,
        "environment": {
            "cpu": cpu_name(),
            "os": f"{platform.system()} {platform.release()}",
            "python": platform.python_version(),
            "neo4j": neo4j_version,
            "neo4j_uri": os.environ.get(
                "CONTEXTCUE_NEO4J_URI", "bolt://127.0.0.1:7687"
            ),
        },
        "graph": {
            "nodes": len(doc.nodes),
            "relationships": len(doc.relationships),
            "seed_load_ms": load_ms,
        },
        "query_latency": query_stats,
        "decide_latency": decide_stats,
        "http_decide_latency": http_stats,
        "constraint_sweep": sweep(),
        "test_coverage_percent": coverage() if args.coverage else None,
    }
    store.close()

    DOCS.mkdir(exist_ok=True)
    (DOCS / "evaluation.json").write_text(json.dumps(result, indent=2) + "\n")
    (DOCS / "evaluation.md").write_text(render(result))
    print(render(result))
    return 0


def render(r: dict[str, Any]) -> str:
    env = r["environment"]
    lines = [
        "# Evaluation",
        "",
        (
            "Generated by `scripts/measure.py`. Numbers are from one run on the machine below; rerun the script to "
            "measure yours."
        ),
        "",
        f"- ContextCue {r['contextcue']}, Python {env['python']}, Neo4j {env['neo4j']} (Docker), {env['os']}",
        f"- CPU: {env['cpu']}",
        (
            f"- Seeded graph: {r['graph']['nodes']} nodes, {r['graph']['relationships']} relationships "
            f"(loaded in {r['graph']['seed_load_ms']} ms)"
        ),
        "",
        "## Graph query latency (Neo4j, one query each)",
        "",
        "| Query | p50 (ms) | p95 (ms) | max (ms) | runs |",
        "|---|---:|---:|---:|---:|",
    ]
    for name, s in r["query_latency"].items():
        lines.append(
            f"| {name} | {s['p50_ms']} | {s['p95_ms']} | {s['max_ms']} | {s['runs']} |"
        )
    lines += [
        "",
        "## `decide()` end to end",
        "",
        (
            "One decision runs about ten small read queries inside one read transaction, plus validation, "
            "filtering, ordering and building the trace."
        ),
        "",
        "| Scenario | Neo4j p50 (ms) | Neo4j p95 (ms) | in-memory p50 (ms) | in-memory p95 (ms) |",
        "|---|---:|---:|---:|---:|",
    ]
    for name, s in r["decide_latency"].items():
        lines.append(
            f"| {name} | {s['neo4j']['p50_ms']} | {s['neo4j']['p95_ms']} | "
            f"{s['memory']['p50_ms']} | {s['memory']['p95_ms']} |"
        )
    if r["http_decide_latency"]:
        h = r["http_decide_latency"]
        lines += [
            "",
            (
                f"HTTP `POST /v1/decide` (scenario 1, Docker server and Neo4j): p50 {h['p50_ms']} ms, "
                f"p95 {h['p95_ms']} ms over {h['runs']} runs."
            ),
        ]
    sw = r["constraint_sweep"]
    lines += [
        "",
        "## Constraint sweep",
        "",
        (
            f"{sw['contexts']} contexts (every event x 10 emotions x every set of up to two robot states x three "
            f"declined-activity sets): **{sw['violations']} hard-constraint violations** in the chosen strategy; "
            f"{sw['no_feasible_strategy']} contexts had no feasible strategy. As the paper notes for its own "
            "sweep, full adherence is expected of a correct deterministic filter; the sweep checks for bugs."
        ),
    ]
    if r["test_coverage_percent"] is not None:
        lines += [
            "",
            "## Test coverage",
            "",
            (
                f"Line and branch coverage of the `contextcue` package: **{r['test_coverage_percent']}%** "
                "(pytest, in-memory and Neo4j stores)."
            ),
        ]
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    raise SystemExit(main())
