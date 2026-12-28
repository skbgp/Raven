import { useState } from "react";
import {
  ArrowDownRight,
  ArrowUpRight,
  Bot,
  BrainCircuit,
  ChevronRight,
  Database,
  FileJson,
  Gavel,
  MessageCircleQuestion,
  ShieldCheck,
  Sparkles,
  Target,
} from "lucide-react";
import type { Decision } from "../types";
import { postJSON } from "../api";
import { AGENTS, agentStyle, cx, fmtDateTime, fmtMoney, fmtNum, fmtTokens, sourceStyle } from "../util";
import { ActionBadge, AgentChip, Pill, ScoreBar, SourceChip } from "../ui";

function sourceLabel(f: { source: string }): { text: string; tone: "teal" | "violet" | "sky" | "amber" | "slate" } {
  switch (f.source) {
    case "signal":
      return { text: "shared signal", tone: "teal" };
    case "combo":
      return { text: "pattern combo", tone: "fuchsia" as unknown as "violet" };
    case "intel":
      return { text: "intel", tone: "sky" };
    case "payment":
      return { text: "payment", tone: "slate" };
    case "history":
      return { text: "own history", tone: "amber" };
    default:
      return { text: f.source, tone: "slate" };
  }
}

function outcomeLine(d: Decision): { text: string; tone: string } {
  if (d.is_fraud) {
    if (d.outcome === "blocked") return { text: "Fraud blocked before funds left", tone: "text-[#2e5f3f]" };
    if (d.outcome === "saved_by_step_up") return { text: "Attacker failed the step-up challenge — payment stopped", tone: "text-[#2e5f3f]" };
    if (d.outcome === "completed") return { text: "Fraud allowed — funds lost", tone: "text-[#8f2a20]" };
  } else {
    if (d.outcome === "completed_with_friction") return { text: "Legitimate customer passed the step-up challenge", tone: "text-[#8a5a1f]" };
    if (d.outcome === "blocked") return { text: "Legitimate payment blocked (false positive)", tone: "text-[#8f2a20]" };
    return { text: "Legitimate payment allowed", tone: "text-[#655c4f]" };
  }
  return { text: d.outcome, tone: "text-[#655c4f]" };
}

type LlmReviewResult = {
  provider: string;
  model?: string;
  policy_action: string;
  policy_score?: number;
  llm_action: string | null;
  llm_confidence?: number;
  llm_reasoning?: string;
  cited?: string[];
  final_action?: string;
  guardrail?: string;
  agrees_with_policy?: boolean | null;
  latency_ms?: number;
  input_tokens?: number;
  output_tokens?: number;
  cached?: boolean;
  error?: string | null;
};

function guardrailLabel(r: LlmReviewResult): { text: string; cls: string } {
  if (r.guardrail === "agree") return { text: "agrees with the policy — no override needed", cls: "text-[#2e5f3f]" };
  if (r.guardrail === "policy_escalated")
    return { text: `policy guardrail holds: Claude proposed ${String(r.llm_action).toUpperCase()}, the policy requires ${String(r.final_action).toUpperCase()}`, cls: "text-[#8a5a1f]" };
  if (r.guardrail === "llm_escalated")
    return { text: `Claude escalated beyond the policy: proposed ${String(r.llm_action).toUpperCase()} — final action ${String(r.final_action).toUpperCase()}`, cls: "text-[#7b3b56]" };
  return { text: "review unavailable", cls: "text-[#857b6c]" };
}

