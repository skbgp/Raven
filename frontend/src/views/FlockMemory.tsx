import { useCallback, useEffect, useMemo, useState } from "react";
import {
  BookOpen,
  BrainCircuit,
  Database,
  FileJson,
  Flag,
  Gavel,
  RefreshCw,
  Search,
  Sparkles,
} from "lucide-react";
import type { ArtifactRec, Overview, SearchResp } from "../types";
import { getJSON } from "../api";
import { cx, fmtDateTime, fmtNum, fmtTokens, signalColor, signalLabel } from "../util";
import { ActionBadge, AgentChip, Empty, Pill, SectionTitle, SourceChip, Spinner } from "../ui";

type Tab = "signals" | "intel" | "artifacts";

const PLAYBOOKS = [
  ["01_ato_playbook.md", "Account takeover rules ATO-1…ATO-4"],
  ["02_card_testing_playbook.md", "Card testing: micro-burst then cash-out"],
  ["03_device_farm_and_rings.md", "Shared infrastructure & mule rings"],
  ["04_support_social_engineering_playbook.md", "SIM swap, profile change, vishing"],
  ["05_decision_policy_and_step_up.md", "Score bands, step-up outcomes, explainability"],
];

function parseMemory(text: string): {
  kind: "decision" | "signal" | "pattern" | "other";
  account?: string;
  types: string[];
  action?: string;
} {
  const t = text || "";
  const account = t.match(/\bon (A-\d{4})\b/)?.[1];
  if (t.startsWith("DECISION [")) {
    const parts = t.split(" · ");
    return { kind: "decision", account, types: [], action: (parts[1] || "").trim().toLowerCase() };
  }
  if (t.startsWith("RISK SIGNAL [")) {
    const parts = t.split(" · ");
    const types = (parts[1] || "")
      .split(",")
      .map((x) => x.trim())
      .filter(Boolean);
    return { kind: "signal", account, types };
  }
  if (t.startsWith("CONFIRMED PATTERN")) return { kind: "pattern", account, types: [] };
  return { kind: "other", account, types: [] };
}

