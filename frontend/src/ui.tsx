import { type ReactNode } from "react";
import { X } from "lucide-react";
import { ACTION_STYLE, agentStyle, cx } from "./util";

export function Mark({ size = 34 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 64 64" aria-hidden>
      <path
        d="M6 32 C 15 12, 26 12, 32 24 C 38 12, 49 12, 58 32 C 49 52, 38 52, 32 40 C 26 52, 15 52, 6 32 Z"
        fill="none"
        stroke="#241f18"
        strokeWidth="4.5"
        strokeLinejoin="round"
      />
      <circle cx="32" cy="32" r="5.5" fill="#1f4b3f" />
    </svg>
  );
}

export function ActionBadge({ action, size = "md" }: { action: string; size?: "sm" | "md" | "lg" }) {
  const st = ACTION_STYLE[action] || ACTION_STYLE.allow;
  const sz =
    size === "sm"
      ? "px-1.5 py-[1px] text-[9.5px]"
      : size === "lg"
        ? "px-2.5 py-0.5 text-[12px]"
        : "px-2 py-[1px] text-[10.5px]";
  return (
    <span
      className={cx(
        "inline-flex items-center gap-1.5 rounded-[4px] border font-semibold tracking-[0.06em] mono",
        st.text,
        st.bg,
        st.border,
        sz,
      )}
    >
      <span className={cx("h-1.5 w-1.5 rounded-full", st.dot)} />
      {st.label}
    </span>
  );
}

export function AgentChip({ agent, showName = true }: { agent: string | null | undefined; showName?: boolean }) {
  const st = agentStyle(agent);
  return (
    <span
      className={cx(
        "inline-flex items-center gap-1 rounded-[4px] border px-1.5 py-[1px] text-[10px] font-medium tracking-wide",
        st.color,
        st.bg,
        st.border,
      )}
      title={st.label}
    >
      <span className={cx("h-1.5 w-1.5 rounded-full", st.dot)} />
      {showName && st.short}
    </span>
  );
}

export function SourceChip({ source }: { source: string }) {
  const cls =
    source === "memory"
      ? "text-[#1f5347] bg-[#e8f0ed] border-[#c2d6cf]"
      : source === "knowledge"
        ? "text-[#235a7a] bg-[#eaf2f7] border-[#c3d7e4]"
        : "text-[#5b4a86] bg-[#f0edf7] border-[#d6cfe8]";
  return (
    <span className={cx("inline-flex items-center rounded-[4px] border px-1.5 py-[1px] text-[10px] font-medium tracking-wide", cls)}>
      {source}
    </span>
  );
}

export function ScoreBar({ score, max = 12, tone = "teal" }: { score: number; max?: number; tone?: "teal" | "amber" | "rose" }) {
  const pct = Math.max(2, Math.min(100, (score / max) * 100));
  const color = tone === "rose" ? "bg-[#a63a2c]" : tone === "amber" ? "bg-[#b07a24]" : "bg-[#2b6b5b]";
  return (
    <div className="h-1.5 w-full rounded-full bg-[#e9e2d5] overflow-hidden">
      <div className={cx("h-full rounded-full", color)} style={{ width: `${pct}%` }} />
    </div>
  );
}

export function Stat({
  label,
  value,
  hint,
  tone = "default",
  icon,
}: {
  label: string;
  value: ReactNode;
  hint?: ReactNode;
  tone?: "default" | "teal" | "amber" | "rose" | "violet";
  icon?: ReactNode;
}) {
  const toneCls =
    tone === "teal"
      ? "text-[#1f5347]"
      : tone === "amber"
        ? "text-[#8a5a1f]"
        : tone === "rose"
          ? "text-[#8f2a20]"
          : tone === "violet"
            ? "text-[#5b4a86]"
            : "text-[#241f18]";
  return (
    <div className="panel-tight px-4 py-3">
      <div className="flex items-center justify-between text-[10px] tracking-[0.1em] uppercase text-[#8a8175]">
        <span>{label}</span>
        {icon}
      </div>
      <div className={cx("mt-1 font-serif text-[26px] leading-none font-semibold tabular", toneCls)}>{value}</div>
      {hint && <div className="mt-1 text-[11px] text-[#8a8175]">{hint}</div>}
    </div>
  );
}

export function Pill({
  children,
  tone = "slate",
  className,
}: {
  children: ReactNode;
  tone?: "slate" | "teal" | "amber" | "rose" | "violet" | "sky" | "fuchsia";
  className?: string;
}) {
  const map: Record<string, string> = {
    slate: "text-[#5b5449] bg-[#efebe2] border-[#d9d2c4]",
    teal: "text-[#1f5347] bg-[#e8f0ed] border-[#c2d6cf]",
    amber: "text-[#8a5a1f] bg-[#faf2df] border-[#e7d3a6]",
    rose: "text-[#8f2a20] bg-[#f9ece8] border-[#e6c5be]",
    violet: "text-[#5b4a86] bg-[#f0edf7] border-[#d6cfe8]",
    sky: "text-[#235a7a] bg-[#eaf2f7] border-[#c3d7e4]",
    fuchsia: "text-[#7b3b56] bg-[#f5ebf0] border-[#dfc5d1]",
  };
  return (
    <span className={cx("inline-flex items-center gap-1 rounded-[4px] border px-1.5 py-[1px] text-[10px] font-medium", map[tone], className)}>
      {children}
    </span>
  );
}

export function Spinner({ label }: { label?: string }) {
  return (
    <span className="inline-flex items-center gap-2 text-xs text-[#6d6457]">
      <span className="h-3.5 w-3.5 animate-spin rounded-full border-2 border-[#d9d0c0] border-t-[#1f4b3f]" />
      {label}
    </span>
  );
}

export function Modal({ title, onClose, children }: { title: string; onClose: () => void; children: ReactNode }) {
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-[#241f18]/35 p-4" onClick={onClose}>
      <div
        className="panel flex max-h-[86vh] w-full max-w-3xl flex-col overflow-hidden rise-in"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-center justify-between border-b border-[#e3dccd] px-4 py-3">
          <div className="serif text-[15px] font-semibold text-[#241f18]">{title}</div>
          <button className="rounded-md p-1 text-[#857b6c] hover:bg-[#efe9dc] hover:text-[#241f18]" onClick={onClose}>
            <X size={15} />
          </button>
        </div>
        <div className="overflow-auto p-4">{children}</div>
      </div>
    </div>
  );
}

export function Empty({ title, hint, icon }: { title: string; hint?: string; icon?: ReactNode }) {
  return (
    <div className="flex flex-col items-center justify-center gap-2 rounded-[10px] border border-dashed border-[#d6cdbd] px-6 py-12 text-center">
      <div className="text-[#b3a896]">{icon}</div>
      <div className="serif text-[15px] font-semibold text-[#3f3930]">{title}</div>
      {hint && <div className="max-w-md text-xs leading-relaxed text-[#857b6c]">{hint}</div>}
    </div>
  );
}

export function SectionTitle({ title, sub, right }: { title: string; sub?: string; right?: ReactNode }) {
  return (
    <div className="mb-3 flex items-end justify-between gap-3">
      <div>
        <h2 className="serif text-[16px] font-semibold tracking-tight text-[#241f18]">{title}</h2>
        {sub && <p className="mt-0.5 text-xs text-[#857b6c]">{sub}</p>}
      </div>
      {right}
    </div>
  );
}
