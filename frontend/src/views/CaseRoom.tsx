import { useMemo, useState } from "react";
import { Filter, Gavel, ShieldAlert, Target } from "lucide-react";
import type { Decision, Run } from "../types";
import { cx, fmtClock, fmtMoney, fmtNum } from "../util";
import { ActionBadge, Empty, Pill, SectionTitle } from "../ui";
import DecisionDetail from "../components/DecisionDetail";

type FilterId = "all" | "block" | "step_up" | "allow" | "missed" | "fp";

const FILTERS: { id: FilterId; label: string }[] = [
  { id: "all", label: "All" },
  { id: "block", label: "Blocked" },
  { id: "step_up", label: "Step-up" },
  { id: "allow", label: "Allowed" },
  { id: "missed", label: "Missed fraud" },
  { id: "fp", label: "False positives" },
];

export default function CaseRoom({
  run,
  selectedDecisionId,
  onSelect,
  onAsk,
  onViewArtifact,
  onStartShift,
  llmProvider,
}: {
  run: Run | null;
  selectedDecisionId: string | null;
  onSelect: (id: string | null) => void;
  onAsk: (q: string) => void;
  onViewArtifact: (hash: string, filename: string) => void;
  onStartShift: () => void;
  llmProvider?: string;
}) {
  const [filter, setFilter] = useState<FilterId>("all");

  const decisions = run?.decisions || [];
  const filtered = useMemo(() => {
    return decisions.filter((d) => {
      switch (filter) {
        case "block":
          return d.action === "block";
        case "step_up":
          return d.action === "step_up";
        case "allow":
          return d.action === "allow";
        case "missed":
          return d.is_fraud && d.action === "allow";
        case "fp":
          return !d.is_fraud && d.action !== "allow";
        default:
          return true;
      }
    });
  }, [decisions, filter]);

  const selected: Decision | null = useMemo(() => {
    if (!selectedDecisionId) return null;
    return decisions.find((d) => d.decision_id === selectedDecisionId) || null;
  }, [decisions, selectedDecisionId]);

  const counts = useMemo(
    () => ({
      total: decisions.length,
      block: decisions.filter((d) => d.action === "block").length,
      step_up: decisions.filter((d) => d.action === "step_up").length,
      allow: decisions.filter((d) => d.action === "allow").length,
      missed: decisions.filter((d) => d.is_fraud && d.action === "allow").length,
      fp: decisions.filter((d) => !d.is_fraud && d.action !== "allow").length,
      fraud: decisions.filter((d) => d.is_fraud).length,
    }),
    [decisions],
  );

  if (!run) {
    return (
      <div className="flex h-full items-center justify-center p-6">
        <div className="max-w-md text-center">
          <Gavel size={26} className="mx-auto text-[#a89e8d]" />
          <h2 className="mt-3 text-lg font-semibold text-[#2e2920]">Case Room</h2>
          <p className="mt-1 text-[13px] text-[#857b6c]">
            Every payment decision, the evidence Meko returned, the rules that fired and the trace behind it.
          </p>
          <button
            onClick={onStartShift}
            className="mt-4 rounded-lg border border-[#2b6b5b]/30 bg-[#2b6b5b]/10 px-3.5 py-2 text-[12px] font-medium text-[#1f5347] hover:bg-[#2b6b5b]/20"
          >
            Start a signature shift
          </button>
        </div>
      </div>
    );
  }

  const m = run.metrics || {};

  return (
    <div className="flex h-full min-h-0 flex-col">
      <header className="flex flex-wrap items-center gap-3 border-b border-[#e2dacd] px-6 py-4">
        <div className="min-w-0 flex-1">
          <div className="flex items-center gap-2">
            <h1 className="text-lg font-semibold tracking-tight text-[#241f18]">Case Room</h1>
            <span className="mono rounded-md border border-[#d7cebe] bg-[#f5f0e5] px-2 py-0.5 text-[10px] text-[#655c4f]">
              {run.arm} arm · run {run.run_id}
            </span>
          </div>
          <p className="mt-1 text-[12px] text-[#857b6c]">
            {fmtNum(counts.total)} decisions · {fmtNum(counts.fraud)} fraudulent payments planted ·{" "}
            <span className="text-[#2e5f3f]">{String(m.attacks_caught ?? 0)}/{String(m.attacks_total ?? 0)} drains stopped</span> ·{" "}
            F1 <span className="text-[#3f3930]">{String(m.fraud_f1 ?? "—")}</span>
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-1.5">
          <Filter size={12} className="mr-1 text-[#857b6c]" />
          {FILTERS.map((f) => (
            <button
              key={f.id}
              onClick={() => setFilter(f.id)}
              className={cx(
                "rounded-md border px-2 py-1 text-[11px] transition-colors",
                filter === f.id
                  ? "border-[#2b6b5b]/35 bg-[#2b6b5b]/10 text-[#1f5347]"
                  : "border-[#d9d0c1] text-[#655c4f] hover:text-[#2e2920]",
              )}
            >
              {f.label}
              <span className="ml-1.5 text-[10px] text-[#857b6c]">
                {f.id === "all"
                  ? counts.total
                  : f.id === "block"
                    ? counts.block
                    : f.id === "step_up"
                      ? counts.step_up
                      : f.id === "allow"
                        ? counts.allow
                        : f.id === "missed"
                          ? counts.missed
                          : counts.fp}
              </span>
            </button>
          ))}
        </div>
      </header>

      <div className="grid min-h-0 flex-1 grid-cols-1 gap-0 lg:grid-cols-[380px_minmax(0,1fr)]">
        {/* list */}
        <div className="min-h-0 overflow-y-auto border-r border-[#e2dacd]">
          {filtered.length === 0 && (
            <div className="p-5">
              <Empty title="No decisions in this filter" hint="Try another filter, or start a new shift." icon={<ShieldAlert size={22} />} />
            </div>
          )}
          {filtered.map((d) => (
            <button
              key={d.decision_id}
              onClick={() => onSelect(d.decision_id)}
              className={cx(
                "block w-full border-b border-[#e7e0d3] px-4 py-2.5 text-left transition-colors",
                selectedDecisionId === d.decision_id ? "bg-[#2b6b5b]/[0.07]" : "hover:bg-[#f6f1e7]",
              )}
            >
              <div className="flex items-center gap-2">
                <ActionBadge action={d.action} size="sm" />
                <span className="mono text-[11px] text-[#655c4f]">{d.account}</span>
                <span className="ml-auto text-[12px] font-semibold tabular text-[#2e2920]">{fmtMoney(d.amount, true)}</span>
              </div>
              <div className="mt-1 flex items-center gap-2 text-[10px] text-[#857b6c]">
                <span className="mono">{d.decision_id}</span>
                <span className="mono">{fmtClock(d.ts)}</span>
                <span className="truncate">{d.merchant}</span>
                <span className="ml-auto rounded bg-[#efe8db] px-1.5 py-0.5 mono text-[#655c4f]">risk {d.score}</span>
              </div>
              <div className="mt-1 flex items-center gap-1.5">
                {d.is_fraud ? (
                  <Pill tone={d.action !== "allow" ? "rose" : "amber"}>
                    <Target size={9} /> fraud · {d.stage}
                  </Pill>
                ) : (
                  <Pill tone="slate">legit</Pill>
                )}
                {d.artifact && <Pill tone="sky">evidence bundle</Pill>}
                {d.action !== "allow" && d.is_fraud && <Pill tone="teal">caught</Pill>}
                {!d.is_fraud && d.action === "step_up" && <Pill tone="amber">step-up passed</Pill>}
                {!d.is_fraud && d.action === "block" && <Pill tone="rose">false block</Pill>}
                {d.is_fraud && d.action === "allow" && <Pill tone="rose">missed</Pill>}
              </div>
            </button>
          ))}
        </div>

        {/* detail */}
        <div className="min-h-0 overflow-y-auto p-5">
          {selected ? (
            <div className="panel p-5 rise-in">
              <DecisionDetail decision={selected} onAsk={onAsk} onViewArtifact={onViewArtifact} llmProvider={llmProvider} />
            </div>
          ) : (
            <div className="h-full">
              <SectionTitle
                title="Pick a decision"
                sub="Every block, step-up and allow is reconstructable: the factors that fired, the exact Meko retrieval with scores, the tool calls, and the artifact bundle."
              />
              <div className="grid gap-2 sm:grid-cols-3">
                {[
                  ["Blocked", counts.block, "text-[#8f2a20]"],
                  ["Step-up", counts.step_up, "text-[#8a5a1f]"],
                  ["Allowed", counts.allow, "text-[#2e5f3f]"],
                ].map(([label, n, tone]) => (
                  <div key={String(label)} className="panel-tight px-4 py-3">
                    <div className="text-[10px] uppercase tracking-wider text-[#857b6c]">{String(label)}</div>
                    <div className={cx("mt-0.5 text-2xl font-semibold tabular", String(tone))}>{String(n)}</div>
                  </div>
                ))}
              </div>
              <div className="mt-4 panel-tight p-4 text-[12px] leading-relaxed text-[#655c4f]">
                <div className="font-medium text-[#3f3930]">Trace walkthroughs</div>
                <p className="mt-1">
                  Open any decision to see the full “why”: e.g. a SIM-swap takeover (sim_swap + password_reset + new_device +
                  new_beneficiary → block), a device-farm case citing CONFIRMED PATTERN DEVICE-FARM-ATO, or a legitimate
                  new-phone purchase that gets a step-up and passes.
                </p>
                <button onClick={() => onAsk("Why was A-1025's transfer blocked?")} className="mt-2 rounded-md border border-[#2b6b5b]/30 bg-[#2b6b5b]/10 px-2.5 py-1 text-[11px] font-medium text-[#1f5347] hover:bg-[#2b6b5b]/20">
                  Ask the copilot about a decision →
                </button>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
