import { useCallback, useEffect, useRef, useState } from "react";
import Sidebar, { type ViewId } from "./components/Sidebar";
import LiveOps from "./views/LiveOps";
import CaseRoom from "./views/CaseRoom";
import FlockMemory from "./views/FlockMemory";
import BenchmarkView from "./views/BenchmarkView";
import AskRaven from "./views/AskRaven";
import { Modal, Spinner } from "./ui";
import { getJSON, postJSON, sseUrl } from "./api";
import type { Decision, Run, RunEvent, RunSummary, StateResp } from "./types";

const MAX_EVENTS = 800;

function capEvents(events: RunEvent[]): RunEvent[] {
  return events.length > MAX_EVENTS ? events.slice(events.length - MAX_EVENTS) : events;
}

function withEvent(run: Run, ev: RunEvent): Run {
  return { ...run, events: capEvents([...(run.events || []), ev]) };
}

function withState(run: Run, e: Record<string, any>): Run {
  let next = run;
  if (e.agent_stat && e.agent_stat.agent) {
    next = { ...next, agent_stats: { ...(next.agent_stats || {}), [e.agent_stat.agent]: e.agent_stat } };
  }
  if (e.meko_totals) {
    next = { ...next, meko: { ...next.meko, ...e.meko_totals } };
  }
  return next;
}

function applyLive(runIn: Run, ev: RunEvent): Run {
  const e = ev as Record<string, any>;
  const run = withEvent(withState(runIn, e), ev);
  switch (ev.kind) {
    case "run_started":
      return {
        ...run,
        arm: e.arm || run.arm,
        seed: e.seed ?? run.seed,
        scenario: e.scenario || run.scenario,
        meko: e.meko ? { ...run.meko, ...e.meko } : run.meko,
      };
    case "signal": {
      const sig = e.signal;
      if (!sig) return run;
      const exists = run.signals.some((x) => x.signal_id === sig.signal_id);
      return { ...run, signals: exists ? run.signals : [...run.signals, sig] };
    }
    case "decision": {
      const d = e.decision as Decision | undefined;
      if (!d) return run;
      const exists = run.decisions.some((x) => x.decision_id === d.decision_id);
      const next: Run = { ...run, decisions: exists ? run.decisions : [...run.decisions, d] };
      if (d.artifact && !(next.artifacts || []).some((a) => a.content_hash === d.artifact!.content_hash && a.decision_id === d.decision_id)) {
        next.artifacts = [
          ...(next.artifacts || []),
          {
            filename: d.artifact.filename,
            content_hash: d.artifact.content_hash,
            size_bytes: d.artifact.size_bytes,
            case_id: d.artifact.case_id,
            decision_id: d.decision_id,
            account: d.account,
            action: d.action,
            created_at: new Date().toISOString(),
          },
        ];
      }
      return next;
    }
    case "pattern": {
      const p = e.pattern;
      if (!p) return run;
      const exists = run.patterns.some((x) => x.pattern === p.pattern && x.case_id === p.case_id && x.new);
      return { ...run, patterns: exists ? run.patterns : [...run.patterns, p] };
    }
    case "run_complete":
      return { ...run, status: "complete", metrics: e.metrics || run.metrics };
    case "error":
      return { ...run, error: e.message || run.error };
    default:
      return run;
  }
}

