"use client";

import { useEffect, useRef, useState } from "react";
import { SaathiCompanion } from "./SaathiCompanion";

export type IncomingCallPayload = {
  id: string;
  elder_name: string;
  kind: string;
  channel: string;
  scheduled_for: string;
  reminder_instruction?: string | null;
};

type IncomingCallScreenProps = {
  call: IncomingCallPayload;
  elderName: string;
  onAnswer: () => void;
  onDecline: () => void;
};

function formatRingElapsed(seconds: number): string {
  const mins = Math.floor(seconds / 60);
  const secs = seconds % 60;
  return `${String(mins).padStart(2, "0")}:${String(secs).padStart(2, "0")}`;
}

/**
 * Full-screen incoming phone call interface with continuous synthesized dual-tone
 * ringtone and mobile vibration until the elder answers or declines.
 */
export function IncomingCallScreen({
  call,
  elderName,
  onAnswer,
  onDecline,
}: IncomingCallScreenProps) {
  const [ringMuted, setRingMuted] = useState(false);
  const [audioBlocked, setAudioBlocked] = useState(false);
  const [ringSeconds, setRingSeconds] = useState(0);
  const audioCtxRef = useRef<AudioContext | null>(null);
  const mutedRef = useRef(false);

  useEffect(() => {
    mutedRef.current = ringMuted;
    if (ringMuted && typeof navigator !== "undefined" && "vibrate" in navigator) {
      try {
        navigator.vibrate(0);
      } catch {
        // Ignore vibration API errors
      }
    }
  }, [ringMuted]);

  useEffect(() => {
    const timer = window.setInterval(() => {
      setRingSeconds((prev) => prev + 1);
    }, 1000);
    return () => window.clearInterval(timer);
  }, [call.id]);

  useEffect(() => {
    if (typeof window === "undefined") return;
    const AudioCtx =
      window.AudioContext ||
      (window as unknown as { webkitAudioContext?: typeof AudioContext })
        .webkitAudioContext;
    if (!AudioCtx) return;

    const ctx = new AudioCtx();
    audioCtxRef.current = ctx;

    const playCadenceBurst = async () => {
      if (mutedRef.current) return;
      if (ctx.state === "suspended") {
        try {
          await ctx.resume();
        } catch {
          setAudioBlocked(true);
          return;
        }
      }
      if (ctx.state !== "running") {
        setAudioBlocked(true);
        return;
      }
      setAudioBlocked(false);

      if (typeof navigator !== "undefined" && "vibrate" in navigator) {
        try {
          navigator.vibrate([450, 220, 450, 900]);
        } catch {
          // Ignore unsupported vibration
        }
      }

      // High-volume classic smartphone trilling ringtone (784-1568 Hz speaker-optimized + compressor)
      const now = ctx.currentTime;
      const compressor = ctx.createDynamicsCompressor();
      compressor.threshold.setValueAtTime(-10, now);
      compressor.knee.setValueAtTime(12, now);
      compressor.ratio.setValueAtTime(6, now);
      compressor.attack.setValueAtTime(0.005, now);
      compressor.release.setValueAtTime(0.15, now);
      compressor.connect(ctx.destination);

      const bursts = [
        { offset: 0.0, duration: 0.9 },
        { offset: 1.08, duration: 0.9 },
      ];
      bursts.forEach(({ offset, duration }) => {
        const oscLow = ctx.createOscillator();
        const oscMid = ctx.createOscillator();
        const oscBell = ctx.createOscillator();
        const gain = ctx.createGain();
        oscLow.type = "triangle";
        oscMid.type = "sine";
        oscBell.type = "sine";

        // Rapid ring trill every 60ms so it sounds like an unmistakable loud phone ring
        const stepSec = 0.06;
        const steps = Math.floor(duration / stepSec);
        for (let i = 0; i <= steps; i += 1) {
          const t = now + offset + i * stepSec;
          const highPhase = i % 2 === 1;
          oscLow.frequency.setValueAtTime(highPhase ? 880 : 784, t);
          oscMid.frequency.setValueAtTime(highPhase ? 1174.66 : 1046.5, t);
          oscBell.frequency.setValueAtTime(highPhase ? 1760 : 1567.98, t);
        }

        gain.gain.setValueAtTime(0.0001, now + offset);
        gain.gain.exponentialRampToValueAtTime(0.62, now + offset + 0.035);
        gain.gain.setValueAtTime(0.62, now + offset + duration - 0.06);
        gain.gain.exponentialRampToValueAtTime(0.0001, now + offset + duration);

        oscLow.connect(gain);
        oscMid.connect(gain);
        oscBell.connect(gain);
        gain.connect(compressor);

        oscLow.start(now + offset);
        oscMid.start(now + offset);
        oscBell.start(now + offset);
        oscLow.stop(now + offset + duration + 0.02);
        oscMid.stop(now + offset + duration + 0.02);
        oscBell.stop(now + offset + duration + 0.02);
      });
    };

    const unlockOnGesture = () => {
      if (ctx.state === "suspended") {
        void ctx
          .resume()
          .then(() => {
            setAudioBlocked(false);
            void playCadenceBurst();
          })
          .catch(() => undefined);
      }
    };

    window.addEventListener("pointerdown", unlockOnGesture, { passive: true });
    void playCadenceBurst();
    const loopId = window.setInterval(() => {
      void playCadenceBurst();
    }, 3600);

    return () => {
      window.removeEventListener("pointerdown", unlockOnGesture);
      window.clearInterval(loopId);
      if (typeof navigator !== "undefined" && "vibrate" in navigator) {
        try {
          navigator.vibrate(0);
        } catch {
          // Ignore
        }
      }
      audioCtxRef.current = null;
      void ctx.close().catch(() => undefined);
    };
  }, [call.id]);

  function handleStopAndAnswer() {
    setRingMuted(true);
    onAnswer();
  }

  function handleStopAndDecline() {
    setRingMuted(true);
    onDecline();
  }

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label={`Incoming Saathi voice call for ${elderName}`}
      className="fixed inset-0 z-50 flex flex-col justify-between overflow-y-auto bg-gradient-to-b from-[#16113D] via-[#271E66] to-[#0D0A22] px-6 py-8 text-white sm:py-12"
    >
      {/* Top Call Header */}
      <div className="mx-auto flex w-full max-w-md items-center justify-between">
        <div className="inline-flex items-center gap-2 rounded-full border border-white/15 bg-white/10 px-3.5 py-1.5 backdrop-blur-md">
          <span className="h-2.5 w-2.5 animate-pulse rounded-full bg-emerald-400" />
          <span className="text-xs font-semibold tracking-wide text-emerald-100">
            Saathi Voice Call · {formatRingElapsed(ringSeconds)}
          </span>
        </div>

        <button
          type="button"
          onClick={() => setRingMuted((prev) => !prev)}
          className="rounded-full border border-white/15 bg-white/10 px-3.5 py-1.5 text-xs font-semibold text-indigo-100 transition hover:bg-white/20"
        >
          {ringMuted ? "🔇 Ring Muted" : "🔔 Mute Ring"}
        </button>
      </div>

      {/* Center Caller Stage */}
      <div className="mx-auto my-auto flex w-full max-w-md flex-col items-center py-6 text-center">
        <p className="text-xs font-bold uppercase tracking-[0.22em] text-indigo-200/90">
          Incoming Call · नूर का फ़ोन
        </p>

        <div className="relative mt-6 flex items-center justify-center">
          <span
            aria-hidden="true"
            className="absolute h-52 w-52 animate-ping rounded-full bg-violet-400/20"
            style={{ animationDuration: "2.2s" }}
          />
          <span
            aria-hidden="true"
            className="absolute h-44 w-44 animate-pulse rounded-full border-2 border-emerald-300/40 bg-indigo-500/20"
          />
          <div className="relative flex h-40 w-40 items-center justify-center rounded-full border-2 border-white/30 bg-gradient-to-br from-[#4F46E5]/85 to-[#7C3AED]/85 shadow-[0_0_60px_rgba(124,58,237,0.55)] backdrop-blur-md">
            <SaathiCompanion
              mood={5}
              emotion="joyful"
              state="speaking"
              elderName={elderName}
              sizeClass="h-32 w-32"
              emotionNote=""
            />
          </div>
        </div>

        <h1 className="mt-7 font-serif text-4xl font-bold tracking-tight text-white sm:text-5xl">
          Noor · साथी
        </h1>
        <p className="mt-2 text-base font-medium text-indigo-100">
          Calling <span className="font-bold text-amber-200">{elderName}</span> for daily check-in
        </p>

        {call.reminder_instruction && (
          <div className="mt-4 max-w-sm rounded-2xl border border-amber-200/30 bg-amber-300/15 px-4 py-2.5 text-xs font-medium text-amber-100 backdrop-blur-sm">
            Family note: &ldquo;{call.reminder_instruction}&rdquo;
          </div>
        )}

        {audioBlocked && !ringMuted && (
          <button
            type="button"
            onClick={() => {
              if (audioCtxRef.current && audioCtxRef.current.state === "suspended") {
                void audioCtxRef.current.resume().then(() => setAudioBlocked(false));
              }
            }}
            className="mt-4 rounded-full border border-white/25 bg-white/15 px-4 py-1.5 text-xs font-semibold text-white transition hover:bg-white/25"
          >
            🔊 Tap anywhere to hear ringtone
          </button>
        )}
      </div>

      {/* Bottom Native-Style Accept / Decline Buttons */}
      <div className="mx-auto flex w-full max-w-sm items-center justify-around pb-4 pt-2">
        <div className="flex flex-col items-center gap-2.5">
          <button
            type="button"
            onClick={handleStopAndDecline}
            aria-label="Decline call"
            className="flex h-20 w-20 items-center justify-center rounded-full bg-rose-600 text-white shadow-[0_12px_32px_rgba(225,29,72,0.55)] transition active:scale-95 hover:bg-rose-500"
          >
            <svg
              viewBox="0 0 24 24"
              className="h-9 w-9 rotate-[135deg]"
              fill="currentColor"
              aria-hidden="true"
            >
              <path d="M6.62 10.79a15.05 15.05 0 006.59 6.59l2.2-2.2a1 1 0 011.01-.24c1.12.37 2.33.57 3.58.57a1 1 0 011 1V20a1 1 0 01-1 1C10.61 21 3 13.39 3 4a1 1 0 011-1h3.5a1 1 0 011 1c0 1.25.2 2.46.57 3.58a1 1 0 01-.25 1.01l-2.2 2.2z" />
            </svg>
          </button>
          <span className="text-xs font-semibold text-rose-100">
            Decline · अभी नहीं
          </span>
        </div>

        <div className="flex flex-col items-center gap-2.5">
          <div className="relative flex items-center justify-center">
            <span
              aria-hidden="true"
              className="absolute inset-0 animate-ping rounded-full bg-emerald-400/50"
            />
            <button
              type="button"
              onClick={handleStopAndAnswer}
              aria-label="Answer call"
              className="relative flex h-20 w-20 items-center justify-center rounded-full bg-emerald-500 text-white shadow-[0_12px_34px_rgba(16,185,129,0.6)] transition active:scale-95 hover:bg-emerald-400"
            >
              <svg
                viewBox="0 0 24 24"
                className="h-9 w-9"
                fill="currentColor"
                aria-hidden="true"
              >
                <path d="M6.62 10.79a15.05 15.05 0 006.59 6.59l2.2-2.2a1 1 0 011.01-.24c1.12.37 2.33.57 3.58.57a1 1 0 011 1V20a1 1 0 01-1 1C10.61 21 3 13.39 3 4a1 1 0 011-1h3.5a1 1 0 011 1c0 1.25.2 2.46.57 3.58a1 1 0 01-.25 1.01l-2.2 2.2z" />
              </svg>
            </button>
          </div>
          <span className="text-xs font-bold text-emerald-100">
            Answer · उठाएं
          </span>
        </div>
      </div>
    </div>
  );
}
