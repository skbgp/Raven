import { useEffect, useMemo, useRef, useState } from "react";
import { MessageCircleQuestion, Send, Sparkles } from "lucide-react";
import type { AskResp, StateResp } from "../types";
import { postJSON } from "../api";
import { cx, fmtNum } from "../util";
import { SourceChip } from "../ui";

type Msg =
  | { role: "user"; text: string }
  | { role: "assistant"; resp: AskResp }
  | { role: "error"; text: string };

const SUGGESTIONS = [
  "Why was A-1025's transfer blocked?",
  "What do we know about device dev-ab3250?",
  "Which cases matched CONFIRMED PATTERN ATO-SIMSWAP?",
  "What patterns did the curator learn from past attacks?",
  "Which accounts share the same beneficiary?",
];

export default function AskRaven({
  state,
  prefill,
  onPrefillConsumed,
}: {
  state: StateResp | null;
  prefill: string | null;
  onPrefillConsumed: () => void;
}) {
  const [messages, setMessages] = useState<Msg[]>([]);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const [useLlm, setUseLlm] = useState(false);
  const scrollRef = useRef<HTMLDivElement | null>(null);
  const provider = state?.meko?.llm?.provider || "template";
  const llmAvailable = provider !== "template";

  const send = async (question?: string) => {
    const q = (question ?? input).trim();
    if (!q || busy) return;
    setInput("");
    setMessages((m) => [...m, { role: "user", text: q }]);
    setBusy(true);
    try {
      const resp = await postJSON<AskResp>("/api/ask", { question: q, use_llm: useLlm && llmAvailable });
      setMessages((m) => [...m, { role: "assistant", resp }]);
    } catch (e) {
      setMessages((m) => [...m, { role: "error", text: String((e as Error).message || e) }]);
    } finally {
      setBusy(false);
      setTimeout(() => scrollRef.current?.scrollTo({ top: scrollRef.current.scrollHeight, behavior: "smooth" }), 50);
    }
  };

  useEffect(() => {
    if (prefill) {
      void send(prefill);
      onPrefillConsumed();
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [prefill]);

  const empty = messages.length === 0;
  const mekoOk = state?.meko?.connected;

  return (
    <div className="flex h-full min-h-0 flex-col">
      <header className="border-b border-[#e2dacd] px-6 py-4">
        <div className="flex items-center gap-2">
          <h1 className="text-lg font-semibold tracking-tight text-[#241f18]">Ask Raven</h1>
          <span className="rounded-md border border-[#d7cebe] bg-[#f5f0e5] px-2 py-0.5 text-[10px] text-[#655c4f]">
            analyst copilot · grounded in Meko
          </span>
        </div>
        <p className="mt-1 text-[12px] text-[#857b6c]">
          Ask why a payment was blocked, what an agent learned, or which accounts share infrastructure. Every answer
          comes from a live <span className="mono">context_search</span> across <span className="mono">raven-signals</span> and{" "}
          <span className="mono">raven-intel</span>, with citations you can open.
        </p>
      </header>

      <div ref={scrollRef} className="min-h-0 flex-1 overflow-y-auto px-6 py-4">
        {empty && (
          <div className="mx-auto max-w-2xl">
            <div className="panel p-5">
              <div className="flex items-center gap-2 text-[11px] font-semibold uppercase tracking-[0.18em] text-[#1f5347]">
                <Sparkles size={13} /> Explain any decision in under two minutes
              </div>
              <div className="mt-3 grid gap-1.5">
                {SUGGESTIONS.map((s) => (
                  <button
                    key={s}
                    onClick={() => void send(s)}
                    className="flex items-center justify-between rounded-lg border border-[#e2dacd] bg-[#faf6ef] px-3 py-2 text-left text-[12px] text-[#3f3930] hover:border-[#2b6b5b]/30 hover:text-[#f7f3ea]"
                  >
                    {s}
                    <MessageCircleQuestion size={13} className="text-[#a2988a]" />
                  </button>
                ))}
              </div>
              <div className="mt-3 text-[11px] text-[#857b6c]">
                Tip: run a shift first so the datapacks hold live signals, decisions and learned patterns. Answers cite the exact
                memory ids and scores.
              </div>
            </div>
          </div>
        )}

        <div className="mx-auto max-w-3xl space-y-3">
          {messages.map((m, i) => {
            if (m.role === "user") {
              return (
                <div key={i} className="flex justify-end rise-in">
                  <div className="max-w-[85%] rounded-2xl rounded-br-md border border-[#2b6b5b]/25 bg-[#2b6b5b]/10 px-4 py-2 text-[13px] text-teal-50">
                    {m.text}
                  </div>
                </div>
              );
            }
            if (m.role === "error") {
              return (
                <div key={i} className="rounded-xl border border-[#a63a2c]/30 bg-[#a63a2c]/10 px-3.5 py-2 text-[12px] text-[#8f2a20]">
                  {m.text}
                </div>
              );
            }
            const r = m.resp;
            return (
              <div key={i} className="rise-in rounded-2xl rounded-tl-md border border-[#ddd4c6] bg-[#f8f4eb] px-4 py-3">
                <div className="flex items-center gap-2 text-[10px] uppercase tracking-wider text-[#857b6c]">
                  <Sparkles size={11} className="text-[#1f5347]" /> Raven copilot
                  {r.provider && r.provider !== "template" && <span className="text-[#1f5347]/80">· {r.provider}</span>}
                </div>
                <div className="mt-1.5 whitespace-pre-wrap text-[13px] leading-relaxed text-[#2e2920]">{r.answer}</div>
                {r.citations?.length > 0 && (
                  <div className="mt-3 space-y-1.5">
                    <div className="text-[10px] font-semibold uppercase tracking-wider text-[#857b6c]">
                      Citations · {r.citations.length} from Meko
                    </div>
                    {r.citations.map((c) => (
                      <details key={c.n} className="group rounded-lg border border-[#e2dacd] bg-[#faf6ef] px-3 py-2">
                        <summary className="flex cursor-pointer flex-wrap items-center gap-1.5 text-[11px] text-[#3f3930]">
                          <span className="rounded bg-[#e9e2d5] px-1.5 py-0.5 mono text-[10px] text-[#1f5347]">[{c.n}]</span>
                          <SourceChip source={c.source} />
                          <span className="mono text-[10px] text-[#857b6c]">{c.datapack}</span>
                          {c.agent && <span className="text-[10px] text-[#857b6c]">· {c.agent.replace("raven-", "")}</span>}
                          <span className="ml-auto mono text-[10px] text-[#857b6c]">score {c.score.toFixed(2)}</span>
                        </summary>
                        <div className="mt-1.5 whitespace-pre-wrap break-words text-[11.5px] leading-relaxed text-[#655c4f]">{c.text}</div>
                      </details>
                    ))}
                  </div>
                )}
                <div className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1 text-[10px] text-[#a2988a]">
                  {r.calls?.map((c, j) => (
                    <span key={j} className="mono">
                      {c.tool}({c.datapack}) · {c.hits} hits · {c.ms}ms
                    </span>
                  ))}
                  {r.tokens_saved != null && <span className="text-[#1f5347]/70">Meko saved ~{fmtNum(r.tokens_saved)} tokens</span>}
                  {r.llm_error && <span className="text-[#8a5a1f]/80">LLM fallback: {r.llm_error}</span>}
                </div>
              </div>
            );
          })}
          {busy && (
            <div className="rounded-2xl border border-[#ddd4c6] bg-[#f8f4eb] px-4 py-3 text-[12px] text-[#655c4f]">
              <span className="pulse-dot">Searching Meko datapacks and composing an answer…</span>
            </div>
          )}
        </div>
      </div>

      <div className="border-t border-[#e2dacd] px-6 py-3">
        <div className="mx-auto max-w-3xl">
          <div className="flex items-end gap-2">
            <textarea
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter" && !e.shiftKey) {
                  e.preventDefault();
                  void send();
                }
              }}
              rows={2}
              disabled={!mekoOk || busy}
              placeholder={mekoOk ? "Ask about an account, device, decision id or pattern…" : "Meko is offline — start it first"}
              className="min-h-[44px] flex-1 resize-none rounded-xl border border-[#d7cebe] bg-[#f7f2e9] px-3.5 py-2.5 text-[13px] text-[#2e2920] outline-none placeholder:text-[#a2988a] focus:border-[#2b6b5b]/40 disabled:opacity-50"
            />
            <button
              onClick={() => void send()}
              disabled={!mekoOk || busy || !input.trim()}
              className={cx(
                "inline-flex h-[44px] items-center gap-1.5 rounded-xl border px-4 text-[12px] font-semibold transition-colors",
                !mekoOk || busy || !input.trim()
                  ? "cursor-not-allowed border-[#d9d0c1] bg-[#f5f0e5] text-[#857b6c]"
                  : "border-[#241f18] bg-[#241f18] text-[#f7f3ea] hover:bg-[#3a342b]",
              )}
            >
              <Send size={13} /> Ask
            </button>
          </div>
          <div className="mt-1.5 flex items-center justify-between text-[10px] text-[#a2988a]">
            <span>Enter to ask · Shift+Enter for a new line</span>
            <label className="flex cursor-pointer items-center gap-1.5">
              <input
                type="checkbox"
                checked={useLlm && llmAvailable}
                disabled={!llmAvailable}
                onChange={(e) => setUseLlm(e.target.checked)}
                className="accent-[#1f4b3f]"
              />
              Use {provider === "template" ? "an LLM" : provider} for the answer
              {!llmAvailable && " (set RAVEN_LLM_PROVIDER)"}
            </label>
          </div>
        </div>
      </div>
    </div>
  );
}
