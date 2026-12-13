"use client";

import { FormEvent, useState } from "react";

const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

type FamilyPinModalProps = {
  elderName: string;
  title?: string;
  subtitle?: string;
  confirmLabel?: string;
  onVerified: () => void;
  onCancel: () => void;
};

/**
 * Prompts for the elder's 4-6 digit Family Access PIN (strictly enforced when configured)
 * before switching from Elder Mode into the Family Dashboard or unpairing the device.
 */
export function FamilyPinModal({
  elderName,
  title = "Family Access PIN Required",
  subtitle,
  confirmLabel = "Unlock Family Access →",
  onVerified,
  onCancel,
}: FamilyPinModalProps) {
  const [pin, setPin] = useState("");
  const [checking, setChecking] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    const cleaned = pin.replace(/\D/g, "");
    if (cleaned.length < 4 || cleaned.length > 6) {
      setErrorMsg("Enter the 4 to 6 digit Family PIN.");
      return;
    }
    setChecking(true);
    setErrorMsg(null);
    try {
      const res = await fetch(`${API_URL}/dashboard/verify-pin`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ elder_name: elderName, pin: cleaned }),
      });
      const body = (await res.json()) as {
        has_pin?: boolean;
        verified?: boolean;
        detail?: string;
      };
      if (!res.ok) {
        throw new Error(body.detail || "Could not verify Family PIN.");
      }
      if (!body.has_pin) {
        setErrorMsg(
          `No Family PIN is set yet for ${elderName}. Please set one from the Family Dashboard first.`,
        );
        return;
      }
      if (!body.verified) {
        setErrorMsg("Incorrect Family PIN. Please try again.");
        setPin("");
        return;
      }
      onVerified();
    } catch (err) {
      setErrorMsg(
        err instanceof Error ? err.message : "Could not verify Family PIN.",
      );
    } finally {
      setChecking(false);
    }
  }

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label={title}
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/60 p-4 backdrop-blur-xs"
    >
      <div className="w-full max-w-sm rounded-3xl border border-slate-200 bg-white p-6 text-slate-900 shadow-2xl">
        <div className="flex items-start justify-between gap-3">
          <div>
            <span className="inline-flex items-center gap-1 rounded-full bg-violet-100 px-2.5 py-0.5 text-[11px] font-bold text-[#473DE0]">
              🔒 Family Only
            </span>
            <h2 className="mt-2 font-serif text-xl font-semibold text-slate-950">
              {title}
            </h2>
            <p className="mt-1 text-xs leading-relaxed text-slate-600">
              {subtitle ||
                `Enter the 4–6 digit PIN set by family for ${elderName} to access insights & settings.`}
            </p>
          </div>
          <button
            type="button"
            onClick={onCancel}
            className="rounded-lg px-2 py-1 text-sm text-slate-500 hover:bg-slate-100"
          >
            ✕
          </button>
        </div>

        <form onSubmit={handleSubmit} className="mt-4 space-y-3">
          <input
            type="password"
            inputMode="numeric"
            autoFocus
            maxLength={6}
            value={pin}
            onChange={(e) => {
              setPin(e.target.value.replace(/\D/g, "").slice(0, 6));
              if (errorMsg) setErrorMsg(null);
            }}
            placeholder="••••"
            className="w-full rounded-2xl border border-slate-300 bg-slate-50 px-4 py-3 text-center font-mono text-2xl font-bold tracking-[0.45em] text-slate-950 placeholder:tracking-[0.35em] focus:border-[#473DE0] focus:bg-white focus:outline-none"
          />

          {errorMsg && (
            <p className="rounded-xl bg-rose-50 px-3 py-2 text-xs font-medium text-rose-700">
              {errorMsg}
            </p>
          )}

          <div className="flex gap-2 pt-1">
            <button
              type="button"
              onClick={onCancel}
              className="flex-1 rounded-full border border-slate-200 py-2.5 text-xs font-semibold text-slate-700 hover:bg-slate-50"
            >
              Stay in Elder Mode
            </button>
            <button
              type="submit"
              disabled={checking || pin.length < 4}
              className="flex-1 rounded-full bg-[#473DE0] py-2.5 text-xs font-semibold text-white transition hover:bg-[#3B32C4] disabled:opacity-50"
            >
              {checking ? "Checking..." : confirmLabel}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
