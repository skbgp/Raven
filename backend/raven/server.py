"""Raven Console HTTP API + static frontend.

Starlette app (no FastAPI dependency): JSON API under /api, Server-Sent Events for
live shifts, and the built React console served at /.
"""
from __future__ import annotations

import asyncio
import json
import queue
import threading
import time
from pathlib import Path
from typing import Any

from starlette.applications import Starlette
from starlette.concurrency import run_in_threadpool
from starlette.requests import Request
from starlette.responses import JSONResponse, PlainTextResponse, StreamingResponse
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles

from . import __version__, benchmark, config, copilot, engine, llm, llm_review, meko_setup, sim
from .engine import AGENT_META
from .meko_client import normalize_kb_search

SIGNATURE_SEED = 4217

_ACTIVE_LOCK = threading.Lock()
_ACTIVE_RUN_ID: str | None = None
_BENCH_LOCK = threading.Lock()
_BENCH_STATE: dict[str, Any] = {
    "running": False,
    "done": 0,
    "total": 0,
    "current": None,
    "started_at": None,
    "finished_at": None,
    "error": None,
}
_SCENARIO_CACHE: dict[int, dict] = {}


def _settings() -> config.Settings:
    return config.load_settings()


def _scenario_meta(seed: int = SIGNATURE_SEED) -> dict:
    if seed in _SCENARIO_CACHE:
        return _SCENARIO_CACHE[seed]
    sc = sim.generate(seed, profile="signature")
    meta = {
        "seed": seed,
        "days": sc["days"],
        "start": sc["start"],
        "accounts": len(sc["accounts"]),
        "events": len(sc["events"]),
        "decisions": sc["stats"]["decisions"],
        "fraud_events": sc["stats"]["fraud_events"],
        "by_type": sc["stats"]["by_type"],
        "campaigns": [
            {
                "campaign_id": c["campaign_id"],
                "type": c["type"],
                "day": c["day"],
                "victims": c["victims"],
                "prior_pattern": c.get("prior_pattern"),
            }
            for c in sc["campaigns"]
        ],
    }
    _SCENARIO_CACHE[seed] = meta
    return meta


def _meko_health() -> dict:
    s = _settings()
    client = meko_setup.connect(s)
    h = meko_setup.health(client)
    dps: list[dict] = []
    if h.get("connected"):
        try:
            dps = [
                {"name": d.get("datapack_name"), "id": d.get("datapack_id")}
                for d in client.list_datapacks()
            ]
        except Exception:  # noqa: BLE001
            dps = []
    provider = llm.get_provider(s)
    return {
        "connected": h.get("connected", False),
        "error": h.get("error"),
        "url": s.mcp_url,
        "mode": "local" if s.mcp_is_local else "cloud",
        "datapacks": dps,
        "llm": {"provider": provider.name, "model": getattr(provider, "model", "")},
    }


def _snapshot(run: dict) -> dict:
    """Run payload for the UI: state + the most recent event-log entries."""
    events = run.get("events") or []
    last_seq = max([e.get("seq", 0) for e in events] or [0])
    data = {k: v for k, v in run.items() if k != "events"}
    data["events"] = events[-250:]
    data["events_total"] = len(events)
    data["last_seq"] = last_seq
    return data


# --------------------------------------------------------------------------- handlers
async def api_health(request: Request) -> JSONResponse:
    try:
        h = await run_in_threadpool(_meko_health)
        return JSONResponse({"ok": True, "version": __version__, "meko": h})
    except Exception as e:  # noqa: BLE001
        return JSONResponse({"ok": False, "version": __version__, "error": str(e)[:300]}, status_code=500)


