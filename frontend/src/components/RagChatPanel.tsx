"use client";

import { useState } from "react";
import { MessageSquare, Send } from "lucide-react";
import { api, ChatCitation } from "@/lib/api";

interface ChatTurn {
  question: string;
  answer: string;
  citations: ChatCitation[];
}

export function RagChatPanel({ token, caseId }: { token: string; caseId: number }) {
  const [question, setQuestion] = useState("");
  const [turns, setTurns] = useState<ChatTurn[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function handleAsk(e: React.FormEvent) {
    e.preventDefault();
    const q = question.trim();
    if (!q) return;
    setLoading(true);
    setError(null);
    try {
      const res = await api.chat(token, caseId, q);
      setTurns((prev) => [...prev, { question: q, answer: res.answer, citations: res.citations }]);
      setQuestion("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Query failed.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="flex flex-col rounded-xl border border-slate-800 bg-slate-900/70 p-4">
      <div className="mb-3 flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-sky-300">
        <MessageSquare className="h-4 w-4" />
        Grounded Investigator RAG Chat (100% Local)
      </div>

      <div className="mb-4 max-h-[420px] space-y-4 overflow-y-auto pr-1">
        {turns.length === 0 && (
          <p className="rounded-lg border border-dashed border-slate-800 p-4 text-xs text-slate-400">
            Ask grounded questions across all statements in this case, e.g.{" "}
            <span className="text-slate-200">&ldquo;What did each document say about the delivery time and pallet count?&rdquo;</span>
          </p>
        )}
        {turns.map((turn, i) => (
          <div key={i} className="space-y-2 rounded-lg border border-slate-800 bg-slate-950/70 p-3">
            <p className="text-xs font-semibold text-sky-300">Q: {turn.question}</p>
            <p className="whitespace-pre-wrap text-sm text-slate-200">{turn.answer}</p>
            {turn.citations.length > 0 && (
              <div className="space-y-1.5 border-t border-slate-800 pt-2">
                <p className="text-[11px] font-semibold uppercase text-slate-400">Source Citations</p>
                {turn.citations.map((c, j) => (
                  <div key={j} className="rounded bg-slate-900 px-2.5 py-1.5 text-xs text-slate-300">
                    <span className="font-mono font-semibold text-amber-300">
                      [{c.statement_key}: {c.statement_title} · chars {c.char_start}–{c.char_end}]
                    </span>{" "}
                    <span>&ldquo;{c.excerpt}&rdquo;</span>
                  </div>
                ))}
              </div>
            )}
          </div>
        ))}
      </div>

      {error && (
        <div className="mb-3 rounded border border-rose-500/40 bg-rose-950/40 px-3 py-2 text-xs text-rose-200">
          {error}
        </div>
      )}

      <form onSubmit={handleAsk} className="flex gap-2">
        <input
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          placeholder="Ask a factual question grounded in case documents..."
          className="flex-1 rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100 outline-none focus:border-sky-500"
        />
        <button
          type="submit"
          disabled={loading}
          className="flex items-center gap-1.5 rounded-lg bg-sky-600 px-4 py-2 text-xs font-semibold text-white hover:bg-sky-500 disabled:opacity-50"
        >
          <Send className="h-3.5 w-3.5" />
          {loading ? "Searching..." : "Ask"}
        </button>
      </form>
    </div>
  );
}
