"use client";

import Link from "next/link";
import { FormEvent, useEffect, useRef, useState } from "react";

type ChatMessage = {
  role: "user" | "assistant";
  content: string;
};

type CallExtraction = {
  summary: string;
  mood: number | null;
  sleep: string;
  meals: string;
  meds_taken: "yes" | "no" | "unknown";
  pain_sites: string[];
  confusion_markers: string[];
  red_flags: string[];
  evidence_quotes: Record<string, string | null>;
  confidence: number;
  new_memories: { fact: string; type: string }[];
  closed_followups: string[];
};

type CompleteCallResult = {
  call_id: string | null;
  saved_to_db: boolean;
  extraction: CallExtraction;
};

const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

function pickRecorderMimeType(): string | undefined {
  if (typeof MediaRecorder === "undefined") return undefined;
  const candidates = ["audio/webm;codecs=opus", "audio/webm", "audio/mp4"];
  return candidates.find((type) => MediaRecorder.isTypeSupported(type));
}

export default function Home() {
  const [elderName, setElderName] = useState<"Mummy" | "Dadi">("Mummy");
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const [recording, setRecording] = useState(false);
  const [transcribing, setTranscribing] = useState(false);
  const [voiceEnabled, setVoiceEnabled] = useState(true);
  const [speaking, setSpeaking] = useState(false);
  const [completing, setCompleting] = useState(false);
  const [callResult, setCallResult] = useState<CompleteCallResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [lastMeta, setLastMeta] = useState<string | null>(null);

  const recorderRef = useRef<MediaRecorder | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const chunksRef = useRef<Blob[]>([]);
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const audioUrlRef = useRef<string | null>(null);

  function stopAudio() {
    if (audioRef.current) {
      audioRef.current.pause();
      audioRef.current = null;
    }
    if (audioUrlRef.current) {
      URL.revokeObjectURL(audioUrlRef.current);
      audioUrlRef.current = null;
    }
    if (typeof window !== "undefined" && "speechSynthesis" in window) {
      window.speechSynthesis.cancel();
    }
    setSpeaking(false);
  }

  useEffect(() => {
    const audioEl = audioRef.current;
    const audioUrl = audioUrlRef.current;
    return () => {
      streamRef.current?.getTracks().forEach((t) => t.stop());
      if (audioEl) {
        audioEl.pause();
      }
      if (audioUrl) {
        URL.revokeObjectURL(audioUrl);
      }
      if (typeof window !== "undefined" && "speechSynthesis" in window) {
        window.speechSynthesis.cancel();
      }
    };
  }, []);

  function fallbackBrowserSpeak(text: string) {
    if (typeof window === "undefined" || !("speechSynthesis" in window)) return;
    window.speechSynthesis.cancel();
    const utterance = new SpeechSynthesisUtterance(text);
    utterance.lang = "hi-IN";
    utterance.rate = 0.95;
    window.speechSynthesis.speak(utterance);
  }

  async function speakReply(text: string, baseMeta: string) {
    if (!voiceEnabled) return;
    stopAudio();
    setSpeaking(true);
    try {
      const response = await fetch(`${API_URL}/tts`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ text, language_code: "hi-IN" }),
      });
      if (!response.ok) {
        throw new Error(`TTS failed (${response.status})`);
      }

      const ttsModel = response.headers.get("X-TTS-Model");
      const ttsLatency = response.headers.get("X-TTS-Latency-Ms");
      if (ttsModel && ttsLatency) {
        setLastMeta(`${baseMeta} • TTS: ${ttsModel} (${ttsLatency} ms)`);
      }

      const audioBlob = await response.blob();
      const url = URL.createObjectURL(audioBlob);
      audioUrlRef.current = url;
      const audio = new Audio(url);
      audioRef.current = audio;
      audio.onended = () => stopAudio();
      audio.onerror = () => stopAudio();
      await audio.play();
    } catch (err) {
      setSpeaking(false);
      setError(
        err instanceof Error
          ? `Voice playback fallback (${err.message})`
          : "Voice playback fallback"
      );
      fallbackBrowserSpeak(text);
    }
  }

  async function sendToSaathi(
    nextMessages: ChatMessage[],
    sttMeta?: string
  ) {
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
      const memNote = data.memory_loaded
        ? `Memory: ${data.followups_count} follow-up(s)`
        : "Memory: stateless";
      const chatMeta = `${memNote} • LLM: ${data.model} (${data.latency_ms} ms)`;
      const combinedMeta = sttMeta ? `${sttMeta} • ${chatMeta}` : chatMeta;
      setLastMeta(combinedMeta);
      setLoading(false);
      await speakReply(data.reply, combinedMeta);
      return;
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to reach backend");
    } finally {
      setLoading(false);
    }
  }

  async function transcribeAndSend(audioBlob: Blob, mimeType: string) {
    setTranscribing(true);
    setError(null);
    try {
      const ext = mimeType.includes("mp4") ? "mp4" : "webm";
      const formData = new FormData();
      formData.append("file", audioBlob, `checkin.${ext}`);
      formData.append("language_hint", "hi-IN");

      const response = await fetch(`${API_URL}/transcribe`, {
        method: "POST",
        body: formData,
      });
      const data = await response.json();
      if (!response.ok) {
        throw new Error(
          data.detail || `Transcription failed (${response.status})`
        );
      }

      const transcript = (data.transcript || "").trim();
      if (!transcript) {
        setError("Could not hear clearly. Please try speaking again.");
        return;
      }

      const updated: ChatMessage[] = [
        ...messages,
        { role: "user", content: transcript },
      ];
      setMessages(updated);
      const sttMeta = `STT: ${data.model} (${data.latency_ms} ms)`;
      await sendToSaathi(updated, sttMeta);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to transcribe audio"
      );
    } finally {
      setTranscribing(false);
    }
  }

  async function handleToggleRecording() {
    if (recording) {
      recorderRef.current?.stop();
      setRecording(false);
      return;
    }

    if (
      typeof navigator === "undefined" ||
      !navigator.mediaDevices?.getUserMedia
    ) {
      setError("Microphone recording is not supported in this browser.");
      return;
    }

    stopAudio();

    setError(null);
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      streamRef.current = stream;
      const mimeType = pickRecorderMimeType();
      const recorder = mimeType
        ? new MediaRecorder(stream, { mimeType })
        : new MediaRecorder(stream);

      chunksRef.current = [];
      recorder.ondataavailable = (event) => {
        if (event.data.size > 0) {
          chunksRef.current.push(event.data);
        }
      };
      recorder.onstop = () => {
        const finalMime = recorder.mimeType || mimeType || "audio/webm";
        const blob = new Blob(chunksRef.current, { type: finalMime });
        stream.getTracks().forEach((t) => t.stop());
        streamRef.current = null;
        void transcribeAndSend(blob, finalMime);
      };

      recorderRef.current = recorder;
      recorder.start();
      setRecording(true);
    } catch (err) {
      setError(
        err instanceof Error
          ? `Mic error: ${err.message}`
          : "Could not access microphone"
      );
    }
  }

  function handleStartCall() {
    setMessages([]);
    setLastMeta(null);
    setCallResult(null);
    void sendToSaathi([]);
  }

  async function handleCompleteCall() {
    if (messages.length === 0 || completing) return;
    stopAudio();
    setCompleting(true);
    setError(null);
    try {
      const response = await fetch(`${API_URL}/calls/complete`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          elder_name: elderName,
          family_contact_name: "Swarit",
          messages,
        }),
      });
      const data = await response.json();
      if (!response.ok) {
        throw new Error(data.detail || `Failed to save call (${response.status})`);
      }
      setCallResult(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save call");
    } finally {
      setCompleting(false);
    }
  }

  function handleSubmit(e: FormEvent) {
    e.preventDefault();
    const trimmed = input.trim();
    if (!trimmed || loading || transcribing) return;

    const updated: ChatMessage[] = [
      ...messages,
      { role: "user", content: trimmed },
    ];
    setMessages(updated);
    setInput("");
    void sendToSaathi(updated);
  }

  const busy = loading || transcribing || completing;

  return (
    <div className="min-h-screen bg-amber-50/50 text-stone-900">
      <main className="mx-auto flex min-h-screen max-w-2xl flex-col px-4 py-8">
        <header className="mb-6 flex flex-wrap items-center justify-between gap-4 border-b border-amber-200 pb-4">
          <div>
            <h1 className="text-2xl font-semibold tracking-tight text-stone-900">
              Saathi Check-in
            </h1>
            <p className="text-sm text-stone-600">
              Week 2 Push-to-Talk Voice • Hindi, Hinglish &amp; English
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <Link
              href="/benchmark"
              className="rounded-lg border border-stone-300 bg-white px-3 py-2 text-sm text-stone-700 hover:bg-stone-50"
            >
              STT Benchmark
            </Link>
            <button
              type="button"
              onClick={() => {
                const next = !voiceEnabled;
                setVoiceEnabled(next);
                if (!next) {
                  stopAudio();
                }
              }}
              className="rounded-lg border border-stone-300 bg-white px-3 py-2 text-sm text-stone-700 hover:bg-stone-50"
            >
              {voiceEnabled ? "Voice: On" : "Voice: Off"}
            </button>
            <select
              aria-label="Elder profile"
              value={elderName}
              onChange={(e) => setElderName(e.target.value as "Mummy" | "Dadi")}
              className="rounded-lg border border-stone-300 bg-white px-3 py-2 text-sm"
              disabled={busy || recording}
            >
              <option value="Mummy">Mummy</option>
              <option value="Dadi">Dadi</option>
            </select>
            <button
              type="button"
              onClick={handleStartCall}
              disabled={busy || recording}
              className="rounded-lg bg-amber-600 px-4 py-2 text-sm font-medium text-white transition hover:bg-amber-700 disabled:opacity-50"
            >
              {messages.length === 0 ? "Start Check-in" : "Restart Call"}
            </button>
            {messages.length > 0 && (
              <button
                type="button"
                onClick={handleCompleteCall}
                disabled={busy || recording}
                className="rounded-lg bg-stone-900 px-3.5 py-2 text-sm font-medium text-white transition hover:bg-stone-800 disabled:opacity-50"
              >
                {completing ? "Saving..." : "End & Save Call"}
              </button>
            )}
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
              Click <strong>Start Check-in</strong> so Saathi greets{" "}
              {elderName}, then use <strong>Speak to Saathi</strong> or type
              below.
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
          {transcribing && (
            <div className="text-sm text-amber-700">
              Listening complete — transcribing your voice...
            </div>
          )}
          {loading && (
            <div className="text-sm text-stone-500">Saathi is thinking...</div>
          )}
          {speaking && (
            <div className="text-sm text-emerald-700">
              Saathi is speaking...
            </div>
          )}
        </section>

        <div className="mt-4 flex flex-col gap-3">
          <button
            type="button"
            onClick={handleToggleRecording}
            disabled={busy}
            className={`w-full rounded-xl px-5 py-3.5 text-base font-semibold text-white transition disabled:opacity-50 ${
              recording
                ? "bg-red-600 hover:bg-red-700"
                : "bg-emerald-700 hover:bg-emerald-800"
            }`}
          >
            {recording
              ? "Stop & Send Recording"
              : `Speak as ${elderName} (Push-to-Talk)`}
          </button>

          <form onSubmit={handleSubmit} className="flex gap-2">
            <input
              type="text"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder={`Or type as ${elderName} (fallback)`}
              className="flex-1 rounded-xl border border-stone-300 bg-white px-4 py-3 text-base focus:border-amber-500 focus:outline-none"
              disabled={busy || recording}
            />
            <button
              type="submit"
              disabled={busy || recording || !input.trim()}
              className="rounded-xl bg-stone-900 px-5 py-3 text-sm font-medium text-white transition hover:bg-stone-800 disabled:opacity-50"
            >
              Send
            </button>
          </form>
        </div>

        {lastMeta && (
          <p className="mt-2 text-right text-xs text-stone-500">{lastMeta}</p>
        )}

        {callResult && (
          <section className="mt-4 rounded-2xl border border-emerald-200 bg-white p-4 shadow-sm">
            <div className="mb-2 flex items-center justify-between">
              <h2 className="text-sm font-semibold text-emerald-900">
                Post-Call Family Summary &amp; Signals
              </h2>
              <span className="rounded-full bg-emerald-100 px-2.5 py-0.5 text-xs font-medium text-emerald-800">
                {callResult.saved_to_db ? "Saved to Supabase" : "Extracted (stateless)"}
              </span>
            </div>
            <p className="text-sm text-stone-800">
              {callResult.extraction.summary}
            </p>
            <div className="mt-3 grid grid-cols-2 gap-2 text-xs sm:grid-cols-4">
              <div className="rounded-lg bg-stone-50 p-2">
                <span className="text-stone-500">Mood:</span>{" "}
                <strong>{callResult.extraction.mood ?? "unknown"} / 5</strong>
              </div>
              <div className="rounded-lg bg-stone-50 p-2">
                <span className="text-stone-500">Meds:</span>{" "}
                <strong>{callResult.extraction.meds_taken}</strong>
              </div>
              <div className="rounded-lg bg-stone-50 p-2">
                <span className="text-stone-500">Sleep:</span>{" "}
                <strong>{callResult.extraction.sleep}</strong>
              </div>
              <div className="rounded-lg bg-stone-50 p-2">
                <span className="text-stone-500">Meals:</span>{" "}
                <strong>{callResult.extraction.meals}</strong>
              </div>
            </div>
            {Object.entries(callResult.extraction.evidence_quotes).some(
              ([, quote]) => Boolean(quote)
            ) && (
              <div className="mt-3 border-t border-stone-100 pt-2 text-xs text-stone-600">
                <strong>Evidence quotes:</strong>{" "}
                {Object.entries(callResult.extraction.evidence_quotes)
                  .filter(([, quote]) => Boolean(quote))
                  .map(([k, quote]) => `${k}: "${quote}"`)
                  .join(" • ")}
              </div>
            )}
          </section>
        )}
      </main>
    </div>
  );
}