export default function FlockMemory({
  refreshKey,
  artifacts,
  onViewArtifact,
}: {
  refreshKey: number;
  artifacts: ArtifactRec[];
  onViewArtifact: (hash: string, filename: string) => void;
}) {
  const [overview, setOverview] = useState<Overview | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [tab, setTab] = useState<Tab>("signals");
  const [query, setQuery] = useState("");
  const [searching, setSearching] = useState(false);
  const [searchResp, setSearchResp] = useState<SearchResp | null>(null);
  const [searchError, setSearchError] = useState<string | null>(null);
  const [memFilter, setMemFilter] = useState<"all" | "risk_signal" | "decision_record">("all");

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const o = await getJSON<Overview>("/api/meko/overview");
      setOverview(o);
    } catch (e) {
      setError(String((e as Error).message || e));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load, refreshKey]);

  const runSearch = async (q?: string) => {
    const term = (q ?? query).trim();
    if (!term) return;
    setSearching(true);
    setSearchError(null);
    try {
      const r = await getJSON<SearchResp>(`/api/meko/search?q=${encodeURIComponent(term)}&limit=8`);
      setSearchResp(r);
    } catch (e) {
      setSearchError(String((e as Error).message || e));
    } finally {
      setSearching(false);
    }
  };

  const sigDp = overview?.datapacks?.signals;
  const intelDp = overview?.datapacks?.intel;

  const signalMems = useMemo(() => {
    const rows = [...(sigDp?.memories || [])].sort((a, b) => (b.created_at || "").localeCompare(a.created_at || ""));
    return rows.filter((m) => {
      if (memFilter === "all") return true;
      const parsed = parseMemory(m.text || "");
      const metaType = (m.metadata?.type as string) || "";
      if (memFilter === "risk_signal") return metaType === "risk_signal" || parsed.kind === "signal";
      return metaType === "decision_record" || parsed.kind === "decision";
    });
  }, [sigDp, memFilter]);

  const intelPromoted = useMemo(() => {
    const rows = [...(intelDp?.promoted || [])].sort((a, b) => (b.promoted_at || b.created_at || "").localeCompare(a.promoted_at || a.created_at || ""));
    return rows;
  }, [intelDp]);

  const dpCells = (dp: typeof sigDp, firstLabel: string, firstValue: string) => {
    const m = dp?.metrics;
    return [
      [firstLabel, firstValue],
      ["context size", `${fmtTokens(m?.context_size?.tokens)} tok`],
      ["searches", fmtNum(m?.searches)],
      ["efficiency", m?.context_efficiency?.saved_pct != null ? `${m.context_efficiency.saved_pct}%` : "—"],
      ["tokens saved", fmtTokens(m?.context_efficiency?.tokens_saved)],
      ["relevance", m?.context_relevance?.relevant_pct != null ? `${m.context_relevance.relevant_pct}%` : "—"],
    ] as [string, string][];
  };

  return (
    <div className="flex h-full min-h-0 flex-col">
      <header className="flex flex-wrap items-center gap-3 border-b border-[#e2dacd] px-6 py-4">
        <div className="min-w-0 flex-1">
          <div className="flex items-center gap-2">
            <h1 className="text-lg font-semibold tracking-tight text-[#241f18]">Flock Memory</h1>
            <span className="text-[11px] text-[#857b6c]">live Meko datapacks · shared by every agent</span>
          </div>
          <p className="mt-1 text-[12px] text-[#857b6c]">
            Search the same Meko endpoint the agents use. Every result is a real <span className="mono">context_search</span> with
            relevance scores and Meko’s own token-savings estimate.
          </p>
        </div>
        <button
          onClick={() => void load()}
          className="inline-flex items-center gap-1.5 rounded-lg border border-[#d7cebe] px-3 py-1.5 text-[11px] text-[#3f3930] hover:bg-[#f3eee3]"
        >
          <RefreshCw size={12} className={loading ? "animate-spin" : ""} /> Refresh
        </button>
      </header>

      <div className="min-h-0 flex-1 overflow-y-auto px-6 py-4">
        {/* search */}
        <div className="panel p-4">
          <div className="flex flex-wrap items-center gap-2">
            <div className="relative min-w-[260px] flex-1">
              <Search size={14} className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-[#857b6c]" />
              <input
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "Enter") void runSearch();
                }}
                placeholder="Search both datapacks — e.g. “device farm”, “A-1025”, “why was the transfer blocked”, “sim swap pattern”"
                className="w-full rounded-lg border border-[#d7cebe] bg-[#f7f2e9] py-2 pl-9 pr-3 text-[12px] text-[#2e2920] outline-none placeholder:text-[#a2988a] focus:border-[#2b6b5b]/40"
              />
            </div>
            <button
              onClick={() => void runSearch()}
              disabled={searching || !query.trim()}
              className="inline-flex items-center gap-1.5 rounded-lg border border-[#2b6b5b]/35 bg-[#2b6b5b]/10 px-3.5 py-2 text-[12px] font-medium text-[#1f5347] hover:bg-[#2b6b5b]/20 disabled:opacity-40"
            >
              {searching ? <RefreshCw size={12} className="animate-spin" /> : <Sparkles size={12} />} Search Meko
            </button>
          </div>
          <div className="mt-2 flex flex-wrap gap-1.5">
            {["device farm", "A-1025", "CONFIRMED PATTERN", "sim swap password reset", "card testing", "shared beneficiary"].map((s) => (
              <button
                key={s}
                onClick={() => {
                  setQuery(s);
                  void runSearch(s);
                }}
                className="rounded-md border border-[#d9d0c1] px-2 py-0.5 text-[10.5px] text-[#655c4f] hover:border-[#2b6b5b]/30 hover:text-[#1f5347]"
              >
                {s}
              </button>
            ))}
          </div>

          {searchError && <div className="mt-2 text-[11px] text-[#8f2a20]">{searchError}</div>}

          {searchResp && (
            <div className="mt-3 rounded-xl border border-[#e2dacd] bg-[#faf6ef]">
              <div className="flex flex-wrap items-center gap-x-4 gap-y-1 border-b border-[#e2dacd] px-3 py-2 text-[11px] text-[#655c4f]">
                <span>
                  <span className="text-[#2e2920]">{fmtNum(searchResp.total)}</span> result(s) for{" "}
                  <span className="mono text-[#3f3930]">“{searchResp.query}”</span>
                </span>
                <span className="text-[#1f5347]">
                  Meko saved ~{fmtNum(searchResp.token_savings?.saved)} tokens vs {fmtNum(searchResp.token_savings?.baseline)} if raw
                </span>
                {searchResp.calls?.map((c, i) => (
                  <span key={i} className="mono text-[#857b6c]">
                    {c.datapack}: {c.hits ?? 0} hits · {c.top_score ?? 0}
                  </span>
                ))}
              </div>
              <div className="max-h-[340px] divide-y divide-[#ebe5d8] overflow-y-auto">
                {searchResp.results.length === 0 && (
                  <div className="px-3 py-6 text-center text-[12px] text-[#857b6c]">No matches in either datapack.</div>
                )}
                {searchResp.results.slice(0, 14).map((h) => (
                  <div key={`${h.datapack}-${h.source}-${h.id}`} className="px-3 py-2">
                    <div className="flex flex-wrap items-center gap-1.5">
                      <SourceChip source={h.source} />
                      <Pill tone={h.datapack === "intel" ? "sky" : "slate"} className="!text-[9px] uppercase">
                        {h.datapack === "intel" ? intelDp?.name || "intel" : sigDp?.name || "signals"}
                      </Pill>
                      {h.agent && <AgentChip agent={h.agent} />}
                      <span className="ml-auto flex items-center gap-1 text-[10px] text-[#857b6c]">
                        <span className="h-1 w-12 overflow-hidden rounded-full bg-[#e9e2d5]">
                          <span className="block h-full rounded-full bg-[#2b6b5b]/80" style={{ width: `${Math.max(4, Math.min(100, h.score * 100))}%` }} />
                        </span>
                        <span className="mono text-[#3f3930]">{h.score.toFixed(2)}</span>
                      </span>
                    </div>
                    <div className="mt-1 whitespace-pre-wrap break-words text-[11.5px] leading-relaxed text-[#3f3930]">
                      {h.text.slice(0, 420)}
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>

        {error && <div className="mt-3 rounded-lg border border-[#a63a2c]/30 bg-[#a63a2c]/10 px-3 py-2 text-[12px] text-[#8f2a20]">{error}</div>}

        {/* datapack stats */}
        <div className="mt-4 grid gap-3 md:grid-cols-2">
          {[
            {
              tag: sigDp?.name || "raven-signals",
              desc: "Operational · raw signals, decision records, traces per shift",
              cells: dpCells(sigDp, "memories", fmtNum(sigDp?.memories?.length)),
              tone: "teal" as const,
            },
            {
              tag: intelDp?.name || "raven-intel",
              desc: "Curated · playbooks + confirmed patterns promoted to collective knowledge",
              cells: dpCells(intelDp, "promoted patterns", fmtNum(intelDp?.promoted?.length)),
              tone: "sky" as const,
            },
          ].map((d) => (
            <div key={d.tag} className="panel-tight px-4 py-3">
              <div className="flex items-center gap-2">
                <Database size={13} className={d.tone === "teal" ? "text-[#1f5347]" : "text-[#235a7a]"} />
                <span className="mono text-[12px] font-semibold text-[#2e2920]">{d.tag}</span>
                <Pill tone={d.tone}>{d.tone === "teal" ? "shared memory" : "shared knowledge"}</Pill>
              </div>
              <div className="mt-1 text-[11px] text-[#857b6c]">{d.desc}</div>
              <div className="mt-2.5 grid grid-cols-3 gap-2 text-[11px]">
                {d.cells.map(([k, v]) => (
                  <div key={k} className="rounded-lg border border-[#e2dacd] bg-[#faf6ef] px-2 py-1.5">
                    <div className="text-[9px] uppercase tracking-wider text-[#857b6c]">{k}</div>
                    <div className="mt-0.5 text-[13px] font-semibold tabular text-[#2e2920]">{v}</div>
                  </div>
                ))}
              </div>
            </div>
          ))}
        </div>

        {/* tabs */}
        <div className="mt-5 flex items-center gap-1.5 border-b border-[#e2dacd] pb-2">
          {(
            [
              ["signals", `Signals & decisions (${sigDp?.memories?.length ?? 0})`, Flag],
              ["intel", `Confirmed intel (${intelPromoted.length})`, BrainCircuit],
              ["artifacts", `Evidence artifacts (${artifacts.length})`, FileJson],
            ] as [Tab, string, typeof Flag][]
          ).map(([id, label, Icon]) => (
            <button
              key={id}
              onClick={() => setTab(id)}
              className={cx(
                "inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-[12px] transition-colors",
                tab === id ? "bg-[#2b6b5b]/10 text-[#1f5347] border border-[#2b6b5b]/25" : "text-[#655c4f] border border-transparent hover:text-[#2e2920]",
              )}
            >
              <Icon size={13} /> {label}
            </button>
          ))}
          {loading && (
            <span className="ml-2">
              <Spinner label="reading Meko…" />
            </span>
          )}
        </div>

        {tab === "signals" && (
          <div className="mt-3">
            <div className="mb-2 flex flex-wrap items-center gap-1.5">
              {(
                [
                  ["all", "All memories"],
                  ["risk_signal", "Risk signals"],
                  ["decision_record", "Decision records"],
                ] as ["all" | "risk_signal" | "decision_record", string][]
              ).map(([id, label]) => (
                <button
                  key={id}
                  onClick={() => setMemFilter(id)}
                  className={cx(
                    "rounded-md border px-2 py-1 text-[11px]",
                    memFilter === id ? "border-[#2b6b5b]/30 bg-[#2b6b5b]/10 text-[#1f5347]" : "border-[#d9d0c1] text-[#655c4f] hover:text-[#2e2920]",
                  )}
                >
                  {label}
                </button>
              ))}
              <span className="ml-auto text-[10px] text-[#a2988a]">only risk signals, decisions and confirmed patterns are ever stored — never raw events</span>
            </div>
            {signalMems.length === 0 ? (
              <Empty
                title="No memories in raven-signals yet"
                hint="Run a shift: channel agents write risk signals here, the transaction agent writes its decision records."
                icon={<Flag size={22} />}
              />
            ) : (
              <div className="space-y-1.5">
                {signalMems.slice(0, 160).map((m) => {
                  const parsed = parseMemory(m.text || "");
                  const types = ((m.metadata?.signal_types as string[]) || parsed.types || []).filter(Boolean);
                  const isDecision = parsed.kind === "decision" || (m.metadata?.type as string) === "decision_record";
                  const action = String(m.metadata?.action || parsed.action || "");
                  return (
                    <div key={m.id} className="rounded-lg border border-[#e2dacd] bg-[#faf7f0] px-3 py-2">
                      <div className="flex flex-wrap items-center gap-1.5">
                        {isDecision ? (
                          <Pill tone="slate">
                            <Gavel size={10} /> decision record
                          </Pill>
                        ) : (
                          <Pill tone="teal">
                            <Flag size={10} /> risk signal
                          </Pill>
                        )}
                        <AgentChip agent={m.agent} />
                        {isDecision && action ? (
                          <ActionBadge action={action} size="sm" />
                        ) : (
                          types.map((t) => (
                            <span key={t} className={cx("rounded border px-1.5 py-0.5 text-[10px] font-medium", signalColor(t))}>
                              {signalLabel(t)}
                            </span>
                          ))
                        )}
                        {parsed.account && <span className="mono text-[10px] text-[#857b6c]">{parsed.account}</span>}
                        <span className="ml-auto text-[10px] mono text-[#a2988a]">{fmtDateTime(m.created_at)}</span>
                      </div>
                      <div className="mt-1 text-[11.5px] leading-relaxed text-[#3f3930]">{m.text}</div>
                      <div className="mt-1 text-[10px] mono text-[#a2988a]" title={m.id}>
                        memory {m.id.slice(0, 8)}…
                      </div>
                    </div>
                  );
                })}
              </div>
            )}
          </div>
        )}

        {tab === "intel" && (
          <div className="mt-3 grid gap-4 lg:grid-cols-[minmax(0,1fr)_300px]">
            <div>
              <SectionTitle title="Confirmed patterns & prior incidents" sub="Written only by raven-curator or the archive seed, promoted to collective knowledge in raven-intel." />
              {intelPromoted.length === 0 ? (
                <Empty title="No confirmed patterns yet" hint="Confirmed cases and the two prior incidents appear here." icon={<BrainCircuit size={22} />} />
              ) : (
                <div className="space-y-2">
                  {intelPromoted.map((p) => (
                    <div key={p.id} className="rounded-xl border border-[#8d4c68]/20 bg-[#8d4c68]/[0.04] px-3.5 py-2.5">
                      <div className="flex flex-wrap items-center gap-1.5">
                        <Pill tone="fuchsia">
                          <BrainCircuit size={10} /> collective knowledge
                        </Pill>
                        <AgentChip agent={p.agent} />
                        <span className="ml-auto text-[10px] mono text-[#a2988a]">
                          promoted {fmtDateTime(p.promoted_at || p.created_at)}
                        </span>
                      </div>
                      <div className="mt-1.5 text-[12px] leading-relaxed text-[#3f3930]">{p.text}</div>
                    </div>
                  ))}
                </div>
              )}
            </div>
            <div>
              <SectionTitle title="Learning loop" sub="How context compounds across the flock." />
              <div className="space-y-1.5 text-[11.5px]">
                {[
                  ["1", "Channel agents write risk signals", "login · device · support · transaction"],
                  ["2", "Transaction agent retrieves them", "context_search(signals) + context_search(intel)"],
                  ["3", "Every decision is traced", "conversation turns + evidence bundle artifacts"],
                  ["4", "Curator confirms & promotes", "memory_promote → raven-intel knowledge base"],
                  ["5", "Later shifts reuse the pattern", "known entities and pattern matches raise risk early"],
                ].map(([n, a, b]) => (
                  <div key={n} className="flex items-start gap-2.5 rounded-lg border border-[#e2dacd] bg-[#fbf8f2] px-3 py-2">
                    <span className="mt-0.5 flex h-5 w-5 shrink-0 items-center justify-center rounded-md bg-[#2b6b5b]/10 text-[10px] font-bold text-[#1f5347] mono">
                      {n}
                    </span>
                    <div>
                      <div className="font-medium text-[#2e2920]">{a}</div>
                      <div className="text-[10.5px] text-[#857b6c] mono">{b}</div>
                    </div>
                  </div>
                ))}
              </div>
              <div className="mt-3">
                <SectionTitle title="Playbooks in the knowledge base" />
                <div className="space-y-1.5">
                  {PLAYBOOKS.map(([f, d]) => (
                    <div key={f} className="flex items-start gap-2 rounded-lg border border-[#e2dacd] bg-[#fbf8f2] px-2.5 py-1.5">
                      <BookOpen size={12} className="mt-0.5 shrink-0 text-[#235a7a]" />
                      <div className="min-w-0">
                        <div className="truncate mono text-[10.5px] text-[#3f3930]">{f}</div>
                        <div className="text-[10px] text-[#857b6c]">{d}</div>
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            </div>
          </div>
        )}

        {tab === "artifacts" && (
          <div className="mt-3">
            {artifacts.length === 0 ? (
              <Empty
                title="No evidence artifacts in this run"
                hint="Whenever the transaction agent blocks or steps up, it stores an evidence bundle (JSON) as a Meko artifact."
                icon={<FileJson size={22} />}
              />
            ) : (
              <div className="space-y-1.5">
                {artifacts.map((a) => (
                  <button
                    key={a.content_hash + a.decision_id}
                    onClick={() => onViewArtifact(a.content_hash, a.filename)}
                    className="flex w-full items-center gap-3 rounded-lg border border-[#e2dacd] bg-[#faf7f0] px-3 py-2 text-left hover:border-[#2b6b5b]/30 hover:bg-[#f7f2e9]"
                  >
                    <FileJson size={15} className="shrink-0 text-[#1f5347]" />
                    <div className="min-w-0 flex-1">
                      <div className="truncate mono text-[12px] text-[#2e2920]">{a.filename}</div>
                      <div className="text-[10px] text-[#857b6c]">
                        {a.decision_id} · {a.account} · {a.action.toUpperCase()} · {a.size_bytes} bytes · case {a.case_id}
                      </div>
                    </div>
                    <span className="mono text-[10px] text-[#a2988a]">{a.content_hash.slice(0, 12)}…</span>
                  </button>
                ))}
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
