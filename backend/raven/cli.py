"""Raven command line.

  python -m raven.cli serve [--port 8080]      start the console (API + UI)
  python -m raven.cli seed [--reset]           create/seed the Meko datapacks
  python -m raven.cli run --arm meko --seed N  run one shift and print metrics
  python -m raven.cli bench [--n 10]           two-arm benchmark across seeds
  python -m raven.cli ask "question"           ask the analyst copilot
  python -m raven.cli status                   Meko connection health
"""
from __future__ import annotations

import argparse
import json
import sys

from . import benchmark, config, copilot, engine, llm_review, meko_setup, sim


def _settings() -> config.Settings:
    return config.load_settings()


def cmd_status(_args) -> int:
    s = _settings()
    client = meko_setup.connect(s)
    h = meko_setup.health(client)
    ws = None
    if h.get("connected"):
        ws = meko_setup.ensure_workspace(client, s, reset=False, seed=False, log=lambda m: None)
    print(json.dumps({"meko": {**h, "url": s.mcp_url, "mode": "local" if s.mcp_is_local else "cloud"}, "workspace": ws.to_dict() if ws else None}, indent=2))
    return 0 if h.get("connected") else 1


def cmd_seed(args) -> int:
    s = _settings()
    client = meko_setup.connect(s)
    ws = meko_setup.ensure_workspace(client, s, reset=args.reset, seed=True, log=print)
    print("workspace:", json.dumps(ws.to_dict(), indent=2))
    return 0


def cmd_run(args) -> int:
    cfg = {
        "mode": args.mode,
        "arm": args.arm,
        "seed": args.seed,
        "speed_ms": args.speed,
        "reset": args.reset if args.reset is not None else args.arm == "meko",
        "profile": "signature" if args.mode == "demo" else "bench",
        "llm_brain": bool(getattr(args, "llm_decide", False)),
    }
    run = engine.run_shift(cfg, _settings())
    if run.get("error"):
        print("error:", run["error"], file=sys.stderr)
    m = run.get("metrics") or {}
    keys = [
        "decisions", "attacks_total", "attacks_caught", "attack_catch_rate", "early_detections",
        "mean_steps_early", "fraud_f1", "precision", "recall", "false_positives", "false_positive_rate",
        "fraud_amount_total", "fraud_saved", "fraud_loss", "fraud_saved_pct",
        "benign_blocked", "benign_step_ups", "curation_action_changes",
        "tokens_per_decision", "all_agent_tokens_per_decision", "tokens_total", "meko_tool_calls", "meko_tokens_saved", "patterns_learned",
    ]
    print(f"run {run['run_id']} · arm={run['arm']} seed={run['seed']} status={run['status']}")
    for k in keys:
        if k in m:
            print(f"  {k:<24} {m[k]}")
    if args.verbose:
        print(json.dumps(run.get("scenario", {}), indent=2))
    return 0 if run["status"] == "complete" else 1


def cmd_bench(args) -> int:
    seeds = [int(x) for x in args.seeds.split(",")] if args.seeds else benchmark.DEFAULT_SEEDS[: args.n]

    def progress(row: dict) -> None:
        print(
            f"  seed {row['seed']} {row['arm']:<8} {row['seconds']:>5}s  "
            f"caught={row.get('attacks_caught')}/{row.get('attacks_total')} "
            f"f1={row.get('fraud_f1')} fp={row.get('false_positives')} "
            f"tok/dec={row.get('tokens_per_decision')}",
            flush=True,
        )

    print(f"Running benchmark on {len(seeds)} seeds: {seeds}")
    out = benchmark.run_benchmark(seeds, progress=progress, include_strong=bool(getattr(args, "strong", False)))
    print()
    print(benchmark.format_table(out))
    print(f"\nresults written to backend/raven/data/benchmark_latest.json ({out['duration_s']}s)")
    return 0


def cmd_ask(args) -> int:
    out = copilot.ask(args.question, _settings(), use_llm=args.llm)
    print(out["answer"])
    if out.get("citations"):
        print("\ncitations:")
        for c in out["citations"]:
            print(f"  [{c['n']}] {c['datapack']}/{c['source']} score={c['score']} id={c['id']} :: {c['text'][:140]}")
    print(f"\nprovider: {out.get('provider')} · tokens_saved(est): {out.get('tokens_saved')}")
    return 0


