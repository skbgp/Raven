import { useMemo } from "react";
import {
  AlertTriangle,
  BrainCircuit,
  CheckCircle2,
  CreditCard,
  FileCheck2,
  Flag,
  KeyRound,
  LifeBuoy,
  LogIn,
  PhoneOutgoing,
  Radio,
  Rocket,
  Smartphone,
  Sparkles,
  UserPen,
  UserPlus,
  type LucideIcon,
} from "lucide-react";
import type { Decision, RunEvent, Signal } from "../types";
import { agentStyle, cx, eventTone, fmtClock, fmtMoney, signalColor, signalLabel } from "../util";
import { ActionBadge, AgentChip } from "../ui";

const ICONS: Record<string, LucideIcon> = {
  login: LogIn,
  password_reset: KeyRound,
  device_enroll: Smartphone,
  sim_swap: PhoneOutgoing,
  profile_change: UserPen,
  support_ticket: LifeBuoy,
  beneficiary_add: UserPlus,
  transaction: CreditCard,
};

function EventRow({ ev }: { ev: RunEvent }) {
  const payload = (ev as { event?: Record<string, unknown> }).event || {};
  const etype = String(payload.type || "");
  const Icon = ICONS[etype] || Radio;
  const routed = (ev as { routed_to?: string | null }).routed_to;
  const summary = String(payload.summary || "");
  const acct = String(payload.account_id || "");
  const clock = fmtClock(String(payload.ts || ""));
  const isDecisionEvent = Boolean(payload.requires_decision) || etype === "transaction" && routed === "raven-transaction" && (ev as { decision_hint?: boolean }).decision_hint;
  return (
    <div className="feed-in flex items-start gap-2.5 px-4 py-[7px] hover:bg-[#f6f1e7]">
      <span className="mt-[3px] w-[42px] shrink-0 text-right text-[10px] mono text-[#a2988a]">{clock}</span>
      <Icon size={13} className={cx("mt-[3px] shrink-0", eventTone(etype))} />
      <div className="min-w-0 flex-1">
        <div className="flex flex-wrap items-center gap-x-2 gap-y-1 text-[12px] leading-snug">
          <span className="mono text-[10px] text-[#857b6c]">{acct}</span>
          <span className="text-[#3f3930]">{summary}</span>
        </div>
      </div>
      {routed && !isDecisionEvent && (
        <span className="mt-[1px] shrink-0">
          <AgentChip agent={routed} showName={false} />
        </span>
      )}
    </div>
  );
}

function SignalRow({ sig, reasoning, onFocus }: { sig: Signal; reasoning?: string; onFocus?: () => void }) {
  return (
    <div className="feed-in flex items-start gap-2.5 px-4 py-2 hover:bg-[#f6f1e7]" onClick={onFocus}>
      <span className="mt-[3px] w-[42px] shrink-0 text-right text-[10px] mono text-[#a2988a]">{fmtClock(sig.ts)}</span>
      <Flag size={13} className={cx("mt-[4px] shrink-0", sig.severity === "high" ? "text-[#8f2a20]" : "text-[#8a5a1f]")} />
      <div className="min-w-0 flex-1">
        <div className="flex flex-wrap items-center gap-1.5">
          <AgentChip agent={sig.agent} />
          <span className="text-[11px] text-[#655c4f]">shared a risk signal on</span>
          <span className="mono text-[11px] text-[#2e2920]">{sig.account}</span>
          {sig.types.map((t) => (
            <span key={t} className={cx("rounded border px-1.5 py-[1px] text-[10px] font-medium", signalColor(t))}>
              {signalLabel(t)}
            </span>
          ))}
        </div>
        {reasoning && <div className="mt-1 line-clamp-2 text-[11px] leading-relaxed text-[#857b6c]">{reasoning}</div>}
      </div>
    </div>
  );
}

