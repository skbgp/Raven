import { useCallback, useEffect, useMemo, useState } from "react";
import {
  AlertTriangle,
  ArrowRight,
  BarChart3,
  CheckCircle2,
  Gauge,
  Play,
  RefreshCw,
  ShieldAlert,
  Sparkles,
  Target,
} from "lucide-react";
import type { BenchStatus, BenchmarkResp } from "../types";
import { getJSON, postJSON } from "../api";
import { cx, fmtMoney, fmtNum, fmtPct, fmtTokens } from "../util";
import { Pill, SectionTitle, Spinner } from "../ui";

function meanOf(bench: BenchmarkResp | null, arm: string, key: string): number | null {
  const v = bench?.summary?.arms?.[arm]?.metrics?.[key];
  return v ? v.mean : null;
}

function totalOf(bench: BenchmarkResp | null, arm: string, key: string): number | null {
  const v = bench?.summary?.arms?.[arm]?.totals?.[key];
  return typeof v === "number" ? v : null;
}

function CompareBar({
  label,
  base,
  meko,
  format,
  max,
  lowerBetter,
}: {
  label: string;
  base: number;
  meko: number;
  format: (n: number) => string;
  max: number;
  lowerBetter?: boolean;
}) {
  const bw = Math.max(1.5, Math.min(100, (base / max) * 100));
  const mw = Math.max(1.5, Math.min(100, (meko / max) * 100));
  const good = lowerBetter ? meko < base : meko > base;
  return (
    <div>
      <div className="flex items-center justify-between text-[11px]">
        <span className="text-[#3f3930]">{label}</span>
        <span className="text-[10px] text-[#857b6c]">
          baseline <span className="text-[#3f3930] tabular">{format(base)}</span> → Raven{" "}
          <span className={cx("tabular font-semibold", good ? "text-[#1f5347]" : "text-[#2e2920]")}>{format(meko)}</span>
        </span>
      </div>
      <div className="mt-1 space-y-1">
        <div className="flex items-center gap-2">
          <span className="w-14 shrink-0 text-right text-[9px] uppercase tracking-wider text-[#857b6c]">baseline</span>
          <div className="h-2 flex-1 overflow-hidden rounded-full bg-[#efe8db]">
            <div className="h-full rounded-full bg-[#b3a793]" style={{ width: `${bw}%` }} />
          </div>
        </div>
        <div className="flex items-center gap-2">
          <span className="w-14 shrink-0 text-right text-[9px] uppercase tracking-wider text-[#1f5347]/80">raven</span>
          <div className="h-2 flex-1 overflow-hidden rounded-full bg-[#efe8db]">
            <div className="h-full rounded-full bg-[#2b6b5b]" style={{ width: `${mw}%` }} />
          </div>
        </div>
      </div>
    </div>
  );
}