async def api_state(request: Request) -> JSONResponse:
    def work() -> dict:
        try:
            h = _meko_health()
        except Exception as e:  # noqa: BLE001
            h = {"connected": False, "error": str(e)[:200], "url": _settings().mcp_url, "mode": "?", "datapacks": [], "llm": {}}
        latest = None
        try:
            runs = engine.list_runs(_settings(), limit=1)
            latest = runs[0] if runs else None
        except Exception:  # noqa: BLE001
            latest = None
        bench_path = config.DATA_DIR / "benchmark_latest.json"
        bench_meta = None
        if bench_path.is_file():
            try:
                b = json.loads(bench_path.read_text())
                bench_meta = {
                    "generated_at": b.get("generated_at"),
                    "seeds": len(b.get("seeds") or []),
                    "context_token_reduction_pct": (b.get("summary") or {}).get("context_token_reduction_pct"),
                }
            except (OSError, json.JSONDecodeError):
                bench_meta = None
        return {
            "version": __version__,
            "meko": h,
            "agents": [{"agent": a, **meta} for a, meta in AGENT_META.items()],
            "scenario": _scenario_meta(SIGNATURE_SEED),
            "latest_run": {"run_id": latest["run_id"], "status": latest["status"], "arm": latest["arm"], "created_at": latest["created_at"]} if latest else None,
            "benchmark": bench_meta,
        }

    return JSONResponse(await run_in_threadpool(work))


async def api_start_run(request: Request) -> JSONResponse:
    global _ACTIVE_RUN_ID
    try:
        body = await request.json()
    except Exception:  # noqa: BLE001
        body = {}
    arm = str(body.get("arm", "meko"))
    if arm not in ("meko", "baseline"):
        return JSONResponse({"error": "arm must be 'meko' or 'baseline'"}, status_code=400)
    mode = str(body.get("mode", "demo"))
    seed = int(body.get("seed", SIGNATURE_SEED))
    default_speed = 60 if mode == "demo" else 0
    speed_ms = int(body.get("speed_ms", default_speed))
    reset = body.get("reset")
    if reset is None:
        reset = arm == "meko"
    cfg = {
        "mode": mode,
        "arm": arm,
        "seed": seed,
        "speed_ms": speed_ms,
        "reset": bool(reset),
        "profile": str(body.get("profile", "signature")),
    }
    with _ACTIVE_LOCK:
        if _ACTIVE_RUN_ID:
            live = engine.get_run(_ACTIVE_RUN_ID, _settings())
            if live and live.get("status") == "running":
                return JSONResponse({"error": "a shift is already running", "run_id": _ACTIVE_RUN_ID}, status_code=409)
        shift = engine.Shift(cfg, _settings())
        with engine.RUNS_LOCK:
            engine.RUNS[shift.run_id] = shift.run
        shift.emit("preparing", arm=arm, mode=mode, seed=seed, speed_ms=speed_ms)
        thread = threading.Thread(target=shift.execute, name=f"raven-shift-{shift.run_id}", daemon=True)
        thread.start()
        _ACTIVE_RUN_ID = shift.run_id
    return JSONResponse({"run_id": shift.run_id, "status": "started"})


async def api_runs(request: Request) -> JSONResponse:
    runs = await run_in_threadpool(engine.list_runs, _settings(), 40)
    return JSONResponse({"runs": runs})


async def api_run_get(request: Request) -> JSONResponse:
    run_id = request.path_params["run_id"]
    run = await run_in_threadpool(engine.get_run, run_id, _settings())
    if run is None:
        return JSONResponse({"error": "run not found"}, status_code=404)
    return JSONResponse(_snapshot(run))


