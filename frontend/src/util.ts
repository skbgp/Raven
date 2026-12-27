export function cx(...parts: (string | false | null | undefined)[]): string {
  return parts.filter(Boolean).join(" ");
}

export function fmtMoney(n: number | undefined | null, compact = false): string {
  const v = Number(n ?? 0);
  if (compact && Math.abs(v) >= 1000) {
    return `$${(v / 1000).toFixed(v >= 10000 ? 0 : 1)}k`;
  }
  return v.toLocaleString("en-US", { style: "currency", currency: "USD", minimumFractionDigits: 2, maximumFractionDigits: 2 });
}

export function fmtNum(n: number | undefined | null): string {
  return Number(n ?? 0).toLocaleString("en-US");
}

export function fmtPct(x: number | undefined | null, digits = 1): string {
  const v = Number(x ?? 0);
  return `${v.toFixed(digits)}%`;
}

export function fmtTokens(n: number | undefined | null): string {
  const v = Number(n ?? 0);
  if (v >= 1_000_000) return `${(v / 1_000_000).toFixed(2)}M`;
  if (v >= 10_000) return `${(v / 1000).toFixed(1)}k`;
  return fmtNum(v);
}

export function fmtShort(n: number | undefined | null): string {
  const v = Number(n ?? 0);
  if (v >= 1_000_000) return `${(v / 1_000_000).toFixed(2)}M`;
  if (v >= 10_000) return `${(v / 1000).toFixed(1)}k`;
  return fmtNum(v);
}

export function fmtClock(ts: string | undefined | null): string {
  if (!ts) return "";
  // Show the simulated event clock (UTC) as HH:MM
  const m = ts.match(/T(\d{2}):(\d{2})/);
  return m ? `${m[1]}:${m[2]}` : ts.slice(0, 16);
}

export function fmtDay(ts: string | undefined | null): string {
  if (!ts) return "";
  return ts.slice(0, 10);
}

export function fmtDateTime(ts: string | undefined | null): string {
  if (!ts) return "";
  return `${ts.slice(0, 10)} ${fmtClock(ts)}`;
}

export function clamp(x: number, lo: number, hi: number): number {
  return Math.max(lo, Math.min(hi, x));
}

export const AGENTS: Record<
  string,
  { short: string; label: string; color: string; bg: string; border: string; dot: string; hex: string }
> = {
  "raven-login": {
    short: "Login",
    label: "Login agent",
    color: "text-[#235a7a]",
    bg: "bg-[#eaf2f7]",
    border: "border-[#c3d7e4]",
    dot: "bg-[#3d789c]",
    hex: "#3d789c",
  },
  "raven-device": {
    short: "Device",
    label: "Device agent",
    color: "text-[#5b4a86]",
    bg: "bg-[#f0edf7]",
    border: "border-[#d6cfe8]",
    dot: "bg-[#6e5c9c]",
    hex: "#6e5c9c",
  },
  "raven-support": {
    short: "Support",
    label: "Support agent",
    color: "text-[#8a5a1f]",
    bg: "bg-[#f8f1e2]",
    border: "border-[#e5d5b3]",
    dot: "bg-[#a5762f]",
    hex: "#a5762f",
  },
  "raven-transaction": {
    short: "Transaction",
    label: "Transaction agent",
    color: "text-[#1f5347]",
    bg: "bg-[#e8f0ed]",
    border: "border-[#c2d6cf]",
    dot: "bg-[#2b6b5b]",
    hex: "#2b6b5b",
  },
  "raven-curator": {
    short: "Curator",
    label: "Curator agent",
    color: "text-[#7b3b56]",
    bg: "bg-[#f5ebf0]",
    border: "border-[#dfc5d1]",
    dot: "bg-[#8d4c68]",
    hex: "#8d4c68",
  },
  "raven-archive": {
    short: "Archive",
    label: "Archive",
    color: "text-[#5b5449]",
    bg: "bg-[#efebe2]",
    border: "border-[#d9d2c4]",
    dot: "bg-[#8b8272]",
    hex: "#8b8272",
  },
  "raven-copilot": {
    short: "Copilot",
    label: "Analyst copilot",
    color: "text-[#235a7a]",
    bg: "bg-[#eaf2f7]",
    border: "border-[#c3d7e4]",
    dot: "bg-[#3d789c]",
    hex: "#3d789c",
  },
};