function DecisionRow({
  decision,
  selected,
  onSelect,
}: {
  decision: Decision;
  selected?: boolean;
  onSelect?: (d: Decision) => void;
}) {
  return (
    <div
      className={cx(
        "feed-in mx-3 my-1.5 cursor-pointer rounded-xl border px-3.5 py-2.5 transition-colors",
        decision.action === "block"
          ? "border-[#a63a2c]/25 bg-[#a63a2c]/[0.06] hover:bg-[#a63a2c]/[0.09]"
          : decision.action === "step_up"
            ? "border-[#b07a24]/25 bg-[#b07a24]/[0.05] hover:bg-[#b07a24]/[0.08]"
            : "border-[#4f7f5a]/15 bg-[#4f7f5a]/[0.03] hover:bg-[#4f7f5a]/[0.06]",
        selected && "ring-1 ring-[#1f5347]/35",
      )}
      onClick={() => onSelect?.(decision)}
    >
      <div className="flex items-center gap-2">
        <ActionBadge action={decision.action} />
        <span className="mono text-[11px] text-[#3f3930]">{decision.decision_id}</span>
        <span className="mono text-[11px] text-[#857b6c]">{decision.account}</span>
        {decision.holder && <span className="truncate text-[11px] text-[#857b6c]">· {decision.holder}</span>}
        <span className="ml-auto text-[10px] mono text-[#a2988a]">{fmtClock(decision.ts)}</span>
      </div>
      <div className="mt-1.5 flex flex-wrap items-baseline gap-x-2 gap-y-0.5">
        <span className="text-[15px] font-semibold text-[#241f18] tabular">{fmtMoney(decision.amount)}</span>
        <span className="text-[11px] text-[#857b6c]">to {decision.merchant || "merchant"}</span>
        <span className="ml-auto rounded bg-[#efe8db] px-1.5 py-0.5 text-[10px] mono text-[#3f3930]">
          risk {decision.score}
        </span>
      </div>
      <div className="mt-1 line-clamp-2 text-[11px] leading-relaxed text-[#655c4f]">{decision.summary}</div>
      <div className="mt-1.5 flex flex-wrap items-center gap-1.5">
        {decision.factors
          .filter((f) => f.weight > 0)
          .slice(0, 4)
          .map((f) => (
            <span
              key={f.name}
              className="rounded border border-[#d9d0c1] bg-[#f5f0e5] px-1.5 py-0.5 text-[10px] text-[#655c4f]"
            >
              {f.label} <span className="mono text-[#3f3930]">+{f.weight}</span>
            </span>
          ))}
        {decision.factors.filter((f) => f.weight > 0).length > 4 && (
          <span className="text-[10px] text-[#a2988a]">+{decision.factors.filter((f) => f.weight > 0).length - 4} more</span>
        )}
      </div>
    </div>
  );
}