export default function BenchmarkView({ onFinished }: { onFinished?: () => void }) {
  const [bench, setBench] = useState<BenchmarkResp | null>(null);
  const [status, setStatus] = useState<BenchStatus | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadLatest = useCallback(async () => {
    try {
      const b = await getJSON<BenchmarkResp>("/api/benchmark/latest");
      setBench(b);
    } catch {
      setBench(null);
    }
  }, []);

  const loadStatus = useCallback(async () => {
    try {
      const s = await getJSON<BenchStatus>("/api/benchmark/status");
      setStatus(s);
      return s;
    } catch {
      return null;
    }
  }, []);

  useEffect(() => {
    (async () => {
      setLoading(true);
      await Promise.all([loadLatest(), loadStatus()]);
      setLoading(false);
    })();
  }, [loadLatest, loadStatus]);

  useEffect(() => {
    if (!status?.running) return;
    const t = setInterval(async () => {
      const s = await loadStatus();
      if (s && !s.running) {
        await loadLatest();
        onFinished?.();
      }
    }, 2500);
    return () => clearInterval(t);
  }, [status?.running, loadStatus, loadLatest, onFinished]);

  const start = async () => {
    setError(null);
    try {
      const s = await postJSON<{ state: BenchStatus }>("/api/benchmark", { n: 10 });
      setStatus({ ...s.state, has_result: bench != null });
    } catch (e) {
      setError(String((e as Error).message || e));
      await loadStatus();
    }
  };

  const baseCatch = totalOf(bench, "baseline", "attacks_caught") ?? 0;
  const baseTotal = totalOf(bench, "baseline", "attacks_total") ?? 0;
  const mekoCatch = totalOf(bench, "meko", "attacks_caught") ?? 0;
  const mekoTotal = totalOf(bench, "meko", "attacks_total") ?? 0;
  const baseSaved = totalOf(bench, "baseline", "fraud_saved_pct") ?? 0;
  const mekoSaved = totalOf(bench, "meko", "fraud_saved_pct") ?? 0;
  const baseF1 = meanOf(bench, "baseline", "fraud_f1") ?? 0;
  const mekoF1 = meanOf(bench, "meko", "fraud_f1") ?? 0;
  const baseFpr = meanOf(bench, "baseline", "false_positive_rate") ?? 0;
  const mekoFpr = meanOf(bench, "meko", "false_positive_rate") ?? 0;
  const baseTok = meanOf(bench, "baseline", "tokens_per_decision") ?? 0;
  const mekoTok = meanOf(bench, "meko", "tokens_per_decision") ?? 0;
  const reduction = bench?.summary?.context_token_reduction_pct ?? null;
  const basePatterns = totalOf(bench, "baseline", "patterns_learned") ?? 0;
  const mekoPatterns = totalOf(bench, "meko", "patterns_learned") ?? 0;
  const baseEarly = meanOf(bench, "baseline", "early_detections") ?? 0;
  const mekoEarly = meanOf(bench, "meko", "early_detections") ?? 0;

  const strong = bench?.strong_baseline?.summary.arms.baseline_raw;
  const blocks = totalOf(bench, "meko", "benign_blocked");
  const checks = totalOf(bench, "meko", "benign_step_ups");
  const allAgent = totalOf(bench, "meko", "all_agent_tokens_per_decision");
  const perSeed = useMemo(() => {
    const map = new Map<number, { baseline?: BenchmarkResp["runs"][number]; meko?: BenchmarkResp["runs"][number] }>();
    for (const r of bench?.runs || []) {
      const row = map.get(r.seed) || {};
      if (r.arm === "baseline") row.baseline = r;
      if (r.arm === "meko") row.meko = r;
      map.set(r.seed, row);
    }
    return [...map.entries()].sort((a, b) => a[0] - b[0]);
  }, [bench]);

  const fmtCount = (n: number) => fmtNum(n);
  const fmtPctF = (n: number) => fmtPct(n * 100, 1);
  const fmtTokF = (n: number) => fmtNum(Math.round(n));

  return (
    <div className="flex h-full min-h-0 flex-col">
      <header className="flex flex-wrap items-center gap-3 border-b border-[#e2dacd] px-6 py-4">
        <div className="min-w-0 flex-1">
          <div className="flex items-center gap-2">
            <h1 className="text-lg font-semibold tracking-tight text-[#241f18]">Benchmark</h1>
            <span className="text-[11px] text-[#857b6c]">same simulator · same policy · same seeds · only the context architecture changes</span>
          </div>
          <p className="mt-1 text-[12px] text-[#857b6c]">
            Each seed replays the same synthetic payments with siloed history, shared Meko evidence and, when available, raw account logs.
          </p>
        </div>
        <div className="flex items-center gap-2">
          {bench && (
            <span className="text-[10px] text-[#857b6c] mono">
              {bench.seeds.length} seeds · {bench.duration_s}s · {bench.meko.engine}
            </span>
          )}
          <button
            onClick={() => void start()}
            disabled={status?.running}
            className="inline-flex items-center gap-1.5 rounded-lg border border-[#2b6b5b]/35 bg-[#2b6b5b]/10 px-3.5 py-2 text-[12px] font-medium text-[#1f5347] hover:bg-[#2b6b5b]/20 disabled:opacity-50"
          >
            {status?.running ? <RefreshCw size={12} className="animate-spin" /> : bench ? <RefreshCw size={12} /> : <Play size={12} />}
            {status?.running ? "Benchmark running…" : bench ? "Re-run benchmark (10 seeds)" : "Run the 10-seed benchmark"}
          </button>
        </div>
      </header>

      <div className="min-h-0 flex-1 overflow-y-auto px-6 py-4">
        {(error || status?.error) && (
          <div className="mb-3 rounded-lg border border-[#a63a2c]/30 bg-[#a63a2c]/10 px-3 py-2 text-[12px] text-[#8f2a20]">{error || status?.error}</div>
        )}

        {status?.running && (
          <div className="panel mb-4 p-4">
            <div className="flex items-center justify-between text-[12px] text-[#3f3930]">
              <span className="flex items-center gap-2">
                <Spinner /> Running benchmark — {status.done}/{status.total} runs
                {status.current ? ` · seed ${status.current.seed} (${status.current.arm})` : ""}
              </span>
              <span className="text-[11px] text-[#857b6c]">each Meko seed ≈ 60s · baseline seeds are instant</span>
            </div>
            <div className="mt-2 h-2 overflow-hidden rounded-full bg-[#efe8db]">
              <div className="h-full rounded-full bg-[#2b6b5b] transition-all" style={{ width: `${status.total ? (status.done / status.total) * 100 : 4}%` }} />
            </div>
          </div>
        )}

        {loading && !bench && (
          <div className="panel p-6 text-center text-[12px] text-[#655c4f]">
            <Spinner label="Loading benchmark results…" />
          </div>
        )}

        {!bench && !loading && !status?.running && (
          <div className="panel mx-auto max-w-2xl p-6 text-center">
            <BarChart3 size={26} className="mx-auto text-[#a89e8d]" />
            <h2 className="mt-3 text-lg font-semibold text-[#2e2920]">No benchmark results yet</h2>
            <p className="mt-1 text-[12px] text-[#857b6c]">
              Run the 10-seed benchmark with both baselines — takes about ten minutes against the local Meko engine.
              Results are written to <span className="mono">backend/raven/data/benchmark_latest.json</span>.
            </p>
            <button
              onClick={() => void start()}
              className="mt-4 inline-flex items-center gap-1.5 rounded-lg border border-[#2b6b5b]/35 bg-[#2b6b5b]/10 px-4 py-2 text-[12px] font-medium text-[#1f5347] hover:bg-[#2b6b5b]/20"
            >
              <Play size={12} /> Run the benchmark
            </button>
          </div>
        )}

        {bench && (
          <>
            {allAgent == null && (
              <p className="mb-4 rounded-lg border border-[#dfd0ae] bg-[#fbf4e5] px-4 py-3 text-[12px] text-[#78541d]">
                Recorded {bench.generated_at.slice(0, 10)} with earlier scoring and time windows.
                Re-run on local Meko to compare the updated policies and all-agent estimates.
              </p>
            )}
            {/* hero cards */}
            <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
              <div className="panel px-4 py-3.5">
                <div className="flex items-center justify-between text-[10px] uppercase tracking-wider text-[#857b6c]">
                  <span>Drain payments stopped</span>
                  <Target size={13} className="text-[#1f5347]" />
                </div>
                <div className="mt-1 flex items-baseline gap-2">
                  <span className="text-3xl font-bold tabular text-[#1f5347]">
                    {mekoCatch}/{mekoTotal}
                  </span>
                  <span className="text-[12px] text-[#857b6c]">
                    vs baseline <span className="text-[#3f3930]">{baseCatch}/{baseTotal}</span>
                  </span>
                </div>
                <div className="mt-1 text-[11px] text-[#857b6c]">
                  {mekoTotal ? fmtPct((mekoCatch / mekoTotal) * 100, 0) : "—"} catch rate vs{" "}
                  {baseTotal ? fmtPct((baseCatch / baseTotal) * 100, 0) : "—"} · early detections {mekoEarly.toFixed(1)} vs {baseEarly.toFixed(1)} per shift
                </div>
              </div>

              <div className="panel px-4 py-3.5">
                <div className="flex items-center justify-between text-[10px] uppercase tracking-wider text-[#857b6c]">
                  <span>Simulated fraud value stopped</span>
                  <ShieldAlert size={13} className="text-[#2e5f3f]" />
                </div>
                <div className="mt-1 flex items-baseline gap-2">
                  <span className="text-3xl font-bold tabular text-[#2e5f3f]">{fmtPct(mekoSaved, 1)}</span>
                  <span className="text-[12px] text-[#857b6c]">
                    vs baseline <span className="text-[#3f3930]">{fmtPct(baseSaved, 1)}</span>
                  </span>
                </div>
                <div className="mt-1 text-[11px] text-[#857b6c]">
                  Raven saved {fmtMoney(totalOf(bench, "meko", "fraud_saved") ?? 0, true)} of{" "}
                  {fmtMoney(totalOf(bench, "meko", "fraud_amount_total") ?? 0, true)} exposed across {bench.seeds.length} shifts
                </div>
              </div>

              <div className="panel px-4 py-3.5">
                <div className="flex items-center justify-between text-[10px] uppercase tracking-wider text-[#857b6c]">
                  <span>Est. decision prompt tokens</span>
                  <Sparkles size={13} className="text-[#235a7a]" />
                </div>
                <div className="mt-1 flex items-baseline gap-2">
                  <span className="text-3xl font-bold tabular text-[#235a7a]">{fmtNum(Math.round(mekoTok))}</span>
                  {reduction != null && (
                    <span className="rounded-md border border-[#2b6b5b]/30 bg-[#2b6b5b]/10 px-2 py-0.5 text-[11px] font-semibold text-[#1f5347]">
                      {reduction > 0 ? "−" : reduction < 0 ? "+" : ""}{Math.abs(reduction).toFixed(1)}% prompt
                    </span>
                  )}
                </div>
                <div className="mt-1 text-[11px] text-[#857b6c]">
                  Baseline {fmtNum(Math.round(baseTok))} · {allAgent == null
                    ? "Historical run, incomplete agent overhead"
                    : `Raven incl. all agents ${fmtNum(Math.round(allAgent))} per decision`}
                </div>
              </div>

              <div className="panel px-4 py-3.5">
                <div className="flex items-center justify-between text-[10px] uppercase tracking-wider text-[#857b6c]">
                  <span>Fraud F1 (decision quality)</span>
                  <Gauge size={13} className="text-[#5b4a86]" />
                </div>
                <div className="mt-1 flex items-baseline gap-2">
                  <span className="text-3xl font-bold tabular text-[#5b4a86]">{mekoF1.toFixed(3)}</span>
                  <span className="text-[12px] text-[#857b6c]">
                    vs baseline <span className="text-[#3f3930]">{baseF1.toFixed(3)}</span>
                  </span>
                </div>
                <div className="mt-1 text-[11px] text-[#857b6c]">
                  mean precision {fmtPct((meanOf(bench, "meko", "precision") ?? 0) * 100, 0)} · recall{" "}
                  {fmtPct((meanOf(bench, "meko", "recall") ?? 0) * 100, 0)} (baseline recall{" "}
                  {fmtPct((meanOf(bench, "baseline", "recall") ?? 0) * 100, 0)})
                </div>
              </div>

              <div className="panel px-4 py-3.5">
                <div className="flex items-center justify-between text-[10px] uppercase tracking-wider text-[#857b6c]">
                  <span>Mean false-positive rate</span>
                  <AlertTriangle size={13} className="text-[#8a5a1f]" />
                </div>
                <div className="mt-1 flex items-baseline gap-2">
                  <span className="text-3xl font-bold tabular text-[#8a5a1f]">{fmtPct(mekoFpr * 100, 1)}</span>
                  <span className="text-[12px] text-[#857b6c]">
                    vs baseline <span className="text-[#3f3930]">{fmtPct(baseFpr * 100, 1)}</span>
                  </span>
                </div>
                <div className="mt-1 text-[11px] text-[#857b6c]">
                  {blocks != null && checks != null
                    ? `${blocks} legitimate payments blocked · ${checks} step-ups passed`
                    : `${totalOf(bench, "meko", "false_positives") ?? "—"} legitimate payments flagged · breakdown unavailable`}
                </div>
              </div>

              <div className="panel px-4 py-3.5">
                <div className="flex items-center justify-between text-[10px] uppercase tracking-wider text-[#857b6c]">
                  <span>Attacker patterns learned</span>
                  <CheckCircle2 size={13} className="text-[#7b3b56]" />
                </div>
                <div className="mt-1 flex items-baseline gap-2">
                  <span className="text-3xl font-bold tabular text-[#7b3b56]">{mekoPatterns}</span>
                  <span className="text-[12px] text-[#857b6c]">
                    vs baseline <span className="text-[#3f3930]">{basePatterns}</span>
                  </span>
                </div>
                <div className="mt-1 text-[11px] text-[#857b6c]">
                  {totalOf(bench, "meko", "curation_action_changes") == null
                    ? "Promotions summed across shifts, including repeated pattern types"
                    : `Learned cases changed ${totalOf(bench, "meko", "curation_action_changes")} policy actions on fixed evidence`}
                </div>
              </div>
            </div>

            {strong && (
              <section className="panel mt-4 px-4 py-3 text-[12px] text-[#655c4f]">
                <h2 className="mb-1 font-semibold text-[#241f18]">Raw account logs vs Raven</h2>
                <p>Drains stopped {strong.totals.attacks_caught}/{strong.totals.attacks_total} vs {mekoCatch}/{mekoTotal}
                  {" · "}False positives {strong.totals.false_positives} vs {totalOf(bench, "meko", "false_positives")}
                  {" · "}Mean F1 {strong.metrics.fraud_f1.mean.toFixed(3)} vs {mekoF1.toFixed(3)}
                  {" · "}Estimated prompt tokens {fmtTokF(strong.metrics.tokens_per_decision.mean)} vs {fmtTokF(mekoTok)}</p>
              </section>
            )}

            {/* bars */}
            <div className="mt-4 grid gap-4 lg:grid-cols-[minmax(0,1.15fr)_minmax(0,1fr)]">
              <div className="panel p-4">
                <SectionTitle title="Side by side" sub={`Mean across ${bench.seeds.length} seeds · higher is better except false-positive rate and tokens`} />
                <div className="space-y-3.5">
                  <CompareBar label="Drain stop rate" base={totalOf(bench, "baseline", "attack_catch_rate") ?? 0} meko={totalOf(bench, "meko", "attack_catch_rate") ?? 0} format={fmtPctF} max={1} />
                  <CompareBar label="Recall on fraudulent payments" base={meanOf(bench, "baseline", "recall") ?? 0} meko={meanOf(bench, "meko", "recall") ?? 0} format={fmtPctF} max={1} />
                  <CompareBar label="Precision on flagged payments" base={meanOf(bench, "baseline", "precision") ?? 0} meko={meanOf(bench, "meko", "precision") ?? 0} format={fmtPctF} max={1} />
                  <CompareBar label="Fraud F1" base={baseF1} meko={mekoF1} format={(n) => n.toFixed(3)} max={1} />
                  <CompareBar label="Fraud $ saved" base={baseSaved / 100} meko={mekoSaved / 100} format={fmtPctF} max={1} />
                  <CompareBar label="False-positive rate (lower is better)" base={baseFpr} meko={mekoFpr} format={fmtPctF} max={Math.max(0.05, baseFpr, mekoFpr)} lowerBetter />
                  <CompareBar label="Est. decision prompt tokens (lower is better)" base={baseTok} meko={mekoTok} format={fmtTokF} max={Math.max(baseTok, mekoTok)} lowerBetter />
                </div>
              </div>

              <div className="panel p-4">
                <SectionTitle title="Per-seed results" sub={`${bench.seeds.length} independent synthetic worlds · each has 9 planted takeovers across 8 campaigns`} />
                <div className="overflow-x-auto">
                  <table className="w-full min-w-[420px] text-left text-[11px]">
                    <thead className="text-[10px] uppercase tracking-wider text-[#857b6c]">
                      <tr>
                        <th className="py-1.5 pr-2">seed</th>
                        <th className="px-2 py-1.5 text-right">caught (base → raven)</th>
                        <th className="px-2 py-1.5 text-right">F1 (base → raven)</th>
                        <th className="px-2 py-1.5 text-right">prompt tokens (base → raven)</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[#e9e2d6]">
                      {perSeed.map(([seed, row]) => (
                        <tr key={seed}>
                          <td className="py-1.5 pr-2 mono text-[#655c4f]">{seed}</td>
                          <td className="px-2 py-1.5 text-right tabular">
                            <span className="text-[#857b6c]">{row.baseline?.attacks_caught ?? "—"}</span>
                            <ArrowRight size={10} className="mx-1 inline text-[#a2988a]" />
                            <span className="font-semibold text-[#1f5347]">{row.meko?.attacks_caught ?? "—"}</span>
                            <span className="text-[#a2988a]">/{row.meko?.attacks_total ?? "—"}</span>
                          </td>
                          <td className="px-2 py-1.5 text-right tabular">
                            <span className="text-[#857b6c]">{row.baseline?.fraud_f1 != null ? Number(row.baseline.fraud_f1).toFixed(2) : "—"}</span>
                            <ArrowRight size={10} className="mx-1 inline text-[#a2988a]" />
                            <span className="font-semibold text-[#5b4a86]">{row.meko?.fraud_f1 != null ? Number(row.meko.fraud_f1).toFixed(2) : "—"}</span>
                          </td>
                          <td className="px-2 py-1.5 text-right tabular">
                            <span className="text-[#857b6c]">{row.baseline?.tokens_per_decision != null ? fmtTokens(Number(row.baseline.tokens_per_decision)) : "—"}</span>
                            <ArrowRight size={10} className="mx-1 inline text-[#a2988a]" />
                            <span className="font-semibold text-[#235a7a]">{row.meko?.tokens_per_decision != null ? fmtTokens(Number(row.meko.tokens_per_decision)) : "—"}</span>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
                <div className="mt-2 flex flex-wrap gap-1.5">
                  <Pill tone="teal">Per-seed observations</Pill>
                  <Pill tone="slate">baseline {fmtNum(totalOf(bench, "baseline", "decisions") ?? 0)} decisions</Pill>
                  <Pill tone="slate">raven {fmtNum(totalOf(bench, "meko", "decisions") ?? 0)} decisions</Pill>
                </div>
              </div>
            </div>

            {/* methodology */}
            <div className="panel mt-4 p-4">
              <SectionTitle title="How it was measured" sub="Written down so the numbers can be reproduced and challenged." />
              <ul className="grid gap-1.5 text-[12px] leading-relaxed text-[#655c4f] md:grid-cols-2">
                <li>
                  <span className="text-[#2e2920]">Same world, same policy.</span> Each seed builds a fresh synthetic bank (24 accounts,
                  10 days, ~1,000 events, 8 planted takeover campaigns = 9 victims). Both arms run the identical scoring rules
                  (<span className="mono">raven-policy-v1</span>: step-up ≥4, block ≥8).
                </li>
                <li>
                  <span className="text-[#2e2920]">Only context changes.</span> Baseline reads the full playbook (~2.1k tokens) plus its
                  own 40-transaction history on every decision; Raven’s agents read only what Meko retrieved.
                </li>
                <li>
                  Prompt estimates use four characters per token for each decision briefing. The benchmark runs without an LLM.
                  All-agent estimates also count signal handling and curation.
                </li>
                <li>
                  The simulator assumes attackers fail step-up checks and legitimate customers pass them.
                  A false positive can be a block or a step-up.
                </li>
                <li>
                  <span className="text-[#2e2920]">Fraud F1</span> is the F1 score over payment decisions flagged (step-up or block) against
                  the planted ground truth. <span className="text-[#2e2920]">Attacks caught</span> counts victims whose main drain
                  payment never left.
                </li>
                <li>
                  <span className="text-[#2e2920]">Reproduce:</span> <span className="mono text-[#3f3930]">python -m raven.cli bench --n 10 --strong</span>{" "}
                  (or <span className="mono text-[#3f3930]">scripts/bench.sh --strong</span>) with the seeds listed above. Raw rows are stored in{" "}
                  <span className="mono">backend/raven/data/benchmark_latest.json</span>.
                </li>
              </ul>
            </div>
          </>
        )}
      </div>
    </div>
  );
}