async def api_run_stream(request: Request) -> StreamingResponse | JSONResponse:
    run_id = request.path_params["run_id"]
    settings = _settings()
    run = await run_in_threadpool(engine.get_run, run_id, settings)
    if run is None:
        return JSONResponse({"error": "run not found"}, status_code=404)
    q = engine.BUS.subscribe(run_id)

    def _payload(obj: dict) -> str:
        return f"data: {json.dumps(obj, default=str)}\n\n"

    async def gen():
        try:
            snap = _snapshot(run)
            last_seq = int(snap.get("last_seq") or 0)
            yield _payload({"kind": "snapshot", "run": snap})
            cur = run
            while True:
                if await request.is_disconnected():
                    break
                if cur.get("status") != "running":
                    yield _payload({"kind": "snapshot_final", "run": _snapshot(cur)})
                    yield _payload({"kind": "stream_end"})
                    break
                try:
                    item = await run_in_threadpool(q.get, True, 1.0)
                except queue.Empty:
                    fresh = await run_in_threadpool(engine.get_run, run_id, settings)
                    if fresh:
                        cur = fresh
                    continue
                seq = int(item.get("seq") or 0)
                if seq and seq <= last_seq:
                    continue
                yield _payload(item)
                if item.get("kind") == "run_complete":
                    # give the UI the final metrics snapshot, then close
                    fresh = await run_in_threadpool(engine.get_run, run_id, settings)
                    if fresh:
                        yield _payload({"kind": "snapshot_final", "run": _snapshot(fresh)})
                    yield _payload({"kind": "stream_end"})
                    break
        except asyncio.CancelledError:  # client went away
            raise
        finally:
            engine.BUS.unsubscribe(run_id, q)

    return StreamingResponse(
        gen(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no", "Connection": "keep-alive"},
    )


async def api_llm_review(request: Request) -> JSONResponse:
    run_id = request.path_params["run_id"]
    decision_id = request.path_params["decision_id"]
    try:
        body = await request.json()
    except Exception:  # noqa: BLE001
        body = {}
    force = bool(body.get("force", False))

    def work() -> dict:
        settings = _settings()
        run = engine.get_run(run_id, settings)
        if not run:
            return {"error": "run not found"}
        rec = next((d for d in run.get("decisions", []) if d.get("decision_id") == decision_id), None)
        if not rec:
            return {"error": "decision not found"}
        return llm_review.review_decision_record(rec, settings=settings, force=force)

    try:
        out = await run_in_threadpool(work)
        if out.get("error") == "run not found" or out.get("error") == "decision not found":
            return JSONResponse(out, status_code=404)
        return JSONResponse(out)
    except Exception as e:  # noqa: BLE001
        return JSONResponse({"error": str(e)[:300]}, status_code=500)


async def api_ask(request: Request) -> JSONResponse:
    try:
        body = await request.json()
    except Exception:  # noqa: BLE001
        body = {}
    question = str(body.get("question") or "").strip()
    if not question:
        return JSONResponse({"error": "question is required"}, status_code=400)
    use_llm = bool(body.get("use_llm", False))

    def work() -> dict:
        return copilot.ask(question, _settings(), use_llm=use_llm)

    try:
        out = await run_in_threadpool(work)
        return JSONResponse(out)
    except Exception as e:  # noqa: BLE001
        return JSONResponse({"error": str(e)[:300]}, status_code=500)


async def api_meko_search(request: Request) -> JSONResponse:
    q = (request.query_params.get("q") or "").strip()
    if not q:
        return JSONResponse({"error": "q is required"}, status_code=400)
    limit = int(request.query_params.get("limit", "8"))
    dp_choice = request.query_params.get("datapack", "both")
    use_filters = request.query_params.get("filters") == "1"

    def work() -> dict:
        s = _settings()
        client = meko_setup.connect(s)
        ws = meko_setup.ensure_workspace(client, s, reset=False, seed=False, log=lambda m: None)
        conv = client.conversation_create(
            datapack_id=ws.signals_id,
            agent_id=config.AGENT_COPILOT,
            title="Raven console search",
            session_id="raven-console-search",
            metadata={"source": "raven-console"},
        )
        targets = []
        if dp_choice in ("both", "signals"):
            targets.append(("signals", ws.signals_id))
        if dp_choice in ("both", "intel"):
            targets.append(("intel", ws.intel_id))
        results = []
        calls = []
        saved = sent = baseline = 0
        t0 = time.time()
        for tag, dp in targets:
            filters = None
            if use_filters and tag == "signals":
                acct = request.query_params.get("account")
                if acct:
                    filters = {"account": acct}
            try:
                if tag == "intel":
                    res = client.intel_search(
                        datapack_id=dp,
                        conversation_id=conv,
                        agent_id=config.AGENT_COPILOT,
                        query=q,
                        limit=limit,
                        allow_error=True,
                    )
                    tool_name = "context_search" if client.is_local else "knowledgebase_search"
                else:
                    res = client.context_search(
                        datapack_id=dp,
                        conversation_id=conv,
                        agent_id=config.AGENT_COPILOT,
                        query=q,
                        limit=limit,
                        tag=tag,
                        allow_error=True,
                        filters=filters,
                    )
                    tool_name = "context_search"
            except Exception as e:  # noqa: BLE001
                calls.append({"datapack": tag, "error": str(e)[:200]})
                continue
            saved += res.tokens_saved
            sent += res.tokens_sent
            baseline += res.baseline_tokens
            calls.append(
                {
                    "tool": tool_name,
                    "datapack": tag,
                    "hits": len(res.hits),
                    "top_score": round(max([h.score for h in res.hits], default=0.0), 3),
                    "tokens_saved": res.tokens_saved,
                    "ms": int((time.time() - t0) * 1000),
                }
            )
            for h in res.hits:
                results.append(
                    {
                        "id": h.id,
                        "source": h.source,
                        "datapack": h.datapack,
                        "agent": h.agent,
                        "score": round(float(h.score), 3),
                        "text": h.text,
                        "metadata": {k: v for k, v in (h.metadata or {}).items() if not str(k).startswith("meko_")},
                    }
                )
        results.sort(key=lambda r: -r["score"])
        return {
            "query": q,
            "results": results[:40],
            "total": len(results),
            "calls": calls,
            "token_savings": {"saved": saved, "sent": sent, "baseline": baseline},
        }

    try:
        return JSONResponse(await run_in_threadpool(work))
    except Exception as e:  # noqa: BLE001
        return JSONResponse({"error": str(e)[:300]}, status_code=500)


async def api_meko_overview(request: Request) -> JSONResponse:
    def _local_rest_memories(settings: config.Settings, dp_id: str) -> list[dict]:
        """Local Meko's REST list supports paging (MCP memory_get_all does not on this build)."""
        import httpx

        base = settings.mcp_url.rsplit("/mcp", 1)[0]
        headers = {"Authorization": f"Bearer {settings.mcp_token}"}
        out: list[dict] = []
        page = 1
        while page <= 6:
            r = httpx.get(
                f"{base}/api/v1/memories",
                params={"datapack_id": dp_id, "page": page, "page_size": 100, "top_k": 0},
                headers=headers,
                timeout=20,
            )
            if r.status_code != 200:
                break
            data = (r.json() or {}).get("data") or {}
            rows = data.get("memories") or []
            out.extend(rows)
            total_pages = int(data.get("total_pages") or 1)
            if not rows or page >= total_pages:
                break
            page += 1
        return out

    def work() -> dict:
        s = _settings()
        client = meko_setup.connect(s)
        ws = meko_setup.ensure_workspace(client, s, reset=False, seed=False, log=lambda m: None)
        conv = client.conversation_create(
            datapack_id=ws.signals_id,
            agent_id=config.AGENT_COPILOT,
            title="Raven console overview",
            session_id="raven-console-overview",
            metadata={"source": "raven-console"},
        )
        out: dict[str, Any] = {
            "workspace": ws.to_dict(),
            "meko": {"url": s.mcp_url, "mode": "local" if s.mcp_is_local else "cloud"},
            "datapacks": {},
        }
        for tag, dp in (("signals", ws.signals_id), ("intel", ws.intel_id)):
            row: dict[str, Any] = {
                "datapack_id": dp,
                "name": ws.signals_name if tag == "signals" else ws.intel_name,
                "metrics": None,
                "describe": None,
                "memories": [],
                "promoted": [],
            }
            try:
                row["metrics"] = client.datapack_metrics(dp, conv)
            except Exception:  # noqa: BLE001
                pass
            try:
                row["describe"] = client.describe_datapack(dp, conv)
            except Exception:  # noqa: BLE001
                pass
            try:
                rows: list[dict] = []
                if client.is_local:
                    rows = _local_rest_memories(s, dp)
                else:
                    for page in range(1, 4):
                        r = client.memory_get_all(
                            datapack_id=dp,
                            conversation_id=conv,
                            agent_id=config.AGENT_ARCHIVE,
                            promoted=False,
                            page=page,
                            page_size=100,
                        )
                        rows.extend((r or {}).get("memories") or [])
                        if page >= int((r or {}).get("total_pages") or 1):
                            break
                seen: set[str] = set()
                mems: list[dict] = []
                for m in rows:
                    mid = str(m.get("id") or "")
                    if not mid or mid in seen:
                        continue
                    seen.add(mid)
                    mems.append(
                        {
                            "id": mid,
                            "text": m.get("data"),
                            "agent": m.get("agent_id"),
                            "conversation_id": m.get("conversation_id"),
                            "created_at": m.get("created_at"),
                            "metadata": {k: v for k, v in (m.get("metadata") or {}).items() if not str(k).startswith("meko_")},
                        }
                    )
                row["memories"] = mems
                pr = client.memory_get_all(
                    datapack_id=dp,
                    conversation_id=conv,
                    agent_id=config.AGENT_ARCHIVE,
                    promoted=True,
                    page=1,
                    page_size=100,
                )
                seen_p: set[str] = set()
                promoted = []
                for m in (pr or {}).get("promoted_memories") or []:
                    mid = str(m.get("id") or "")
                    if not mid or mid in seen_p:
                        continue
                    seen_p.add(mid)
                    promoted.append(
                        {
                            "id": mid,
                            "text": m.get("data"),
                            "agent": m.get("agent_id"),
                            "created_at": m.get("created_at"),
                            "promoted_at": m.get("promoted_to_kb_at"),
                            "conversation_id": m.get("conversation_id"),
                        }
                    )
                row["promoted"] = promoted
            except Exception as e:  # noqa: BLE001
                row["error"] = str(e)[:200]
            out["datapacks"][tag] = row
        return out

    try:
        return JSONResponse(await run_in_threadpool(work))
    except Exception as e:  # noqa: BLE001
        return JSONResponse({"error": str(e)[:300]}, status_code=500)


async def api_artifact(request: Request) -> JSONResponse:
    content_hash = (request.query_params.get("hash") or "").strip()
    if not content_hash:
        return JSONResponse({"error": "hash is required"}, status_code=400)

    def work() -> dict:
        import base64

        s = _settings()
        client = meko_setup.connect(s)
        ws = meko_setup.ensure_workspace(client, s, reset=False, seed=False, log=lambda m: None)
        conv = client.conversation_create(
            datapack_id=ws.signals_id,
            agent_id=config.AGENT_COPILOT,
            title="Raven console artifact reader",
            session_id="raven-console-artifact",
            metadata={"source": "raven-console"},
        )
        r = client.artifact_get(
            datapack_id=ws.signals_id,
            conversation_id=conv,
            agent_id=config.AGENT_COPILOT,
            content_hash=content_hash,
        )
        content = ""
        if isinstance(r, dict) and r.get("content_base64"):
            try:
                content = base64.b64decode(r["content_base64"]).decode("utf-8", errors="replace")
            except Exception:  # noqa: BLE001
                content = ""
        return {"artifact": {k: v for k, v in (r or {}).items() if k != "content_base64"}, "content": content}

    try:
        return JSONResponse(await run_in_threadpool(work))
    except Exception as e:  # noqa: BLE001
        return JSONResponse({"error": str(e)[:300]}, status_code=500)


def _bench_latest() -> dict | None:
    path = config.DATA_DIR / "benchmark_latest.json"
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text())
    except (OSError, json.JSONDecodeError):
        return None