export default function Feed({
  events,
  selectedDecisionId,
  onSelectDecision,
  onOpenCases,
}: {
  events: RunEvent[];
  selectedDecisionId?: string | null;
  onSelectDecision?: (d: Decision) => void;
  onOpenCases?: () => void;
}) {
  // newest first for the live feed
  const items = useMemo(() => events.slice().reverse(), [events]);

  return (
    <div className="divide-y divide-[#eee8dc]">
      {items.map((ev, i) => {
        const kind = ev.kind;
        const key = `${ev.seq ?? i}-${kind}`;
        if (kind === "day") {
          return (
            <div key={key} className="feed-in sticky top-0 z-10 flex items-center gap-3 bg-[#fdfbf6]/95 px-4 py-1.5 backdrop-blur">
              <span className="h-px flex-1 bg-[#e9e2d5]" />
              <span className="text-[10px] font-semibold uppercase tracking-[0.2em] text-[#857b6c]">
                Day {String((ev as { day?: number }).day ?? "")}
              </span>
              <span className="h-px flex-1 bg-[#e9e2d5]" />
            </div>
          );
        }
        if (kind === "event") return <EventRow key={key} ev={ev} />;
        if (kind === "signal") {
          const sig = (ev as { signal?: Signal }).signal;
          if (!sig) return null;
          return <SignalRow key={key} sig={sig} reasoning={String((ev as { reasoning?: string }).reasoning || "")} />;
        }
        if (kind === "decision") {
          const d = (ev as { decision?: Decision }).decision;
          if (!d) return null;
          return (
            <DecisionRow
              key={key}
              decision={d}
              selected={selectedDecisionId === d.decision_id}
              onSelect={(dec) => {
                onSelectDecision?.(dec);
                onOpenCases?.();
              }}
            />
          );
        }
        if (kind === "pattern") {
          const p = (ev as { pattern?: { pattern: string; account: string; text: string; promoted: boolean } }).pattern;
          if (!p) return null;
          return (
            <div key={key} className="feed-in mx-3 my-1.5 rounded-xl border border-[#8d4c68]/30 bg-[#8d4c68]/[0.07] px-3.5 py-2.5">
              <div className="flex items-center gap-2">
                <BrainCircuit size={14} className="text-[#7b3b56]" />
                <span className="text-[11px] font-semibold uppercase tracking-wider text-[#7b3b56]">
                  Learned pattern → intel
                </span>
                <span className="rounded border border-[#8d4c68]/30 bg-[#8d4c68]/10 px-1.5 py-0.5 text-[10px] mono text-[#7b3b56]">
                  {p.pattern}
                </span>
                {p.promoted && (
                  <span className="ml-auto text-[10px] text-[#7b3b56]/80">promoted to collective knowledge</span>
                )}
              </div>
              <div className="mt-1.5 text-[11px] leading-relaxed text-[#655c4f]">{p.text}</div>
            </div>
          );
        }
        if (kind === "agent_action") {
          const agent = String((ev as { agent?: string }).agent || "");
          const title = String((ev as { title?: string }).title || "");
          const detail = String((ev as { detail?: string }).detail || "");
          const st = agentStyle(agent);
          return (
            <div key={key} className="feed-in flex items-start gap-2.5 px-4 py-[7px] hover:bg-[#f6f1e7]">
              <span className="mt-[3px] w-[42px] shrink-0 text-right text-[10px] mono text-[#a2988a]">{fmtClock(String(ev.at || ""))}</span>
              <Sparkles size={12} className={cx("mt-[4px] shrink-0", st.color)} />
              <div className="min-w-0 flex-1">
                <div className="flex flex-wrap items-center gap-1.5">
                  <AgentChip agent={agent} />
                  <span className="text-[12px] text-[#3f3930]">{title}</span>
                </div>
                {detail && <div className="mt-0.5 line-clamp-2 text-[11px] text-[#857b6c]">{detail}</div>}
              </div>
            </div>
          );
        }
        if (kind === "run_started") {
          return (
            <div key={key} className="feed-in mx-3 my-2 rounded-xl border border-[#2b6b5b]/25 bg-[#2b6b5b]/[0.06] px-3.5 py-2.5">
              <div className="flex items-center gap-2 text-[12px] font-semibold text-[#1f5347]">
                <Rocket size={13} /> Shift started · {String((ev as { arm?: string }).arm)} arm · seed{" "}
                {String((ev as { seed?: number }).seed)}
              </div>
              <div className="mt-1 text-[11px] text-[#655c4f]">
                {(ev as { scenario?: { accounts?: number; events?: number; campaigns?: unknown[] } }).scenario?.accounts} accounts ·{" "}
                {(ev as { scenario?: { events?: number } }).scenario?.events} events ·{" "}
                {(ev as { scenario?: { campaigns?: unknown[] } }).scenario?.campaigns?.length} planted takeover campaigns
              </div>
            </div>
          );
        }
        if (kind === "preparing") {
          return (
            <div key={key} className="feed-in mx-3 my-2 rounded-xl border border-[#ddd4c6] bg-[#f6f1e7] px-3.5 py-2.5 text-[12px] text-[#3f3930]">
              <span className="pulse-dot">Preparing Meko datapacks and agent sessions…</span>
            </div>
          );
        }
        if (kind === "run_complete") {
          const m = (ev as { metrics?: Record<string, unknown> }).metrics || {};
          return (
            <div key={key} className="feed-in mx-3 my-2 rounded-xl border border-[#4f7f5a]/25 bg-[#4f7f5a]/[0.06] px-3.5 py-3">
              <div className="flex items-center gap-2 text-[12px] font-semibold text-[#2e5f3f]">
                <CheckCircle2 size={14} /> Shift complete
              </div>
              <div className="mt-1.5 flex flex-wrap gap-x-4 gap-y-1 text-[11px] text-[#3f3930]">
                <span>
                  attacks caught <span className="font-semibold text-[#2e5f3f]">{String(m.attacks_caught ?? 0)}/{String(m.attacks_total ?? 0)}</span>
                </span>
                <span>
                  fraud saved <span className="font-semibold text-[#2e5f3f]">{String(m.fraud_saved_pct ?? 0)}%</span>
                </span>
                <span>
                  false positives <span className="font-semibold text-[#2e2920]">{String(m.false_positives ?? 0)}</span>
                </span>
                <span>
                  patterns learned <span className="font-semibold text-[#7b3b56]">{String(m.patterns_learned ?? 0)}</span>
                </span>
              </div>
              <button
                onClick={onOpenCases}
                className="mt-2 rounded-md border border-[#4f7f5a]/30 bg-[#4f7f5a]/10 px-2.5 py-1 text-[11px] font-medium text-[#2e5f3f] hover:bg-[#4f7f5a]/20"
              >
                Open the Case Room →
              </button>
            </div>
          );
        }
        if (kind === "error") {
          return (
            <div key={key} className="feed-in mx-3 my-1.5 flex items-start gap-2 rounded-xl border border-[#a63a2c]/30 bg-[#a63a2c]/[0.07] px-3.5 py-2 text-[11px] text-[#8f2a20]">
              <AlertTriangle size={13} className="mt-[2px] shrink-0" />
              <span>{String((ev as { message?: string }).message || "error")}</span>
            </div>
          );
        }
        if (kind === "signal_focus" || kind === "noop") return null;
        return null;
      })}
      {items.length === 0 && (
        <div className="flex flex-col items-center justify-center gap-2 px-6 py-16 text-center text-[#857b6c]">
          <FileCheck2 size={22} className="text-[#a89e8d]" />
          <div className="text-sm text-[#655c4f]">No shift loaded</div>
          <div className="max-w-xs text-xs">Start a signature shift to watch the agent team work — or load the latest run from the top bar.</div>
        </div>
      )}
    </div>
  );
}
