"use client";

import Image from "next/image";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";

type PromptItem = {
  id: string;
  category: string;
  prompt: string;
  keywords: string[];
  recorded: boolean;
  filename: string | null;
};

const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

function pickRecorderMimeType(): string | undefined {
  if (typeof MediaRecorder === "undefined") return undefined;
  const candidates = ["audio/webm;codecs=opus", "audio/webm", "audio/mp4"];
  return candidates.find((type) => MediaRecorder.isTypeSupported(type));
}

export default function BenchmarkRecorderPage() {
  const [items, setItems] = useState<PromptItem[]>([]);
  const [index, setIndex] = useState(0);
  const [recording, setRecording] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [statusNote, setStatusNote] = useState<string | null>(null);

  const recorderRef = useRef<MediaRecorder | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const chunksRef = useRef<Blob[]>([]);

  useEffect(() => {
    let cancelled = false;
    async function fetchInitial() {
      try {
        const res = await fetch(`${API_URL}/benchmark/prompts`);
        const data = await res.json();
        if (!res.ok) {
          throw new Error(data.detail || "Failed to load prompts");
        }
        if (cancelled) return;
        setItems(data);
        const firstMissing = data.findIndex((p: PromptItem) => !p.recorded);
        if (firstMissing >= 0) {
          setIndex(firstMissing);
        }
      } catch (err) {
        if (!cancelled) {
          setError(err instanceof Error ? err.message : "Could not load prompts");
        }
      }
    }
    void fetchInitial();
    return () => {
      cancelled = true;
      streamRef.current?.getTracks().forEach((t) => t.stop());
    };
  }, []);

  async function uploadClip(clipId: string, blob: Blob, mimeType: string) {
    setSaving(true);
    setError(null);
    try {
      const ext = mimeType.includes("mp4") ? "mp4" : "webm";
      const formData = new FormData();
      formData.append("file", blob, `${clipId}.${ext}`);

      const res = await fetch(`${API_URL}/benchmark/clips/${clipId}`, {
        method: "POST",
        body: formData,
      });
      const data = await res.json();
      if (!res.ok) {
        throw new Error(data.detail || "Failed to save clip");
      }

      setItems((prev) =>
        prev.map((item) =>
          item.id === clipId
            ? { ...item, recorded: true, filename: data.filename }
            : item
        )
      );
      setStatusNote(`Saved ${data.filename} (${Math.round(data.bytes_saved / 1024)} KB)`);
      if (index < items.length - 1) {
        setIndex((prev) => prev + 1);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save clip");
    } finally {
      setSaving(false);
    }
  }

  async function handleToggleRecording() {
    const current = items[index];
    if (!current) return;

    if (recording) {
      recorderRef.current?.stop();
      setRecording(false);
      return;
    }

    if (!navigator.mediaDevices?.getUserMedia) {
      setError("Microphone recording is not supported in this browser.");
      return;
    }

    setError(null);
    setStatusNote(null);
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      streamRef.current = stream;
      const mimeType = pickRecorderMimeType();
      const recorder = mimeType
        ? new MediaRecorder(stream, { mimeType })
        : new MediaRecorder(stream);

      chunksRef.current = [];
      recorder.ondataavailable = (event) => {
        if (event.data.size > 0) chunksRef.current.push(event.data);
      };
      recorder.onstop = () => {
        const finalMime = recorder.mimeType || mimeType || "audio/webm";
        const blob = new Blob(chunksRef.current, { type: finalMime });
        stream.getTracks().forEach((t) => t.stop());
        streamRef.current = null;
        void uploadClip(current.id, blob, finalMime);
      };

      recorderRef.current = recorder;
      recorder.start();
      setRecording(true);
    } catch (err) {
      setError(
        err instanceof Error ? `Mic error: ${err.message}` : "Could not access mic"
      );
    }
  }

  const current = items[index];
  const recordedCount = items.filter((item) => item.recorded).length;

  return (
    <div className="min-h-screen bg-amber-50/50 text-stone-900">
      <main className="mx-auto flex min-h-screen max-w-2xl flex-col px-4 py-8">
        <header className="mb-6 flex items-center justify-between gap-4 border-b border-amber-200 pb-4">
          <div className="flex items-center gap-3">
            <Image
              src="/saathi-logo-mark.png"
              alt="Saathi · साथी"
              width={40}
              height={40}
              className="h-10 w-10 shrink-0 rounded-xl object-contain"
            />
            <div>
              <h1 className="text-2xl font-semibold tracking-tight text-stone-900">
                20-Clip STT Benchmark Recorder
              </h1>
              <p className="text-sm text-stone-600">
                Recorded locally into <code>eval/stt_clips/</code> (gitignored)
              </p>
            </div>
          </div>
          <Link
            href="/elder"
            className="rounded-lg border border-stone-300 bg-white px-3 py-2 text-sm text-stone-700 hover:bg-stone-50"
          >
            ← Back to Check-in
          </Link>
        </header>

        {error && (
          <div className="mb-4 rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800">
            {error}
          </div>
        )}

        {statusNote && (
          <div className="mb-4 rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800">
            {statusNote}
          </div>
        )}

        <div className="mb-4 flex items-center justify-between text-sm text-stone-600">
          <span>
            Progress: <strong>{recordedCount}</strong> / {items.length} clips
            recorded
          </span>
          {current && (
            <span className="rounded-full bg-amber-100 px-2.5 py-0.5 text-xs font-medium text-amber-800">
              {current.id} • {current.category}
            </span>
          )}
        </div>

        <div className="mb-6 h-2 w-full overflow-hidden rounded-full bg-stone-200">
          <div
            className="h-full bg-amber-600 transition-all"
            style={{
              width: items.length
                ? `${Math.round((recordedCount / items.length) * 100)}%`
                : "0%",
            }}
          />
        </div>

        {current ? (
          <section className="rounded-2xl border border-amber-200 bg-white p-6 shadow-sm">
            <div className="mb-2 flex items-center justify-between text-xs uppercase tracking-wide text-stone-500">
              <span>
                Prompt {index + 1} of {items.length}
              </span>
              <span>
                {current.recorded ? `Recorded (${current.filename})` : "Not recorded yet"}
              </span>
            </div>

            <p className="my-6 text-2xl font-medium leading-snug text-stone-900">
              “{current.prompt}”
            </p>

            <button
              type="button"
              onClick={handleToggleRecording}
              disabled={saving}
              className={`w-full rounded-xl px-5 py-4 text-base font-semibold text-white transition disabled:opacity-50 ${
                recording
                  ? "bg-red-600 hover:bg-red-700"
                  : "bg-emerald-700 hover:bg-emerald-800"
              }`}
            >
              {saving
                ? "Saving clip..."
                : recording
                  ? "Stop & Save Clip"
                  : current.recorded
                    ? "Re-record Clip"
                    : "Record Clip"}
            </button>

            <div className="mt-4 flex justify-between">
              <button
                type="button"
                onClick={() => setIndex((i) => Math.max(0, i - 1))}
                disabled={index === 0 || recording || saving}
                className="rounded-lg border border-stone-300 px-4 py-2 text-sm disabled:opacity-40"
              >
                ← Previous
              </button>
              <button
                type="button"
                onClick={() => setIndex((i) => Math.min(items.length - 1, i + 1))}
                disabled={index >= items.length - 1 || recording || saving}
                className="rounded-lg border border-stone-300 px-4 py-2 text-sm disabled:opacity-40"
              >
                Next →
              </button>
            </div>
          </section>
        ) : (
          <p className="text-sm text-stone-500">Loading prompts...</p>
        )}

        <div className="mt-6 rounded-xl border border-stone-200 bg-white p-4 text-sm text-stone-700">
          <p className="font-medium text-stone-900">After recording clips:</p>
          <p className="mt-1">
            Run the benchmark script from your terminal to compare{" "}
            <code>whisper-base</code>, <code>whisper-small</code>, and{" "}
            <code>gemini-3.5-flash-lite</code>:
          </p>
          <pre className="mt-2 overflow-x-auto rounded bg-stone-100 p-2 text-xs">
            backend/.venv/bin/python eval/stt_benchmark.py
          </pre>
        </div>
      </main>
    </div>
  );
}
