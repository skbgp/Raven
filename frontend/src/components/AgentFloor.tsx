import {
  BrainCircuit,
  CreditCard,
  LifeBuoy,
  LogIn,
  Smartphone,
  type LucideIcon,
} from "lucide-react";
import type { AgentMeta, AgentStat, Run } from "../types";
import { agentStyle, cx, fmtNum, fmtTokens } from "../util";
import { AgentChip } from "../ui";

const AGENT_ICONS: Record<string, LucideIcon> = {
  "raven-login": LogIn,
  "raven-device": Smartphone,
  "raven-support": LifeBuoy,
  "raven-transaction": CreditCard,
  "raven-curator": BrainCircuit,
};

const FLOOR_AGENTS = [
  "raven-login",
  "raven-device",
  "raven-support",
  "raven-transaction",
  "raven-curator",
];

export function agentIcon(agent: string): LucideIcon {
  return AGENT_ICONS[agent] || LogIn;
}

export default function AgentFloor({
  agents,
  run,
  activity,
  lastAction,
}: {
  agents: AgentMeta[];
  run: Run | null;
  activity: Record<string, number>;
  lastAction: Record<string, string>;
}) {
  const metaBy = new Map(agents.map((a) => [a.agent, a]));
  const stats: Record<string, AgentStat> = run?.agent_stats || {};
  const baseline = run?.arm === "baseline";

  return (
    <div className="space-y-2.5">
      {FLOOR_AGENTS.map((agentId) => {
        const meta = metaBy.get(agentId);
        const st = agentStyle(agentId);
        const Icon = agentIcon(agentId);
        const stat = stats[agentId];
        const active = activity[agentId] ? Date.now() - activity[agentId] < 1600 : false;
        const muted = baseline && agentId !== "raven-transaction";
        const last = lastAction[agentId];
        return (
          <div
            key={agentId}
            className={cx(
              "panel-tight relative overflow-hidden px-3.5 py-3 transition-all duration-300",
              active && "glow-teal",
              muted && "opacity-45",
            )}
          >
            <div className="flex items-start gap-2.5">
              <div className={cx("mt-0.5 flex h-7 w-7 items-center justify-center rounded-lg border", st.bg, st.border)}>
                <Icon size={14} className={st.color} />
              </div>
              <div className="min-w-0 flex-1">
                <div className="flex items-center justify-between gap-2">
                  <div className="truncate text-[13px] font-semibold text-[#2e2920]">
                    {meta?.name || st.label}
                  </div>
                  <div className="flex items-center gap-1.5">
                    {active && <span className="text-[9px] uppercase tracking-wider text-[#1f5347]">working</span>}
                    <span
                      className={cx(
                        "h-1.5 w-1.5 rounded-full",
                        active ? cx(st.dot, "pulse-dot") : "bg-[#d9d0c0]",
                      )}
                    />
                  </div>
                </div>
                <div className="text-[10px] uppercase tracking-wider text-[#857b6c]">{meta?.role}</div>
                <div className="mt-1.5 flex flex-wrap items-center gap-x-3 gap-y-1 text-[11px] text-[#655c4f]">
                  <span className="tabular">
                    <span className="text-[#3f3930]">{fmtNum(stat?.actions)}</span> actions
                  </span>
                  {agentId !== "raven-transaction" && agentId !== "raven-curator" && (
                    <span className="tabular">
                      <span className="text-[#3f3930]">{fmtNum(stat?.signals)}</span> signals
                    </span>
                  )}
                  {agentId === "raven-transaction" && (
                    <span className="tabular">
                      <span className="text-[#3f3930]">{fmtNum(stat?.decisions)}</span> decisions
                    </span>
                  )}
                  {agentId === "raven-curator" && (
                    <span className="tabular">
                      <span className="text-[#3f3930]">{fmtNum(stat?.patterns)}</span> patterns learned
                    </span>
                  )}
                  <span className="tabular text-[#857b6c]">Σ {fmtTokens(stat?.tokens_context)} ctx tok</span>
                </div>
                {last && (
                  <div className="mt-1.5 truncate text-[11px] text-[#857b6c]" title={last}>
                    {last}
                  </div>
                )}
              </div>
            </div>
          </div>
        );
      })}
      {baseline && (
        <div className="rounded-lg border border-[#b07a24]/20 bg-[#b07a24]/5 px-3 py-2 text-[11px] text-[#8a5a1f]/85">
          Baseline arm: no shared memory. The other channel agents stay silent; the transaction
          agent reads the stuffed playbook and its own history only.
        </div>
      )}
    </div>
  );
}