export function agentStyle(agent: string | null | undefined) {
  return (
    AGENTS[agent || ""] || {
      short: agent ? agent.replace("raven-", "") : "intel",
      label: agent || "intel",
      color: "text-[#5b5449]",
      bg: "bg-[#efebe2]",
      border: "border-[#d9d2c4]",
      dot: "bg-[#8b8272]",
      hex: "#8b8272",
    }
  );
}

export const ACTION_STYLE: Record<string, { label: string; text: string; bg: string; border: string; dot: string }> = {
  allow: { label: "ALLOW", text: "text-[#2e5f3f]", bg: "bg-[#edf3ea]", border: "border-[#c9dcc5]", dot: "bg-[#4f7f5a]" },
  step_up: { label: "STEP-UP", text: "text-[#8a5a1f]", bg: "bg-[#faf2df]", border: "border-[#e7d3a6]", dot: "bg-[#b07a24]" },
  block: { label: "BLOCK", text: "text-[#8f2a20]", bg: "bg-[#f9ece8]", border: "border-[#e6c5be]", dot: "bg-[#a63a2c]" },
};

export const SIGNAL_LABEL: Record<string, string> = {
  sim_swap: "SIM swap",
  profile_change: "Profile change",
  password_reset_anomaly: "Suspicious password reset",
  password_reset: "Password reset",
  new_device_enrollment: "New device enrolled",
  new_device_login: "Login from new device",
  unusual_login: "Unusual location login",
  shared_device: "Shared device (farm)",
  shared_beneficiary: "Shared beneficiary (mule)",
  new_beneficiary: "New beneficiary",
  card_testing_micro: "Card-testing micro burst",
  payment_decision: "Payment decision",
};

export function signalLabel(t: string): string {
  return SIGNAL_LABEL[t] || t.replace(/_/g, " ");
}

export const SIGNAL_COLOR: Record<string, string> = {
  sim_swap: "text-[#8f2a20] bg-[#f9ece8] border-[#e6c5be]",
  profile_change: "text-[#8f2a20] bg-[#f9ece8] border-[#e6c5be]",
  password_reset_anomaly: "text-[#8a5a1f] bg-[#faf2df] border-[#e7d3a6]",
  password_reset: "text-[#5b5449] bg-[#efebe2] border-[#d9d2c4]",
  new_device_enrollment: "text-[#5b4a86] bg-[#f0edf7] border-[#d6cfe8]",
  new_device_login: "text-[#235a7a] bg-[#eaf2f7] border-[#c3d7e4]",
  unusual_login: "text-[#235a7a] bg-[#eaf2f7] border-[#c3d7e4]",
  shared_device: "text-[#7b3b56] bg-[#f5ebf0] border-[#dfc5d1]",
  shared_beneficiary: "text-[#8a5a1f] bg-[#faf2df] border-[#e7d3a6]",
  new_beneficiary: "text-[#5b5449] bg-[#efebe2] border-[#d9d2c4]",
  card_testing_micro: "text-[#1f5347] bg-[#e8f0ed] border-[#c2d6cf]",
  payment_decision: "text-[#5b5449] bg-[#efebe2] border-[#d9d2c4]",
};

export function signalColor(t: string): string {
  return SIGNAL_COLOR[t] || "text-[#5b5449] bg-[#efebe2] border-[#d9d2c4]";
}

export const SOURCE_STYLE: Record<string, string> = {
  memory: "text-[#1f5347] bg-[#e8f0ed] border-[#c2d6cf]",
  knowledge: "text-[#235a7a] bg-[#eaf2f7] border-[#c3d7e4]",
  conversation: "text-[#5b4a86] bg-[#f0edf7] border-[#d6cfe8]",
};

export function sourceStyle(s: string): string {
  return SOURCE_STYLE[s] || "text-[#5b5449] bg-[#efebe2] border-[#d9d2c4]";
}

export const EVENT_ICON: Record<string, string> = {
  login: "LogIn",
  password_reset: "KeyRound",
  device_enroll: "Smartphone",
  sim_swap: "PhoneOutgoing",
  profile_change: "UserPen",
  support_ticket: "LifeBuoy",
  beneficiary_add: "UserPlus",
  transaction: "CreditCard",
  decision: "Gavel",
};

export function eventTone(type: string): string {
  switch (type) {
    case "sim_swap":
    case "profile_change":
      return "text-[#a5762f]";
    case "device_enroll":
      return "text-[#6e5c9c]";
    case "password_reset":
      return "text-[#3d789c]";
    case "login":
      return "text-[#7a97ad]";
    case "beneficiary_add":
      return "text-[#8d4c68]";
    case "transaction":
      return "text-[#2b6b5b]";
    default:
      return "text-[#8b8272]";
  }
}
