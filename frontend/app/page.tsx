"use client";

import { FormEvent, useState } from "react";

type ChatMessage = {
  role: "user" | "assistant";
  content: string;
};

const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export default function Home() {
  const [elderName, setElderName] = useState<"Mummy" | "Dadi">("Mummy");
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [lastMeta, setLastMeta] = useState<string | null>(null);

  async function sendToSaathi(nextMessages: ChatMessage[]) {
    setLoading(true);
    setError(null);
    try {
      const response = await fetch(`${API_URL}/chat`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          elder_name: elderName,
          family_contact_name: "Swarit",
          messages: nextMessages,
        }),
      });

      const data = await response.json();
      if (!response.ok) {
        throw new Error(data.detail || `Request failed (${response.status})`);
      }

      setMessages([
        ...nextMessages,
        { role: "assistant", content: data.reply },
      ]);
      setLastMeta(`${data.model} • ${data.latency_ms} ms`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to reach backend");
    } finally {
      setLoading(false);
    }
  }

  function handleStartCall() {
    setMessages([]);
    setLastMeta(null);
    void sendToSaathi([]);
  }

  function handleSubmit(e: FormEvent) {
    e.preventDefault();
    const trimmed = input.trim();
    if (!trimmed || loading) return;

    const updated: ChatMessage[] = [
      ...messages,
      { role: "user", content: trimmed },
    ];
    setMessages(updated);
    setInput("");
    void sendToSaathi(updated);
  }

  return (
    <div className="min-h-screen bg-amber-50/50 text-stone-900">
      <main className="mx-auto flex min-h-screen max-w-2xl flex-col px-4 py-8">
        <header className="mb-6 flex flex-wrap items-center justify-between gap-4 border-b border-amber-200 pb-4">
          <div>
            <h1 className="text-2xl font-semibold tracking-tight text-stone-900">
              Saathi Check-in
            </h1>
            <p className="text-sm text-stone-600">
              Week 1 Text Prototype • Hindi, Hinglish &amp; English
            </p>
          </div>

          <div className="flex items-center gap-2">
            <select
              aria-label="Elder profile"
              value={elderName}
              onChange={(e) => setElderName(e.target.value as "Mummy" | "Dadi")}
              className="rounded-lg border border-stone-300 bg-white px-3 py-2 text-sm"
              disabled={loading}
            >
              <option value="Mummy">Mummy</option>
              <option value="Dadi">Dadi</option>
            </select>
            <button
              type="button"
              onClick={handleStartCall}
              disabled={loading}
              className="rounded-lg bg-amber-600 px-4 py-2 text-sm font-medium text-white transition hover:bg-amber-700 disabled:opacity-50"
            >
              {messages.length === 0 ? "Start Check-in" : "Restart Call"}
            </button>
          </div>
        </header>

        {error && (
          <div className="mb-4 rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800">
            {error}
          </div>
        )}

        <section className="flex-1 space-y-3 overflow-y-auto rounded-2xl border border-amber-200/80 bg-white p-4 shadow-sm">
          {messages.length === 0 ? (
            <p className="py-12 text-center text-sm text-stone-500">
              Click <strong>Start Check-in</strong> so Saathi begins with its AI
              greeting.
            </p>
          ) : (
            messages.map((msg, idx) => (
              <div
                key={idx}
                className={`flex ${
                  msg.role === "user" ? "justify-end" : "justify-start"
                }`}
              >
                <div
                  className={`max-w-[80%] rounded-2xl px-4 py-2.5 text-base leading-relaxed ${
                    msg.role === "user"
                      ? "bg-amber-600 text-white"
                      : "bg-stone-100 text-stone-900"
                  }`}
                >
                  <div className="mb-0.5 text-xs font-medium opacity-70">
                    {msg.role === "user" ? elderName : "Saathi (AI)"}
                  </div>
                  {msg.content}
                </div>
              </div>
            ))
          )}
          {loading && (
            <div className="text-sm text-stone-500">Saathi is thinking...</div>
          )}
        </section>

        <form onSubmit={handleSubmit} className="mt-4 flex gap-2">
          <input
            type="text"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            placeholder={`Reply as ${elderName} (e.g., "Haan beta, chai pi li")`}
            className="flex-1 rounded-xl border border-stone-300 bg-white px-4 py-3 text-base focus:border-amber-500 focus:outline-none"
            disabled={loading}
          />
          <button
            type="submit"
            disabled={loading || !input.trim()}
            className="rounded-xl bg-stone-900 px-5 py-3 text-sm font-medium text-white transition hover:bg-stone-800 disabled:opacity-50"
          >
            Send
          </button>
        </form>

        {lastMeta && (
          <p className="mt-2 text-right text-xs text-stone-500">{lastMeta}</p>
        )}
      </main>
    </div>
  );
}
