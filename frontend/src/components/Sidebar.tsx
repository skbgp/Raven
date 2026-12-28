import {
  Activity,
  BarChart3,
  Database,
  Gavel,
  MessageCircleQuestion,
  type LucideIcon,
} from "lucide-react";
import type { StateResp } from "../types";
import { cx } from "../util";
import { Mark } from "../ui";

export type ViewId = "live" | "cases" | "memory" | "benchmark" | "ask";

const NAV: { id: ViewId; label: string; icon: LucideIcon; hint: string }[] = [
  { id: "live", label: "Live Operations", icon: Activity, hint: "Watch the agent team work a shift" },
  { id: "cases", label: "Case Room", icon: Gavel, hint: "Every decision, trace and evidence" },
  { id: "memory", label: "Flock Memory", icon: Database, hint: "Search and browse the Meko datapacks" },
  { id: "benchmark", label: "Benchmark", icon: BarChart3, hint: "Raven vs context-stuffing baseline" },
  { id: "ask", label: "Ask Raven", icon: MessageCircleQuestion, hint: "Analyst copilot with citations" },
];

export default function Sidebar({
  view,
  onNavigate,
  state,
  runStatus,
  decisionCount,
  signalCount,
  benchReduction,
}: {
  view: ViewId;
  onNavigate: (v: ViewId) => void;
  state: StateResp | null;
  runStatus?: string;
  decisionCount?: number;
  signalCount?: number;
  benchReduction?: number | null;
}) {
  const meko = state?.meko;
  return (
    <aside className="flex h-full w-[236px] shrink-0 flex-col border-r border-[#ded5c4] bg-[#f6f2e9]">
      {/* brand */}
      <div className="px-5 pt-6 pb-5">
        <div className="flex items-center gap-2.5">
          <Mark size={30} />
          <div>
            <div className="serif text-[21px] font-bold leading-none tracking-[0.04em] text-[#241f18]">Raven</div>
            <div className="serif mt-1 text-[11px] italic leading-none text-[#857b6c]">the flock remembers</div>
          </div>
        </div>
      </div>

      {/* nav */}
      <div className="px-3">
        <div className="mb-1.5 px-3 text-[10px] font-semibold tracking-[0.14em] uppercase text-[#a49a89]">Console</div>
        <nav className="space-y-0.5">
          {NAV.map((item) => {
            const Icon = item.icon;
            const active = view === item.id;
            let badge: string | null = null;
            if (item.id === "cases" && decisionCount) badge = String(decisionCount);
            if (item.id === "memory" && signalCount) badge = String(signalCount);
            if (item.id === "benchmark" && benchReduction != null) badge = `${benchReduction > 0 ? "−" : benchReduction < 0 ? "+" : ""}${Math.round(Math.abs(benchReduction))}%`;
            if (item.id === "live" && runStatus === "running") badge = "live";
            return (
              <button
                key={item.id}
                onClick={() => onNavigate(item.id)}
                title={item.hint}
                className={cx(
                  "group flex w-full items-center gap-2.5 rounded-md px-3 py-[7px] text-left text-[13px] transition-colors",
                  active
                    ? "bg-[#241f18] text-[#f6f2e9]"
                    : "text-[#4d463b] hover:bg-[#ebe4d6] hover:text-[#241f18]",
                )}
              >
                <Icon size={14} className={active ? "text-[#d8cfbe]" : "text-[#9a907f] group-hover:text-[#5b5449]"} />
                <span className="flex-1 font-medium">{item.label}</span>
                {badge && (
                  <span
                    className={cx(
                      "rounded-[3px] px-1.5 py-[1px] text-[9.5px] font-semibold mono",
                      active
                        ? "bg-[#3a342b] text-[#e9e2d3]"
                        : "bg-[#e9e2d4] text-[#6d6457]",
                    )}
                  >
                    {badge}
                  </span>
                )}
              </button>
            );
          })}
        </nav>
      </div>

      <div className="flex-1" />

      {/* meko status */}
      <div className="mx-3 mb-3 rounded-lg border border-[#e0d8c9] bg-[#fbf8f1] px-3 py-2.5">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2">
            <span
              className={cx(
                "h-2 w-2 rounded-full",
                meko?.connected ? "bg-[#3d7a54] pulse-dot" : "bg-[#a63a2c]",
              )}
            />
            <span className="text-[10.5px] font-semibold tracking-[0.08em] uppercase text-[#3f3930]">
              Meko {meko?.connected ? "connected" : "offline"}
            </span>
          </div>
          <span className="rounded-[3px] border border-[#d9d0c0] px-1.5 py-[1px] text-[9px] uppercase tracking-wider text-[#857b6c]">
            {meko?.mode || "—"}
          </span>
        </div>
        {meko?.connected ? (
          <>
            <div className="mt-1.5 truncate text-[10px] mono text-[#8a8175]">{meko.url}</div>
            <div className="mt-1.5 flex flex-wrap gap-1">
              {(meko.datapacks || [])
                .filter((d) => d.name !== "default" && !d.name.includes("bench"))
                .map((d) => (
                  <span
                    key={d.id}
                    className="rounded-[3px] border border-[#ddd4c4] bg-[#f4eee2] px-1.5 py-[1px] text-[9px] mono text-[#6d6457]"
                    title={d.id}
                  >
                    {d.name}
                  </span>
                ))}
            </div>
          </>
        ) : (
          <div className="mt-1.5 text-[10px] text-[#a63a2c]">
            {meko?.error || "start Meko: ./scripts/meko.sh"}
          </div>
        )}
        <div className="mt-2 border-t border-[#e6dfd1] pt-1.5 text-[10px] text-[#8a8175]">
          LLM: <span className="text-[#5b5449]">{meko?.llm?.provider || "template"}</span>
          {meko?.llm?.provider && meko.llm.provider !== "template" ? " · copilot & review" : ""}
        </div>
      </div>

      <div className="px-5 pb-4 text-[10px] leading-relaxed text-[#9a907f]">
        <span className="serif italic">Built on Meko · ContextCon 2026</span>
        <div className="mono mt-0.5">v{state?.version || "0.1.0"} · Theme 03</div>
      </div>
    </aside>
  );
}