function LlmReviewCard({ decision, llmProvider }: { decision: Decision; llmProvider?: string }) {
  const enabled = Boolean(llmProvider && llmProvider !== "template");
  const [loading, setLoading] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [review, setReview] = useState<LlmReviewResult | null>((decision as unknown as { llm_review?: LlmReviewResult }).llm_review || null);

  const run = async (force = false) => {
    setLoading(true);
    setErr(null);
    try {
      const r = await postJSON<LlmReviewResult>(
        `/api/runs/${decision.run_id}/decisions/${decision.decision_id}/llm-review`,
        { force },
      );
      if (r.error && !r.llm_action) {
        setErr(r.error);
      } else {
        setReview(r);
      }
    } catch (e) {
      setErr(String((e as Error).message || e));
    } finally {
      setLoading(false);
    }
  };

  return (
    <section className="rounded-xl border border-[#6e5c9c]/20 bg-[#6e5c9c]/[0.035] px-3.5 py-3">
      <div className="flex flex-wrap items-center gap-2">
        <div className="flex items-center gap-1.5 text-[12px] font-semibold uppercase tracking-wider text-[#3f3930]">
          <Bot size={13} className="text-[#5b4a86]" /> LLM decision brain
        </div>
        <span className="text-[10px] text-[#857b6c]">Claude proposes from the same evidence · the deterministic policy is the guardrail</span>
        <button
          onClick={() => void run(Boolean(review))}
          disabled={!enabled || loading}
          className={cx(
            "ml-auto inline-flex items-center gap-1.5 rounded-md border px-2.5 py-1 text-[11px] font-medium transition-colors",
            !enabled || loading
              ? "cursor-not-allowed border-[#d9d0c1] text-[#a2988a]"
              : "border-[#6e5c9c]/35 bg-[#6e5c9c]/10 text-[#5b4a86] hover:bg-[#6e5c9c]/20",
          )}
        >
          {loading ? (
            <>
              <span className="h-3 w-3 animate-spin rounded-full border-2 border-[#6e5c9c]/30 border-t-[#6e5c9c]" />
              Claude is reading the evidence…
            </>
          ) : review ? (
            "Re-run review"
          ) : (
            `Ask ${llmProvider && llmProvider !== "template" ? llmProvider : "Claude"} to review this decision`
          )}
        </button>
      </div>

      {!enabled && !review && (
        <div className="mt-2 text-[11px] text-[#857b6c]">
          No LLM provider configured. Set <span className="mono">RAVEN_LLM_PROVIDER=claude-cli</span> (or <span className="mono">OPENAI_API_KEY</span>) and restart the console.
        </div>
      )}
      {err && <div className="mt-2 rounded-lg border border-[#a63a2c]/25 bg-[#a63a2c]/10 px-2.5 py-1.5 text-[11px] text-[#8f2a20]">{err}</div>}

      {review && (
        <div className="mt-2.5 space-y-2">
          <div className="flex flex-wrap items-center gap-2">
            <Pill tone="violet" className="!text-[10px]">
              <Bot size={10} /> {review.provider}
              {review.model && review.model !== "claude-code" ? ` · ${review.model}` : ""}
            </Pill>
            {review.llm_action && <ActionBadge action={review.llm_action} />}
            {review.llm_confidence != null && (
              <span className="text-[11px] text-[#655c4f]">confidence {(review.llm_confidence * 100).toFixed(0)}%</span>
            )}
            {review.final_action && review.final_action !== review.llm_action && (
              <span className="text-[11px] text-[#655c4f]">
                → final <ActionBadge action={review.final_action} />
              </span>
            )}
            <span className={cx("text-[11px]", guardrailLabel(review).cls)}>{guardrailLabel(review).text}</span>
          </div>
          {review.llm_reasoning && (
            <div className="rounded-lg border border-[#e2dacd] bg-[#faf6ef] px-3 py-2 text-[12px] leading-relaxed text-[#2e2920]">
              “{review.llm_reasoning}”
            </div>
          )}
          {review.cited && review.cited.length > 0 && (
            <div className="flex flex-wrap items-center gap-1.5 text-[10px] text-[#857b6c]">
              cited evidence:
              {review.cited.map((id) => (
                <span key={id} className="rounded bg-[#efe8db] px-1.5 py-0.5 mono text-[#655c4f]" title={id}>
                  {id.slice(0, 8)}…
                </span>
              ))}
            </div>
          )}
          <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-[10px] text-[#a2988a]">
            {review.policy_action && (
              <span>
                policy action <span className="mono text-[#655c4f]">{String(review.policy_action).toUpperCase()}</span>
              </span>
            )}
            {review.latency_ms != null && <span className="mono">{review.latency_ms} ms</span>}
            {review.input_tokens != null && (
              <span className="mono">
                {fmtNum(review.input_tokens)} in / {fmtNum(review.output_tokens)} out tokens
              </span>
            )}
            {review.cached && <span className="text-[#1f5347]/70">cached</span>}
            <span>· advisory when run from the Case Room; the recorded decision above stands</span>
          </div>
        </div>
      )}
    </section>
  );
}

export default function DecisionDetail({
  decision,
  onAsk,
  onViewArtifact,
  llmProvider,
}: {
  decision: Decision;
  onAsk?: (q: string) => void;
  onViewArtifact?: (hash: string, filename: string) => void;
  llmProvider?: string;
}) {
  const d = decision;
  const outcome = outcomeLine(d);
  const positive = d.factors.filter((f) => f.weight > 0).sort((a, b) => b.weight - a.weight);
  const neutral = d.factors.filter((f) => f.weight <= 0);

  return (
    <div className="space-y-4">
      {/* header */}
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <ActionBadge action={d.action} size="lg" />
            <span className="mono text-xs text-[#655c4f]">{d.decision_id}</span>
            <span className="mono text-xs text-[#857b6c]">· {fmtDateTime(d.ts)}</span>
            {d.is_fraud ? (
              <Pill tone="rose">
                <Target size={10} /> true fraud · {d.campaign_id || "planted"} · {d.stage} {d.step_index}/{d.steps_total}
              </Pill>
            ) : (
              <Pill tone="slate">legitimate payment</Pill>
            )}
          </div>
          <div className="mt-2 flex flex-wrap items-baseline gap-x-2 gap-y-1">
            <span className="text-2xl font-semibold tabular text-[#241f18]">{fmtMoney(d.amount)}</span>
            <span className="text-sm text-[#655c4f]">
              on <span className="mono text-[#2e2920]">{d.account}</span> {d.holder ? `(${d.holder})` : ""} to{" "}
              {d.merchant || "merchant"}
            </span>
          </div>
          <div className={cx("mt-1 text-[12px]", outcome.tone)}>{outcome.text}</div>
        </div>
        <div className="flex flex-col items-end gap-1.5">
          <div className="flex items-baseline gap-2">
            <span className="text-[10px] uppercase tracking-wider text-[#857b6c]">risk score</span>
            <span
              className={cx(
                "text-2xl font-bold tabular",
                d.action === "block" ? "text-[#8f2a20]" : d.action === "step_up" ? "text-[#8a5a1f]" : "text-[#2e5f3f]",
              )}
            >
              {d.score}
            </span>
          </div>
          <div className="w-40">
            <ScoreBar score={d.score} max={14} tone={d.action === "block" ? "rose" : d.action === "step_up" ? "amber" : "teal"} />
            <div className="mt-1 flex justify-between text-[9px] text-[#a2988a]">
              <span>allow</span>
              <span>step-up ≥{d.policy_version ? "4" : ""}</span>
              <span>block ≥8</span>
            </div>
          </div>
        </div>
      </div>

      <div className="rounded-xl border border-[#e0d8ca] bg-[#faf6ef] px-3.5 py-2.5 text-[12px] text-[#3f3930]">
        {d.summary}
      </div>

      {d.curation_comparison && (
        <section className="rounded-lg border border-[#c2d6cf] bg-[#edf4ef] px-3.5 py-2.5 text-[12px] text-[#1f5347]">
          <h3 className="font-semibold">Did learned cases change the policy decision?</h3>
          <p className="mt-1 tabular">
            Without learned cases {d.curation_comparison.without_action.replace("_", " ")} ({d.curation_comparison.without_score})
            {" → "}With learned cases {d.curation_comparison.with_action.replace("_", " ")} ({d.curation_comparison.with_score})
          </p>
          <p className="mt-1 text-[11px]">Same retrieved signals, playbooks and seeded incidents. This comparison precedes any LLM review.</p>
        </section>
      )}

      {/* factors */}
      <section>
        <div className="mb-2 flex items-center gap-2 text-[12px] font-semibold uppercase tracking-wider text-[#655c4f]">
          <Gavel size={13} className="text-[#1f5347]" /> Why this decision · factors
          <span className="ml-auto normal-case tracking-normal text-[11px] font-normal text-[#857b6c]">
            score {d.score} = sum of weights ({d.policy_version})
          </span>
        </div>
        <div className="space-y-1.5">
          {positive.length === 0 && (
            <div className="rounded-lg border border-[#e2dacd] bg-[#faf6ef] px-3 py-2 text-[12px] text-[#857b6c]">
              No risk factors above the allow threshold — payment proceeds.
            </div>
          )}
          {positive.map((f) => {
            const src = sourceLabel(f);
            return (
              <div key={f.name} className="rounded-lg border border-[#ded6c7] bg-[#faf6ef] px-3 py-2">
                <div className="flex items-start gap-2.5">
                  <span className="mt-[1px] w-8 shrink-0 rounded-md bg-[#2b6b5b]/10 px-1 py-0.5 text-center text-[11px] font-bold mono text-[#1f5347]">
                    +{f.weight}
                  </span>
                  <div className="min-w-0 flex-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="text-[12px] font-medium text-[#2e2920]">{f.label}</span>
                      <Pill tone={src.tone} className="!text-[9px] uppercase tracking-wide">
                        {src.text}
                      </Pill>
                      <span className="mono text-[10px] text-[#a2988a]">{f.name}</span>
                    </div>
                    <div className="mt-0.5 text-[11px] leading-relaxed text-[#655c4f]">{f.detail}</div>
                    {(f.evidence_ids.length > 0 || f.evidence_agents.length > 0) && (
                      <div className="mt-1 flex flex-wrap items-center gap-1.5 text-[10px] text-[#857b6c]">
                        {f.evidence_agents.filter(Boolean).map((a, i) => (
                          <AgentChip key={`${a}-${i}`} agent={a} />
                        ))}
                        {f.evidence_scores.map((s, i) => (
                          <span key={i} className="rounded bg-[#efe8db] px-1.5 py-0.5 mono">
                            score {s.toFixed(2)}
                          </span>
                        ))}
                        {f.evidence_ids.slice(0, 3).map((id) => (
                          <span key={id} className="rounded bg-[#f3eee3] px-1.5 py-0.5 mono text-[#a2988a]" title={id}>
                            {id.slice(0, 8)}…
                          </span>
                        ))}
                      </div>
                    )}
                  </div>
                </div>
              </div>
            );
          })}
          {neutral.map((f) => (
            <div key={f.name} className="rounded-lg border border-[#e7e0d3] bg-[#fcfaf5] px-3 py-1.5 text-[11px] text-[#857b6c]">
              <span className="mono">{f.name}</span> · {f.detail}
            </div>
          ))}
        </div>
      </section>

      {/* evidence */}
      <section>
        <div className="mb-2 flex items-center gap-2 text-[12px] font-semibold uppercase tracking-wider text-[#655c4f]">
          <Database size={13} className="text-[#235a7a]" /> Shared context retrieved from Meko
          <span className="ml-auto text-[11px] font-normal normal-case tracking-normal text-[#857b6c]">
            {d.evidence.length} evidence item(s) in the briefing · {fmtTokens(d.tokens_context)} ctx tokens
          </span>
        </div>
        {d.evidence.length === 0 ? (
          <div className="rounded-lg border border-dashed border-[#b07a24]/25 bg-[#b07a24]/[0.04] px-3 py-2.5 text-[12px] text-[#8a5a1f]/85">
            {d.conversation_id
              ? "No Meko evidence returned for this decision."
              : "Baseline arm — no shared memory. This decision was made from the stuffed playbook + the transaction agent's own history only."}
          </div>
        ) : (
          <div className="space-y-1.5">
            {d.evidence.map((e) => (
              <div key={`${e.source}-${e.id}`} className="rounded-lg border border-[#ded6c7] bg-[#faf6ef] px-3 py-2">
                <div className="flex flex-wrap items-center gap-1.5">
                  <SourceChip source={e.source} />
                  <Pill tone={e.datapack === "intel" ? "sky" : "slate"} className="!text-[9px] uppercase">
                    {e.datapack}
                  </Pill>
                  {e.agent ? <AgentChip agent={e.agent} /> : <Pill tone="sky">intel</Pill>}
                  <span className="ml-auto flex items-center gap-1.5 text-[10px] text-[#857b6c]">
                    <span className="h-1 w-14 overflow-hidden rounded-full bg-[#e9e2d5]">
                      <span
                        className="block h-full rounded-full bg-[#2b6b5b]/80"
                        style={{ width: `${Math.max(4, Math.min(100, e.score * 100))}%` }}
                      />
                    </span>
                    <span className="mono text-[#655c4f]">{e.score.toFixed(2)}</span>
                  </span>
                </div>
                <div className="mt-1.5 whitespace-pre-wrap break-words text-[11.5px] leading-relaxed text-[#3f3930]">
                  {e.text}
                </div>
              </div>
            ))}
          </div>
        )}
      </section>

      {/* meko calls */}
      {d.meko_calls.length > 0 && (
        <section>
          <div className="mb-2 flex items-center gap-2 text-[12px] font-semibold uppercase tracking-wider text-[#655c4f]">
            <Sparkles size={13} className="text-[#7b3b56]" /> Meko tool calls behind this decision
          </div>
          <div className="overflow-hidden rounded-lg border border-[#ded6c7]">
            <table className="w-full text-left text-[11px]">
              <thead className="bg-[#f7f2e9] text-[10px] uppercase tracking-wider text-[#857b6c]">
                <tr>
                  <th className="px-2.5 py-1.5">tool</th>
                  <th className="px-2.5 py-1.5">datapack</th>
                  <th className="px-2.5 py-1.5">query</th>
                  <th className="px-2.5 py-1.5 text-right">hits</th>
                  <th className="px-2.5 py-1.5 text-right">top</th>
                  <th className="px-2.5 py-1.5 text-right">saved</th>
                  <th className="px-2.5 py-1.5 text-right">ms</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#e9e2d6]">
                {d.meko_calls.map((c, i) => (
                  <tr key={i} className="bg-[#fcfaf5]">
                    <td className="px-2.5 py-1.5 mono text-[#655c4f]">{c.tool}</td>
                    <td className="px-2.5 py-1.5">
                      <Pill tone={c.datapack === "intel" ? "sky" : "teal"}>{c.datapack}</Pill>
                      {c.filtered && <span className="ml-1 text-[9px] text-[#a2988a]">filtered</span>}
                    </td>
                    <td className="max-w-[260px] truncate px-2.5 py-1.5 mono text-[#857b6c]" title={c.query}>
                      {c.query}
                    </td>
                    <td className="px-2.5 py-1.5 text-right tabular text-[#3f3930]">{c.hits}</td>
                    <td className="px-2.5 py-1.5 text-right tabular text-[#3f3930]">{c.top_score.toFixed(2)}</td>
                    <td className="px-2.5 py-1.5 text-right tabular text-[#1f5347]">{c.tokens_saved ? fmtNum(c.tokens_saved) : "—"}</td>
                    <td className="px-2.5 py-1.5 text-right tabular text-[#857b6c]">{c.ms}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {d.meko_token_savings && (
            <div className="mt-1.5 text-[11px] text-[#857b6c]">
              Meko token-savings estimate for this decision: sent{" "}
              <span className="text-[#3f3930]">{fmtNum(d.meko_token_savings.sent)}</span> vs{" "}
              <span className="text-[#3f3930]">{fmtNum(d.meko_token_savings.baseline)}</span> if the whole datapack were stuffed
              (saved <span className="text-[#1f5347]">{fmtNum(d.meko_token_savings.saved)}</span>).
            </div>
          )}
        </section>
      )}

      {/* trace */}
      <section className="grid gap-2 sm:grid-cols-2">
        <div className="rounded-lg border border-[#ded6c7] bg-[#fbf8f2] px-3 py-2">
          <div className="flex items-center gap-1.5 text-[10px] uppercase tracking-wider text-[#857b6c]">
            <BrainCircuit size={11} /> Decision trace
          </div>
          <div className="mt-1 space-y-0.5 text-[11px] text-[#655c4f]">
            <div>
              policy <span className="mono text-[#3f3930]">{d.policy_version}</span>
            </div>
            <div>
              conversation{" "}
              <span className="mono text-[#3f3930]">{d.conversation_id ? `${d.conversation_id.slice(0, 16)}…` : "— (baseline arm)"}</span>
            </div>
            <div>
              event <span className="mono text-[#3f3930]">{d.event_id}</span> · device{" "}
              <span className="mono text-[#3f3930]">{d.device_id || "—"}</span>
            </div>
            {d.beneficiary_id && (
              <div>
                beneficiary <span className="mono text-[#3f3930]">{d.beneficiary_id}</span>
              </div>
            )}
          </div>
        </div>
        <div className="rounded-lg border border-[#ded6c7] bg-[#fbf8f2] px-3 py-2">
          <div className="flex items-center gap-1.5 text-[10px] uppercase tracking-wider text-[#857b6c]">
            <ShieldCheck size={11} /> Evidence bundle
          </div>
          {d.artifact ? (
            <div className="mt-1">
              <button
                onClick={() => onViewArtifact?.(d.artifact!.content_hash, d.artifact!.filename)}
                className="flex items-center gap-1.5 text-[11.5px] font-medium text-[#1f5347] hover:text-[#1f5347]"
              >
                <FileJson size={13} /> {d.artifact.filename}
                <ChevronRight size={12} />
              </button>
              <div className="mt-0.5 text-[10px] text-[#857b6c]">
                stored as a Meko artifact · {d.artifact.size_bytes} bytes ·{" "}
                <span className="mono">{d.artifact.content_hash.slice(0, 14)}…</span>
              </div>
              <div className="mt-0.5 text-[10px] text-[#a2988a]">case {d.artifact.case_id}</div>
            </div>
          ) : (
            <div className="mt-1 text-[11px] text-[#857b6c]">
              {d.action === "allow" ? "No bundle — payment allowed." : "No artifact stored (baseline arm emits none)."}
            </div>
          )}
        </div>
      </section>

      <details className="rounded-lg border border-[#ded6c7] bg-[#fbf8f2] px-3 py-2">
        <summary className="cursor-pointer text-[11px] font-medium text-[#655c4f]">Full reasoning recorded in the decision trace</summary>
        <pre className="mt-2 whitespace-pre-wrap text-[11px] leading-relaxed text-[#655c4f]">{d.reasoning}</pre>
      </details>

      <LlmReviewCard decision={d} llmProvider={llmProvider} />

      {onAsk && (
        <div className="flex flex-wrap gap-2">
          <button
            onClick={() => onAsk(`Explain ${d.decision_id}: why was the ${fmtMoney(d.amount)} payment on ${d.account} ${d.action === "allow" ? "allowed" : d.action === "block" ? "blocked" : "stepped up"}?`)}
            className="inline-flex items-center gap-1.5 rounded-lg border border-[#2b6b5b]/30 bg-[#2b6b5b]/10 px-3 py-1.5 text-[12px] font-medium text-[#1f5347] hover:bg-[#2b6b5b]/20"
          >
            <MessageCircleQuestion size={13} /> Ask the copilot to explain this decision
          </button>
        </div>
      )}
    </div>
  );
}