def cmd_llm_review(args) -> int:
    import json as _json

    s = _settings()
    run = None
    if args.run:
        run = engine.get_run(args.run, s)
    else:
        for meta in engine.list_runs(s, limit=40):
            if meta.get("mode") == "bench":
                continue
            candidate = engine.get_run(meta["run_id"], s)
            if candidate and candidate.get("decisions"):
                run = candidate
                break
    if not run:
        print("no run with decisions found — run: python3 -m raven.cli run --arm meko", file=sys.stderr)
        return 1
    rec = next((d for d in run.get("decisions", []) if d.get("decision_id") == args.decision), None)
    if not rec:
        print(f"decision {args.decision} not found in run {run.get('run_id')}", file=sys.stderr)
        return 1
    out = llm_review.review_decision_record(rec, settings=s, force=args.force)
    printable = {k: v for k, v in out.items() if k not in ("cited",)}
    print(_json.dumps(printable, indent=2))
    if out.get("cited"):
        print("cited:", ", ".join(out["cited"]))
    return 0


def cmd_serve(args) -> int:
    from . import server

    s = _settings()
    print(f"Raven console on http://{args.host}:{args.port}  ·  Meko: {s.mcp_url} ({'local' if s.mcp_is_local else 'cloud'})")
    server.main(args.host, args.port)
    return 0


def cmd_scenario(args) -> int:
    sc = sim.generate(args.seed, profile="signature")
    print(json.dumps({"stats": sc["stats"], "campaigns": [(c["campaign_id"], c["type"], c["day"], c["victims"]) for c in sc["campaigns"]]}, indent=2))
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="raven", description="Raven — collective memory for fraud defense, built on Meko.")
    sub = p.add_subparsers(dest="cmd", required=True)

    sp = sub.add_parser("serve", help="start the Raven console (API + web UI)")
    sp.add_argument("--host", default="127.0.0.1")
    sp.add_argument("--port", type=int, default=8080)
    sp.set_defaults(func=cmd_serve)

    sp = sub.add_parser("seed", help="create/seed the Raven Meko datapacks")
    sp.add_argument("--reset", action="store_true", help="delete and recreate the datapacks first")
    sp.set_defaults(func=cmd_seed)

    sp = sub.add_parser("status", help="check the Meko connection")
    sp.set_defaults(func=cmd_status)

    sp = sub.add_parser("run", help="run one shift")
    sp.add_argument("--arm", choices=["meko", "baseline", "baseline_raw"], default="meko")
    sp.add_argument("--seed", type=int, default=4217)
    sp.add_argument("--mode", choices=["demo", "bench"], default="bench")
    sp.add_argument("--speed", type=int, default=0, help="ms between events (0 = instant)")
    sp.add_argument("--reset", action=argparse.BooleanOptionalAction, default=None)
    sp.add_argument("--llm-decide", action="store_true", help="let the configured LLM propose decisions (policy stays the guardrail)")
    sp.add_argument("--verbose", action="store_true")
    sp.set_defaults(func=cmd_run)

    sp = sub.add_parser("llm-review", help="ask the configured LLM to review one decision (policy is the guardrail)")
    sp.add_argument("--run", default="", help="run id (default: latest run with decisions)")
    sp.add_argument("--decision", required=True, help="decision id, e.g. D-0014")
    sp.add_argument("--force", action="store_true", help="ignore the review cache")
    sp.set_defaults(func=cmd_llm_review)

    sp = sub.add_parser("bench", help="run the two-arm benchmark")
    sp.add_argument("--n", type=int, default=10, help="number of seeds (from the default list)")
    sp.add_argument("--seeds", default="", help="comma-separated explicit seed list")
    sp.add_argument("--strong", action="store_true", help="also run the strong-baseline ablation (raw cross-channel context stuffing)")
    sp.set_defaults(func=cmd_bench)

    sp = sub.add_parser("ask", help="ask the analyst copilot")
    sp.add_argument("question")
    sp.add_argument("--llm", action="store_true", help="use the configured LLM provider when available")
    sp.set_defaults(func=cmd_ask)

    sp = sub.add_parser("scenario", help="inspect a generated scenario (no ground-truth events)")
    sp.add_argument("--seed", type=int, default=4217)
    sp.set_defaults(func=cmd_scenario)
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return int(args.func(args) or 0)


if __name__ == "__main__":
    raise SystemExit(main())
