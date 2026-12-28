import { useState } from "react";
import {
  Activity,
  ArrowRight,
  BrainCircuit,
  Database,
  Gauge,
  Play,
  RotateCcw,
  ShieldAlert,
  Sparkles,
  Zap,
} from "lucide-react";
import type { Decision, Run, StateResp } from "../types";
import { cx, fmtNum, fmtShort, fmtTokens } from "../util";
import AgentFloor from "../components/AgentFloor";
import Feed from "../components/Feed";

const SPEEDS: { label: string; ms: number }[] = [
  { label: "Normal", ms: 60 },
  { label: "Fast", ms: 18 },
  { label: "Instant", ms: 0 },
  { label: "Slow (demo)", ms: 140 },
];

export default function LiveOps({
  state,
  run,
  live,
  activity,
  lastAction,
  onStart,
  onNavigate,
  selectedDecisionId,
  onSelectDecision,
  onLoadLatest,
  error,
}: {
  state: StateResp | null;
  run: Run | null;
  live: boolean;
  activity: Record<string, number>;
  lastAction: Record<string, string>;
  onStart: (opts: { arm: string; speed_ms: number }) => void;
  onNavigate: (v: "cases" | "memory" | "benchmark" | "ask") => void;
  selectedDecisionId?: string | null;
  onSelectDecision?: (d: Decision) => void;
  onLoadLatest?: () => void;
  error?: string | null;
}) {
  const [arm, setArm] = useState<"meko" | "baseline">("meko");
  const [speed, setSpeed] = useState<number>(60);
  const scenario = state?.scenario;
  const events = run?.events || [];
  const running = run?.status === "running" || live;
  const m = run?.metrics || {};
  const decisions = run?.decisions || [];
  const blocks = decisions.filter((d) => d.action === "block").length;
  const stepups = decisions.filter((d) => d.action === "step_up").length;
  const meko = run?.meko;
  const mekoConnected = state?.meko?.connected ?? false;

  return (
    <div className="flex h-full min-h-0 flex-col">
      {/* header */}
      <header className="flex flex-wrap items-center gap-3 border-b border-[#e2dacd] px-6 py-4">
        <div className="min-w-0 flex-1">
          <div className="flex items-center gap-2">
            <h1 className="text-lg font-semibold tracking-tight text-[#241f18]">Live Operations</h1>
            {running && (
              <span className="inline-flex items-center gap-1.5 rounded-md border border-[#2b6b5b]/30 bg-[#2b6b5b]/10 px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wider text-[#1f5347]">
                <span className="h-1.5 w-1.5 rounded-full bg-[#2b6b5b] pulse-dot" /> live
              </span>
            )}
            {run && (
              <span className="mono rounded-md border border-[#d7cebe] bg-[#f5f0e5] px-2 py-0.5 text-[10px] text-[#655c4f]">
                {run.arm} arm · run {run.run_id}
              </span>
            )}
          </div>
          <p className="mt-1 text-[12px] text-[#857b6c]">
            {scenario
              ? `Signature shift · ${scenario.days} days · ${scenario.accounts} accounts · ${fmtNum(scenario.events)} events · ${scenario.campaigns?.length || 8} planted takeover campaigns (${scenario.campaigns?.map((c) => c.type.replace("_", " ")).filter((v, i, a) => a.indexOf(v) === i).join(", ")})`
              : "Connecting to Raven…"}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <div className="flex overflow-hidden rounded-lg border border-[#d7cebe]">
            {(["meko", "baseline"] as const).map((a) => (
              <button
                key={a}
                disabled={running}
                onClick={() => setArm(a)}
                className={cx(
                  "px-3 py-1.5 text-[11px] font-medium transition-colors disabled:opacity-50",
                  arm === a
                    ? a === "meko"
                      ? "bg-[#2b6b5b]/15 text-[#1f5347]"
                      : "bg-[#b07a24]/15 text-[#8a5a1f]"
                    : "text-[#655c4f] hover:text-[#2e2920]",
                )}
                title={a === "meko" ? "Raven with shared Meko memory" : "Same agents without shared memory"}
              >
                {a === "meko" ? "Raven (Meko)" : "Baseline (siloed)"}
              </button>
            ))}
          </div>
          <select
            value={speed}
            disabled={running}
            onChange={(e) => setSpeed(Number(e.target.value))}
            className="rounded-lg border border-[#d7cebe] bg-[#f7f2e9] px-2.5 py-1.5 text-[11px] text-[#3f3930] outline-none disabled:opacity-50"
            title="Replay speed"
          >
            {SPEEDS.map((s) => (
              <option key={s.ms} value={s.ms}>
                {s.label}
              </option>
            ))}
          </select>
          <button
            disabled={running || !mekoConnected}
            onClick={() => onStart({ arm, speed_ms: speed })}
            className={cx(
              "inline-flex items-center gap-1.5 rounded-lg px-3.5 py-2 text-[12px] font-semibold transition-all",
              running || !mekoConnected
                ? "cursor-not-allowed border border-[#d9d0c1] bg-[#f5f0e5] text-[#857b6c]"
                : "border border-[#241f18] bg-[#241f18] text-[#f7f3ea] hover:bg-[#3a342b] glow-teal",
            )}
          >
            {running ? (
              <>
                <RotateCcw size={13} className="animate-spin" /> Shift running…
              </>
            ) : (
              <>
                <Play size={13} /> Start signature shift
              </>
            )}
          </button>
        </div>
      </header>

      {error && (
        <div className="mx-6 mt-3 rounded-lg border border-[#a63a2c]/30 bg-[#a63a2c]/10 px-3 py-2 text-[12px] text-[#8f2a20]">
          {error}
        </div>
      )}

      {!run && (
        <div className="flex flex-1 items-center justify-center p-6">
          <div className="panel max-w-2xl p-6">
            <div className="flex items-center gap-2 text-[11px] font-semibold uppercase tracking-[0.18em] text-[#1f5347]">
              <ShieldAlert size={14} /> Theme 03 · Remember the Attacker
            </div>
            <h2 className="mt-2 text-2xl font-semibold tracking-tight text-[#241f18]">
              One agent’s learning becomes every agent’s advantage.
            </h2>
            <p className="mt-2 text-[13px] leading-relaxed text-[#655c4f]">
              Watch four channel agents — login, device, support and transaction — work a synthetic
              bank shift together. They share risk signals through one Meko datapack, score every
              payment with a decision trace, and the curator promotes confirmed attacker patterns to
              a second intel datapack so later takeovers are caught earlier.
            </p>
            <div className="mt-4 grid gap-2 sm:grid-cols-3">
              {[
                ["996 events", "10 simulated days, 24 accounts"],
                ["8 takeover campaigns", "SIM swap, device farm, vishing, card testing"],
                ["2 Meko datapacks", "raven-signals + raven-intel"],
              ].map(([a, b]) => (
                <div key={a} className="rounded-lg border border-[#e2dacd] bg-[#faf6ef] px-3 py-2">
                  <div className="text-[13px] font-semibold text-[#2e2920]">{a}</div>
                  <div className="text-[11px] text-[#857b6c]">{b}</div>
                </div>
              ))}
            </div>
            <div className="mt-5 flex flex-wrap items-center gap-2">
              <button
                disabled={!mekoConnected}
                onClick={() => onStart({ arm: "meko", speed_ms: 60 })}
                className="inline-flex items-center gap-1.5 rounded-lg border border-[#2b6b5b]/40 bg-[#2b6b5b]/15 px-4 py-2 text-[12px] font-semibold text-[#f7f3ea] hover:bg-[#2b6b5b]/25 disabled:opacity-40"
              >
                <Play size={13} /> Start signature shift (Raven + Meko)
              </button>
              {state?.latest_run && onLoadLatest && (
                <button
                  onClick={onLoadLatest}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-[#d7cebe] px-3.5 py-2 text-[12px] text-[#3f3930] hover:bg-[#f3eee3]"
                >
                  Load latest run <ArrowRight size={12} />
                </button>
              )}
              {!mekoConnected && (
                <span className="text-[11px] text-[#8f2a20]/85">
                  Meko is offline — run ./scripts/meko.sh (or start Meko on :7777).
                </span>
              )}
            </div>
          </div>
        </div>
      )}

      {run && (
        <div className="grid min-h-0 flex-1 grid-cols-1 gap-4 p-5 xl:grid-cols-[minmax(0,1fr)_330px]">
          {/* left: stream */}
          <div className="flex min-h-0 flex-col gap-3">
            {/* stat strip */}
            <div className="grid grid-cols-2 gap-2 sm:grid-cols-3 lg:grid-cols-6">
              {[
                { label: "Decisions", value: fmtNum(decisions.length), icon: <Gauge size={12} />, tone: "text-[#241f18]" },
                { label: "Blocks", value: fmtNum(blocks), icon: <ShieldAlert size={12} />, tone: "text-[#8f2a20]" },
                { label: "Step-ups", value: fmtNum(stepups), icon: <Activity size={12} />, tone: "text-[#8a5a1f]" },
                { label: "Shared signals", value: fmtNum(run.signals.length), icon: <Database size={12} />, tone: "text-[#1f5347]" },
                { label: "Patterns learned", value: fmtNum(run.patterns.filter((p) => p.new).length), icon: <BrainCircuit size={12} />, tone: "text-[#7b3b56]" },
                { label: "Meko calls", value: fmtShort(meko?.tool_calls), icon: <Sparkles size={12} />, tone: "text-[#235a7a]" },
              ].map((s) => (
                <div key={s.label} className="panel-tight px-3 py-2">
                  <div className="flex items-center justify-between text-[10px] uppercase tracking-wider text-[#857b6c]">
                    {s.label}
                    {s.icon}
                  </div>
                  <div className={cx("mt-0.5 text-lg font-semibold tabular", s.tone)}>{s.value}</div>
                </div>
              ))}
            </div>

            {run.status === "complete" && (
              <div className="flex flex-wrap items-center gap-x-4 gap-y-1 rounded-xl border border-[#4f7f5a]/20 bg-[#4f7f5a]/[0.05] px-4 py-2.5 text-[12px] text-[#3f3930]">
                <span className="font-semibold text-[#2e5f3f]">Shift complete</span>
                <span>
                  caught <span className="font-semibold text-[#2e5f3f]">{String(m.attacks_caught ?? 0)}/{String(m.attacks_total ?? 0)}</span> attacks
                </span>
                <span>
                  fraud saved <span className="font-semibold text-[#2e5f3f]">{String(m.fraud_saved_pct ?? 0)}%</span>
                </span>
                <span>
                  F1 <span className="font-semibold text-[#241f18]">{String(m.fraud_f1 ?? "—")}</span>
                </span>
                <span>
                  false positives <span className="font-semibold text-[#241f18]">{String(m.false_positives ?? 0)}</span>
                  {m.benign_blocked != null && m.benign_step_ups != null &&
                    ` (${m.benign_blocked} blocked, ${m.benign_step_ups} passed step-up)`}
                </span>
                <button
                  onClick={() => onNavigate("cases")}
                  className="ml-auto inline-flex items-center gap-1 rounded-md border border-[#2b6b5b]/30 bg-[#2b6b5b]/10 px-2.5 py-1 text-[11px] font-medium text-[#1f5347] hover:bg-[#2b6b5b]/20"
                >
                  Review decisions <ArrowRight size={12} />
                </button>
              </div>
            )}

            <div className="panel flex min-h-0 flex-1 flex-col overflow-hidden">
              <div className="flex items-center justify-between border-b border-[#e2dacd] px-4 py-2.5">
                <div className="flex items-center gap-2 text-[11px] font-semibold uppercase tracking-wider text-[#655c4f]">
                  <Zap size={13} className="text-[#1f5347]" /> Event stream
                </div>
                <div className="text-[10px] text-[#a2988a]">
                  {`${fmtNum(events.length)} in view · newest first`}
                </div>
              </div>
              <div className="min-h-0 flex-1 overflow-y-auto">
                <Feed
                  events={events}
                  selectedDecisionId={selectedDecisionId}
                  onSelectDecision={onSelectDecision}
                  onOpenCases={() => onNavigate("cases")}
                />
              </div>
            </div>
          </div>

          {/* right column */}
          <div className="flex min-h-0 flex-col gap-3 overflow-y-auto pr-0.5">
            <div>
              <div className="mb-2 text-[11px] font-semibold uppercase tracking-wider text-[#857b6c]">Agent floor</div>
              <AgentFloor agents={state?.agents || []} run={run} activity={activity} lastAction={lastAction} />
            </div>

            <div className="panel-tight px-3.5 py-3">
              <div className="flex items-center justify-between">
                <div className="text-[11px] font-semibold uppercase tracking-wider text-[#655c4f]">Meko shared memory</div>
                <Database size={13} className="text-[#1f5347]" />
              </div>
              <div className="mt-2 grid grid-cols-2 gap-x-3 gap-y-1.5 text-[11px] text-[#655c4f]">
                <span>tool calls</span>
                <span className="text-right tabular text-[#2e2920]">{fmtNum(meko?.tool_calls)}</span>
                <span>context searches</span>
                <span className="text-right tabular text-[#2e2920]">{fmtNum(meko?.context_searches)}</span>
                <span>memories written</span>
                <span className="text-right tabular text-[#2e2920]">{fmtNum(meko?.memory_adds)}</span>
                <span>decision traces</span>
                <span className="text-right tabular text-[#2e2920]">{fmtNum(meko?.conversation_turns)}</span>
                <span>evidence artifacts</span>
                <span className="text-right tabular text-[#2e2920]">{fmtNum(meko?.artifacts_put)}</span>
                <span>tokens Meko saved</span>
                <span className="text-right tabular text-[#1f5347]">{fmtTokens(meko?.tokens_saved)}</span>
              </div>
              <button
                onClick={() => onNavigate("memory")}
                className="mt-2.5 flex w-full items-center justify-center gap-1 rounded-md border border-[#d7cebe] py-1.5 text-[11px] text-[#3f3930] hover:bg-[#f3eee3]"
              >
                Open Flock Memory <ArrowRight size={11} />
              </button>
            </div>

            {run.status === "complete" && (
              <div className="panel-tight px-3.5 py-3">
                <div className="text-[11px] font-semibold uppercase tracking-wider text-[#655c4f]">Next</div>
                <button
                  onClick={() => onNavigate("benchmark")}
                  className="mt-2 flex w-full items-center justify-between rounded-md border border-[#d7cebe] px-2.5 py-2 text-left text-[12px] text-[#3f3930] hover:bg-[#f3eee3]"
                >
                  <span>See 10-seed benchmark vs baseline</span>
                  <ArrowRight size={12} />
                </button>
                <button
                  onClick={() => onNavigate("ask")}
                  className="mt-1.5 flex w-full items-center justify-between rounded-md border border-[#d7cebe] px-2.5 py-2 text-left text-[12px] text-[#3f3930] hover:bg-[#f3eee3]"
                >
                  <span>Ask the copilot why a payment was blocked</span>
                  <ArrowRight size={12} />
                </button>
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