export default function App() {
  const [state, setState] = useState<StateResp | null>(null);
  const [view, setView] = useState<ViewId>("live");
  const [run, setRun] = useState<Run | null>(null);
  const [live, setLive] = useState(false);
  const [activity, setActivity] = useState<Record<string, number>>({});
  const [lastAction, setLastAction] = useState<Record<string, string>>({});
  const [selectedDecisionId, setSelectedDecisionId] = useState<string | null>(null);
  const [overviewKey, setOverviewKey] = useState(0);
  const [askSeed, setAskSeed] = useState<string | null>(null);
  const [toast, setToast] = useState<string | null>(null);
  const [artifact, setArtifact] = useState<{ title: string; loading: boolean; content: string } | null>(null);
  const [startError, setStartError] = useState<string | null>(null);
  const esRef = useRef<EventSource | null>(null);
  const toastTimer = useRef<number | null>(null);

  const showToast = useCallback((msg: string) => {
    setToast(msg);
    if (toastTimer.current) window.clearTimeout(toastTimer.current);
    toastTimer.current = window.setTimeout(() => setToast(null), 4200);
  }, []);

  const refreshState = useCallback(async () => {
    try {
      const s = await getJSON<StateResp>("/api/state");
      setState(s);
    } catch {
      /* server may be starting */
    }
  }, []);

  const touch = useCallback((agent: string | undefined, text?: string) => {
    if (!agent) return;
    setActivity((prev) => ({ ...prev, [agent]: Date.now() }));
    if (text) setLastAction((prev) => ({ ...prev, [agent]: text }));
  }, []);

  const attachStream = useCallback(
    (runId: string) => {
      esRef.current?.close();
      const es = new EventSource(sseUrl(runId));
      esRef.current = es;
      setLive(true);
      setStartError(null);
      es.onmessage = (m) => {
        let ev: Record<string, any>;
        try {
          ev = JSON.parse(m.data);
        } catch {
          return;
        }
        const kind = String(ev.kind || "");
        if (kind === "snapshot" || kind === "snapshot_final") {
          if (ev.run) setRun(ev.run as Run);
          return;
        }
        if (kind === "stream_end") {
          es.close();
          if (esRef.current === es) {
            esRef.current = null;
            setLive(false);
          }
          void refreshState();
          setOverviewKey((k) => k + 1);
          return;
        }
        if (kind === "agent_action") {
          touch(ev.agent, `${ev.title || ""}${ev.detail ? " — " + ev.detail : ""}`);
        } else if (kind === "signal" && ev.signal) {
          touch(ev.signal.agent, `signal ${(ev.signal.types || []).join("+")} on ${ev.signal.account}`);
        } else if (kind === "decision" && ev.decision) {
          touch("raven-transaction", `decision ${ev.decision.decision_id}: ${String(ev.decision.action).toUpperCase()} ${ev.decision.account} $${ev.decision.amount}`);
        } else if (kind === "pattern" && ev.pattern) {
          touch("raven-curator", `learned pattern ${ev.pattern.pattern}`);
        } else if (kind === "run_complete") {
          setOverviewKey((k) => k + 1);
        }
        setRun((prev) => (prev ? applyLive(prev, ev as RunEvent) : prev));
      };
      es.onerror = () => {
        // EventSource retries automatically; the stream closes itself on stream_end.
      };
    },
    [refreshState, touch]
  );

  const loadRun = useCallback(
    async (runId: string, silent = false) => {
      try {
        const full = await getJSON<Run>(`/api/runs/${runId}`);
        setRun(full);
        setSelectedDecisionId(null);
        setLastAction({});
        setActivity({});
        if (full.status === "running") attachStream(full.run_id);
      } catch (e) {
        if (!silent) showToast(`Could not load run: ${(e as Error).message}`);
      }
    },
    [attachStream, showToast]
  );

  const loadLatestRun = useCallback(
    async (silent = false) => {
      try {
        const runs = await getJSON<{ runs: RunSummary[] }>("/api/runs");
        const demo = runs.runs.find((r) => r.mode !== "bench") || runs.runs[0];
        if (!demo) {
          if (!silent) showToast("No runs yet — start a signature shift.");
          return;
        }
        await loadRun(demo.run_id, silent);
      } catch (e) {
        if (!silent) showToast(`Could not list runs: ${(e as Error).message}`);
      }
    },
    [loadRun, showToast]
  );

  const startRun = useCallback(
    async (opts: { arm: string; speed_ms: number }) => {
      setStartError(null);
      try {
        const r = await postJSON<{ run_id: string }>("/api/runs", {
          mode: "demo",
          arm: opts.arm,
          speed_ms: opts.speed_ms,
          seed: state?.scenario?.seed ?? 4217,
        });
        setRun(null);
        setSelectedDecisionId(null);
        setLastAction({});
        setActivity({});
        attachStream(r.run_id);
        setView("live");
      } catch (e) {
        const err = e as Error & { body?: { run_id?: string; error?: string } };
        if (err.body?.run_id) {
          await loadRun(err.body.run_id, true);
          attachStream(err.body.run_id);
          setView("live");
          return;
        }
        setStartError(err.message || "could not start the shift");
        showToast(err.message || "could not start the shift");
      }
    },
    [attachStream, loadRun, state?.scenario?.seed, showToast]
  );

  const openArtifact = useCallback(
    async (hash: string, filename: string) => {
      setArtifact({ title: filename, loading: true, content: "" });
      try {
        const r = await getJSON<{ artifact: unknown; content: string }>(`/api/meko/artifact?hash=${encodeURIComponent(hash)}`);
        setArtifact({ title: filename, loading: false, content: r.content || JSON.stringify(r.artifact, null, 2) });
      } catch (e) {
        setArtifact({ title: filename, loading: false, content: `Could not load artifact: ${(e as Error).message}` });
      }
    },
    []
  );

  const ask = useCallback((question: string) => {
    setAskSeed(question);
    setView("ask");
  }, []);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      const s = await getJSON<StateResp>("/api/state").catch(() => null);
      if (cancelled) return;
      if (s) setState(s);
      // auto-load the most recent demo shift so the console opens with content
      try {
        const runs = await getJSON<{ runs: RunSummary[] }>("/api/runs");
        const demo = runs.runs.find((r) => r.mode !== "bench");
        if (demo && !cancelled) await loadRun(demo.run_id, true);
      } catch {
        /* ignore */
      }
    })();
    const t = window.setInterval(() => void refreshState(), 30000);
    return () => {
      cancelled = true;
      window.clearInterval(t);
      esRef.current?.close();
    };
  }, [loadRun, refreshState]);

  const decisions = run?.decisions || [];
  const selectedDecision = selectedDecisionId ? decisions.find((d) => d.decision_id === selectedDecisionId) || null : null;

  return (
    <div className="flex h-screen w-screen overflow-hidden">
      <Sidebar
        view={view}
        onNavigate={setView}
        state={state}
        runStatus={run?.status}
        decisionCount={decisions.length}
        signalCount={run?.signals?.length}
        benchReduction={state?.benchmark?.context_token_reduction_pct ?? null}
      />
      <main className="flex min-h-0 min-w-0 flex-1 flex-col">
        {view === "live" && (
          <LiveOps
            state={state}
            run={run}
            live={live}
            activity={activity}
            lastAction={lastAction}
            onStart={startRun}
            onNavigate={(v) => setView(v)}
            selectedDecisionId={selectedDecisionId}
            onSelectDecision={(d) => {
              setSelectedDecisionId(d.decision_id);
            }}
            onLoadLatest={() => void loadLatestRun(false)}
            error={startError}
          />
        )}
        {view === "cases" && (
          <CaseRoom
            run={run}
            selectedDecisionId={selectedDecisionId}
            onSelect={setSelectedDecisionId}
            onAsk={ask}
            onViewArtifact={(h, f) => void openArtifact(h, f)}
            onStartShift={() => setView("live")}
            llmProvider={state?.meko?.llm?.provider}
          />
        )}
        {view === "memory" && (
          <FlockMemory
            refreshKey={overviewKey}
            artifacts={run?.artifacts || []}
            onViewArtifact={(h, f) => void openArtifact(h, f)}
          />
        )}
        {view === "benchmark" && (
          <BenchmarkView
            onFinished={() => {
              void refreshState();
              setOverviewKey((k) => k + 1);
            }}
          />
        )}
        {view === "ask" && (
          <AskRaven
            state={state}
            prefill={askSeed}
            onPrefillConsumed={() => setAskSeed(null)}
          />
        )}
      </main>

      {artifact && (
        <Modal title={artifact.title} onClose={() => setArtifact(null)}>
          {artifact.loading ? (
            <Spinner label="Reading artifact from Meko…" />
          ) : (
            <pre className="mono max-h-[62vh] overflow-auto whitespace-pre-wrap break-words rounded-lg bg-[#f7f2e9] p-3 text-[11px] leading-relaxed text-[#3f3930]">
              {artifact.content}
            </pre>
          )}
        </Modal>
      )}
      {toast && (
        <div className="fixed bottom-5 right-5 z-50 rounded-xl border border-[#d7cebe] bg-[#fdfbf6] px-4 py-2.5 text-[12px] text-[#2e2920] shadow-2xl">
          {toast}
        </div>
      )}
      {selectedDecision && view !== "cases" && (
        <div className="hidden" aria-hidden />
      )}
    </div>
  );
}