async def api_benchmark_latest(request: Request) -> JSONResponse:
    out = await run_in_threadpool(_bench_latest)
    if out is None:
        return JSONResponse({"error": "no benchmark yet"}, status_code=404)
    return JSONResponse(out)


async def api_benchmark_start(request: Request) -> JSONResponse:
    try:
        body = await request.json()
    except Exception:  # noqa: BLE001
        body = {}
    seeds = body.get("seeds")
    n = body.get("n")
    if seeds is None:
        if isinstance(n, int) and n > 0:
            seeds = benchmark.DEFAULT_SEEDS[: min(n, len(benchmark.DEFAULT_SEEDS))]
        else:
            seeds = benchmark.DEFAULT_SEEDS
    seeds = [int(s) for s in seeds]

    with _BENCH_LOCK:
        if _BENCH_STATE["running"]:
            return JSONResponse({"error": "benchmark already running", "state": _BENCH_STATE}, status_code=409)
        _BENCH_STATE.update(
            {
                "running": True,
                "done": 0,
                "total": len(seeds) * 3,
                "current": None,
                "started_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                "finished_at": None,
                "error": None,
            }
        )

    def progress(row: dict) -> None:
        with _BENCH_LOCK:
            _BENCH_STATE["done"] = int(_BENCH_STATE["done"]) + 1
            _BENCH_STATE["current"] = {"seed": row["seed"], "arm": row["arm"], "seconds": row.get("seconds")}

    def work() -> None:
        try:
            benchmark.run_benchmark(seeds, settings=_settings(), progress=progress, include_strong=True)
            with _BENCH_LOCK:
                _BENCH_STATE["running"] = False
                _BENCH_STATE["finished_at"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        except Exception as e:  # noqa: BLE001
            with _BENCH_LOCK:
                _BENCH_STATE["running"] = False
                _BENCH_STATE["error"] = str(e)[:300]
                _BENCH_STATE["finished_at"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())

    threading.Thread(target=work, name="raven-benchmark", daemon=True).start()
    return JSONResponse({"started": True, "seeds": seeds, "state": _BENCH_STATE})


async def api_benchmark_status(request: Request) -> JSONResponse:
    with _BENCH_LOCK:
        state = dict(_BENCH_STATE)
    latest = await run_in_threadpool(_bench_latest)
    state["has_result"] = latest is not None
    if latest:
        state["generated_at"] = latest.get("generated_at")
    return JSONResponse(state)


async def index_redirect(request: Request):
    return PlainTextResponse(
        "Raven Console API is running. Build the frontend (cd frontend && npm run build) to see the console at /.\n",
        status_code=200,
    )


def create_app() -> Starlette:
    routes = [
        Route("/api/health", api_health, methods=["GET"]),
        Route("/api/state", api_state, methods=["GET"]),
        Route("/api/runs", api_runs, methods=["GET"]),
        Route("/api/runs", api_start_run, methods=["POST"]),
        Route("/api/runs/{run_id}", api_run_get, methods=["GET"]),
        Route("/api/runs/{run_id}/stream", api_run_stream, methods=["GET"]),
        Route("/api/ask", api_ask, methods=["POST"]),
        Route("/api/runs/{run_id}/decisions/{decision_id}/llm-review", api_llm_review, methods=["POST"]),
        Route("/api/meko/search", api_meko_search, methods=["GET"]),
        Route("/api/meko/overview", api_meko_overview, methods=["GET"]),
        Route("/api/meko/artifact", api_artifact, methods=["GET"]),
        Route("/api/benchmark/latest", api_benchmark_latest, methods=["GET"]),
        Route("/api/benchmark", api_benchmark_start, methods=["POST"]),
        Route("/api/benchmark/status", api_benchmark_status, methods=["GET"]),
    ]
    if config.FRONTEND_DIST.is_dir() and (config.FRONTEND_DIST / "index.html").is_file():
        routes.append(Mount("/", app=StaticFiles(directory=str(config.FRONTEND_DIST), html=True), name="console"))
    else:
        routes.append(Route("/", index_redirect, methods=["GET"]))
    return Starlette(debug=False, routes=routes)


app = create_app()


def main(host: str = "127.0.0.1", port: int = 8080) -> None:
    import uvicorn

    uvicorn.run(create_app(), host=host, port=port, log_level="warning")


if __name__ == "__main__":
    main()
