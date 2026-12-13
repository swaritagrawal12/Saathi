"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { SaathiBrandMark } from "./SaathiBrandMark";
import { CompanionState, SaathiCompanion } from "./SaathiCompanion";

function IconVolume({ muted }: { muted: boolean }) {
  return (
    <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.1" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <polygon points="11 5 6 9 2 9 2 15 6 15 11 19 11 5" />
      {muted ? (
        <>
          <line x1="22" y1="9" x2="16" y2="15" />
          <line x1="16" y1="9" x2="22" y2="15" />
        </>
      ) : (
        <>
          <path d="M15.54 8.46a5 5 0 0 1 0 7.07" />
          <path d="M19.07 4.93a10 10 0 0 1 0 14.14" />
        </>
      )}
    </svg>
  );
}

function IconEye({ off }: { off: boolean }) {
  return (
    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M2 12s3-7 10-7 10 7 10 7-3 7-10 7-10-7-10-7Z" />
      <circle cx="12" cy="12" r="3" />
      {off && <line x1="3" y1="3" x2="21" y2="21" />}
    </svg>
  );
}

function IconCopy({ done }: { done: boolean }) {
  return done ? (
    <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.3" strokeLinecap="round" strokeLinejoin="round" className="text-emerald-600" aria-hidden="true">
      <polyline points="20 6 9 17 4 12" />
    </svg>
  ) : (
    <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <rect width="14" height="14" x="8" y="8" rx="2" ry="2" />
      <path d="M4 16c-1.1 0-2-.9-2-2V4c0-1.1.9-2 2-2h10c1.1 0 2 .9 2 2" />
    </svg>
  );
}

function IconPlus() {
  return (
    <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <line x1="12" y1="5" x2="12" y2="19" />
      <line x1="5" y1="12" x2="19" y2="12" />
    </svg>
  );
}

type FocusedField =
  | "intro"
  | "familyName"
  | "familyPhone"
  | "familyAddress"
  | "elderName"
  | "relation"
  | "language"
  | "callTime"
  | "reminders"
  | "elderPhone"
  | "pin";

export type CreatedProfileResult = {
  elderName: string;
  familyName: string;
  familyPhone: string;
  familyAddress: string;
  relation: string;
  pairingCode: string | null;
};

interface QuietNotebookOnboardingProps {
  apiUrl: string;
  existingEldersCount: number;
  onSwitchToElderPairing: () => void;
  onCancelToSwitcher?: () => void;
  onProfileCreated: (result: CreatedProfileResult) => void;
}

const DEFAULT_HABITS = ["BP tablet", "Sugar", "Walk", "Water"] as const;
const RELATION_OPTIONS = [
  "Son",
  "Daughter",
  "Spouse",
  "Grandchild",
  "Caregiver",
  "Family",
] as const;

const LANGUAGE_OPTIONS = ["Hinglish", "Hindi", "English"] as const;

function buildNoorGuidance(params: {
  field: FocusedField;
  familyName: string;
  elderName: string;
  errorMsg: string | null;
  saving: boolean;
  created: CreatedProfileResult | null;
}): string {
  const { field, familyName, elderName, errorMsg, saving, created } = params;
  if (created) {
    return `Badhai ho ${created.familyName.split(" ")[0]}! ${created.elderName} ki profile tayyar hai. Ab elder ke phone par pairing code dalein.`;
  }
  if (saving) {
    return `Ek second, main ${elderName.trim() || "buzurg"} aur aapki profile save kar rahi hoon...`;
  }
  if (errorMsg) {
    return errorMsg;
  }

  const firstName = familyName.trim().split(" ")[0];
  const elder = elderName.trim() || "apne buzurg";

  switch (field) {
    case "familyName":
      return "Pehle aap apna naam likhein — urgent alerts par aapka naam dikhega.";
    case "familyPhone":
      return "Aapka phone number sirf family alerts aur emergency madad ke liye safe rakha jaata hai.";
    case "familyAddress":
      return "Address bilkul optional hai — aap chaahein toh khaali chhod sakte hain.";
    case "elderName":
      return `Apne buzurg ko pyaar se kya bulate hain? Jaise Mummy, Papa, Dadi ya Nanaji.`;
    case "relation":
      return `Aapka rishta batane se Noor ${elder} se aur apnapan se baat kar paati hai.`;
    case "language":
      return `Woh bhasha chuniye jismein ${elder} ko baat karne mein sabse aasani ho.`;
    case "callTime":
      return `Is samay Noor rozana pyaar se ${elder} ko check-in call karegi.`;
    case "reminders":
      return "Dawai ya walk choose karein — Noor baat-baat mein pyaar se yaad dila degi.";
    case "elderPhone":
      return "Elder phone optional hai — pairing code se unka phone alag se connect ho jayega.";
    case "pin":
      return "4–6 digit PIN se aapka Family Dashboard aur mood insights elder mode se alag rehte hain.";
    default:
      return firstName
        ? `Namaste ${firstName}! Aapke details upar aur ${elder} ki details neeche ek saath bhar lein.`
        : "Namaste! Aapke details upar aur buzurg ki details neeche ek saath bhar lein.";
  }
}

function formatCodeDisplay(code: string | null): string {
  if (!code) return "------";
  const clean = code.replace(/\s+/g, "");
  return clean.length === 6 ? `${clean.slice(0, 3)} ${clean.slice(3)}` : clean;
}

export function QuietNotebookOnboarding({
  apiUrl,
  existingEldersCount,
  onSwitchToElderPairing,
  onCancelToSwitcher,
  onProfileCreated,
}: QuietNotebookOnboardingProps) {
  const [focusedField, setFocusedField] = useState<FocusedField>("intro");
  const [voiceOn, setVoiceOn] = useState(false);
  const [noorState, setNoorState] = useState<CompanionState>("idle");

  // 01 · Your details
  const [familyName, setFamilyName] = useState("");
  const [familyPhone, setFamilyPhone] = useState("");
  const [familyAddress, setFamilyAddress] = useState("");

  // 02 · Elder profile
  const [elderName, setElderName] = useState("");
  const [relation, setRelation] = useState("Son");
  const [language, setLanguage] = useState("Hinglish");
  const [callTime, setCallTime] = useState("10:00");
  const [selectedHabits, setSelectedHabits] = useState<string[]>(["BP tablet", "Sugar"]);
  const [customHabitInput, setCustomHabitInput] = useState("");
  const [showCustomInput, setShowCustomInput] = useState(false);
  const [elderPhone, setElderPhone] = useState("");

  // 03 · Family PIN
  const [familyPin, setFamilyPin] = useState("");
  const [showPin, setShowPin] = useState(false);

  const [saving, setSaving] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [createdResult, setCreatedResult] = useState<CreatedProfileResult | null>(null);
  const [copiedCode, setCopiedCode] = useState(false);

  const lastSpokenRef = useRef<string>("");

  const guidanceText = useMemo(
    () =>
      buildNoorGuidance({
        field: focusedField,
        familyName,
        elderName,
        errorMsg,
        saving,
        created: createdResult,
      }),
    [focusedField, familyName, elderName, errorMsg, saving, createdResult],
  );

  const stopSpeech = useCallback(() => {
    if (typeof window !== "undefined" && "speechSynthesis" in window) {
      try {
        window.speechSynthesis.cancel();
      } catch {
        // Ignore TTS cancel errors on WebViews
      }
    }
    setNoorState("idle");
  }, []);

  const speakGuidance = useCallback(
    (text: string) => {
      if (typeof window === "undefined" || !("speechSynthesis" in window)) return;
      try {
        window.speechSynthesis.cancel();
        const utter = new SpeechSynthesisUtterance(text);
        utter.lang = "en-IN";
        utter.rate = 0.96;
        utter.pitch = 1.04;
        utter.onstart = () => setNoorState("speaking");
        utter.onend = () => setNoorState("idle");
        utter.onerror = () => setNoorState("idle");
        window.speechSynthesis.speak(utter);
      } catch {
        setNoorState("idle");
      }
    },
    [],
  );

  useEffect(() => {
    return () => stopSpeech();
  }, [stopSpeech]);

  useEffect(() => {
    if (!voiceOn) return;
    if (lastSpokenRef.current === guidanceText) return;
    lastSpokenRef.current = guidanceText;
    speakGuidance(guidanceText);
  }, [voiceOn, guidanceText, speakGuidance]);

  function handleToggleGuideVoice() {
    if (voiceOn) {
      setVoiceOn(false);
      stopSpeech();
      return;
    }
    setVoiceOn(true);
    lastSpokenRef.current = guidanceText;
    speakGuidance(guidanceText);
  }

  function handleToggleHabit(habit: string) {
    setSelectedHabits((prev) =>
      prev.includes(habit) ? prev.filter((item) => item !== habit) : [...prev, habit],
    );
  }

  function handleAddCustomHabit() {
    const clean = customHabitInput.trim();
    if (!clean) {
      setShowCustomInput(false);
      return;
    }
    setSelectedHabits((prev) => (prev.includes(clean) ? prev : [...prev, clean]));
    setCustomHabitInput("");
    setShowCustomInput(false);
  }

  async function handleCopyPairingCode() {
    if (!createdResult?.pairingCode || typeof navigator === "undefined") return;
    try {
      await navigator.clipboard.writeText(createdResult.pairingCode);
      setCopiedCode(true);
      window.setTimeout(() => setCopiedCode(false), 1800);
    } catch {
      // Clipboard blocked on insecure context
    }
  }

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setErrorMsg(null);

    const cleanFamilyName = familyName.trim();
    const cleanFamilyPhone = familyPhone.trim();
    const cleanFamilyAddress = familyAddress.trim();
    const cleanElderName = elderName.trim();
    const cleanElderPhone = elderPhone.trim();
    const cleanPin = familyPin.replace(/\D/g, "");

    if (!cleanFamilyName) {
      setFocusedField("familyName");
      setErrorMsg("Kripya pehle aapka naam likhein.");
      return;
    }
    if (!cleanFamilyPhone || cleanFamilyPhone.replace(/\D/g, "").length < 7) {
      setFocusedField("familyPhone");
      setErrorMsg("Kripya sahi phone number dalein taaki alerts mil sakein.");
      return;
    }
    if (!cleanElderName) {
      setFocusedField("elderName");
      setErrorMsg("Apne buzurg ka naam likhein (jaise Mummy, Papa, Dadi).");
      return;
    }
    if (cleanPin.length < 4 || cleanPin.length > 6) {
      setFocusedField("pin");
      setErrorMsg("Family Access PIN 4 se 6 digits ka hona zaroori hai.");
      return;
    }

    setSaving(true);
    setNoorState("thinking");

    try {
      const createRes = await fetch(`${apiUrl}/dashboard/elders`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          name: cleanElderName,
          preferred_language: language,
          call_time: callTime || "10:00",
          medicines: selectedHabits,
          interests: [],
          family_contact_name: cleanFamilyName,
          family_relation: relation.toLowerCase(),
          family_contact_phone: cleanFamilyPhone,
          family_contact_address: cleanFamilyAddress || null,
          phone: cleanElderPhone || null,
          consent_granted: true,
          family_pin: cleanPin,
        }),
      });

      const createPayload = await createRes.json().catch(() => ({}));
      if (!createRes.ok) {
        throw new Error(
          createPayload.detail || "Profile save nahi ho paayi. Dobara koshish karein.",
        );
      }

      const savedElderName = createPayload.name || cleanElderName;

      // Immediately generate a 6-digit pairing code for the Elder's phone.
      let pairingCode: string | null = null;
      try {
        const pairRes = await fetch(`${apiUrl}/pairing/codes`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            elder_name: savedElderName,
            ttl_minutes: 30,
          }),
        });
        if (pairRes.ok) {
          const pairJson = await pairRes.json();
          pairingCode = pairJson.code || null;
        }
      } catch {
        // Pairing code can still be generated inside the Family Dashboard.
      }

      const result: CreatedProfileResult = {
        elderName: savedElderName,
        familyName: cleanFamilyName,
        familyPhone: cleanFamilyPhone,
        familyAddress: cleanFamilyAddress,
        relation,
        pairingCode,
      };
      setCreatedResult(result);
      setNoorState("idle");
    } catch (err) {
      setNoorState("idle");
      setErrorMsg(
        err instanceof Error
          ? err.message
          : "Network samasya aa gayi. Kripya dubara try karein.",
      );
    } finally {
      setSaving(false);
    }
  }

  const cleanPinDigits = familyPin.replace(/\D/g, "");
  const pinValid = cleanPinDigits.length >= 4 && cleanPinDigits.length <= 6;
  const companionMood = createdResult ? 5 : errorMsg ? 3 : 4;

  const extraHabits = selectedHabits.filter(
    (h) => !DEFAULT_HABITS.includes(h as (typeof DEFAULT_HABITS)[number]),
  );

  return (
    <div className="min-h-screen bg-[#EAE6DC] px-3 py-4 text-[#0B0B0D] sm:px-6 sm:py-8">
      <main className="mx-auto w-full max-w-xl rounded-[30px] border border-[#E5DEC9] bg-[#FAF6EE] px-4 py-5 shadow-[0_18px_46px_rgba(30,27,75,0.10)] sm:px-7 sm:py-6">
        {/* Warm Editorial Header */}
        <header className="flex flex-wrap items-center justify-between gap-3 border-b border-[#E6DFD1] pb-4">
          <SaathiBrandMark
            surface="light"
            size="sm"
            asHeading
            subtitle="प्यार और देखभाल · Family Setup"
          />
          <div className="flex items-center gap-2">
            {existingEldersCount > 0 && onCancelToSwitcher && (
              <button
                type="button"
                onClick={onCancelToSwitcher}
                className="rounded-xl border border-[#E2DACB] bg-white px-3 py-1.5 text-xs font-semibold text-zinc-700 transition hover:bg-stone-100 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#473DE0]"
              >
                ← Back
              </button>
            )}
            <button
              type="button"
              onClick={onSwitchToElderPairing}
              className="rounded-xl border border-[#D2CCF6] bg-[#EEECFC] px-3 py-1.5 text-xs font-bold text-[#473DE0] transition hover:bg-[#E1DCFA] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#473DE0]"
            >
              Elder Phone? Code →
            </button>
          </div>
        </header>

        {/* Sticky Vibrant Saathi Indigo Noor Guide Card */}
        <section
          aria-label="Noor assistant"
          className={`sticky top-2 z-20 mt-4 flex items-center gap-3.5 rounded-2xl bg-gradient-to-r from-[#473DE0] to-[#5B4EF5] px-3.5 py-3 text-white shadow-[0_10px_24px_rgba(71,61,224,0.22)] transition-all ${
            errorMsg ? "ring-2 ring-[#FEF08A]" : ""
          }`}
        >
          <div className="shrink-0 rounded-full border border-[#FEF08A]/75 bg-[#FFF9EE] p-1 shadow-xs">
            <SaathiCompanion
              mood={companionMood}
              state={noorState}
              elderName={elderName.trim() || "Saathi"}
              sizeClass="h-12 w-12"
              showBadge={false}
              onClick={() => {
                if (voiceOn) speakGuidance(guidanceText);
              }}
            />
          </div>
          <p className="min-w-0 flex-1 text-xs leading-relaxed text-indigo-50 sm:text-sm">
            <span className="font-bold text-[#FEF08A]">Noor: </span>
            {guidanceText}
          </p>
          <button
            type="button"
            onClick={handleToggleGuideVoice}
            aria-pressed={voiceOn}
            className={`inline-flex shrink-0 items-center gap-1.5 rounded-xl px-2.5 py-1.5 text-xs font-bold transition focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#FEF08A] ${
              voiceOn
                ? "bg-white text-[#473DE0] shadow-xs"
                : "bg-[#FEF08A] text-[#1E1B24] hover:bg-[#FDE047]"
            }`}
          >
            {voiceOn ? <IconVolume muted={false} /> : <IconVolume muted />}
            <span>{voiceOn ? "Voice" : "Guide"}</span>
          </button>
        </section>

        {createdResult ? (
          /* Post-Create Confirmation & Instant Pairing Code */
          <section className="mt-4 space-y-4">
            <div className="rounded-2xl border border-emerald-200 bg-white p-4 shadow-2xs">
              <p className="inline-flex rounded-md bg-emerald-50 px-2 py-0.5 text-xs font-bold text-emerald-800">
                Profile created &amp; protected ✓
              </p>
              <h2 className="mt-2 font-serif text-xl font-medium text-[#0B0B0D]">
                {createdResult.familyName} ({createdResult.relation}) → {createdResult.elderName}
              </h2>
              <p className="mt-1 text-xs text-stone-600">
                Saved {createdResult.familyPhone}
                {createdResult.familyAddress ? ` · ${createdResult.familyAddress}` : ""} · Family Access PIN is active.
              </p>
            </div>

            {createdResult.pairingCode && (
              <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-[#DCD8F2] bg-[#F5F3FF] p-4">
                <div>
                  <p className="text-xs font-bold text-[#473DE0]">
                    Elder Phone 6-Digit Pairing Code
                  </p>
                  <p className="mt-0.5 text-xs text-stone-600">
                    Open Saathi on {createdResult.elderName}&apos;s phone, tap &ldquo;Elder Phone? Code →&rdquo;, and enter this once.
                  </p>
                </div>
                <div className="flex items-center gap-2">
                  <span className="rounded-xl border border-[#DAD6FB] bg-white px-3.5 py-2 font-mono text-lg font-bold tracking-[0.18em] text-[#0B0B0D]">
                    {formatCodeDisplay(createdResult.pairingCode)}
                  </span>
                  <button
                    type="button"
                    onClick={handleCopyPairingCode}
                    className="inline-flex h-10 items-center gap-1 rounded-xl border border-[#DAD6FB] bg-white px-3 text-xs font-semibold text-[#473DE0] hover:bg-[#EEECFC] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#473DE0]"
                  >
                    {copiedCode ? <IconCopy done /> : <IconCopy done={false} />}
                    <span>{copiedCode ? "Copied" : "Copy"}</span>
                  </button>
                </div>
              </div>
            )}

            <button
              type="button"
              onClick={() => onProfileCreated(createdResult)}
              className="h-12 w-full rounded-2xl bg-[#473DE0] text-sm font-bold text-white shadow-[0_8px_20px_rgba(71,61,224,0.25)] transition hover:bg-[#3A30C9] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#473DE0]"
            >
              Open {createdResult.elderName}&apos;s Family Dashboard →
            </button>
          </section>
        ) : (
          /* Single-Scroll Theme 2 Color-Tinted Cards */
          <form onSubmit={handleSubmit} noValidate className="mt-4 space-y-3.5">
            {/* 01 · Your details (Crisp White Card) */}
            <section className="space-y-3 rounded-2xl border border-[#E5DECB] bg-white p-4">
              <div className="flex items-baseline justify-between gap-2">
                <h2 className="flex items-center gap-2 text-sm font-bold text-[#0B0B0D]">
                  <span className="rounded-md bg-[#EEECFC] px-2 py-0.5 font-mono text-xs font-bold text-[#473DE0]">01</span>
                  Your details
                </h2>
                <span className="text-xs text-stone-500">Family caregiver</span>
              </div>

              <div className="grid grid-cols-1 gap-3.5 sm:grid-cols-2">
                <div
                  className={`border-b-2 pb-1.5 transition-colors ${
                    focusedField === "familyName"
                      ? "border-[#473DE0]"
                      : "border-[#E4E4E7]"
                  }`}
                >
                  <label
                    htmlFor="nb-family-name"
                    className="block text-xs font-semibold text-zinc-600"
                  >
                    Full name
                  </label>
                  <input
                    id="nb-family-name"
                    type="text"
                    required
                    value={familyName}
                    onFocus={() => setFocusedField("familyName")}
                    onChange={(e) => {
                      setFamilyName(e.target.value);
                      if (errorMsg) setErrorMsg(null);
                    }}
                    placeholder="e.g. Swarit Agrawal"
                    // 21st-review-disable-next-line focus-outline-none -- parent wrapper renders high-contrast #473DE0 bottom border & tint on focus-within
                    className="mt-1 w-full rounded-t-md bg-transparent px-0.5 text-sm font-medium text-[#141416] placeholder:font-normal placeholder:text-zinc-400 focus:bg-[#F8F7FC]/60 focus:outline-none"
                  />
                </div>

                <div
                  className={`border-b-2 pb-1.5 transition-colors ${
                    focusedField === "familyPhone"
                      ? "border-[#473DE0]"
                      : "border-[#E4E4E7]"
                  }`}
                >
                  <label
                    htmlFor="nb-family-phone"
                    className="block text-xs font-semibold text-zinc-600"
                  >
                    Phone number
                  </label>
                  <input
                    id="nb-family-phone"
                    type="tel"
                    required
                    value={familyPhone}
                    onFocus={() => setFocusedField("familyPhone")}
                    onChange={(e) => {
                      setFamilyPhone(e.target.value);
                      if (errorMsg) setErrorMsg(null);
                    }}
                    placeholder="e.g. +91 98765 43210"
                    // 21st-review-disable-next-line focus-outline-none -- parent wrapper renders high-contrast #473DE0 bottom border & tint on focus-within
                    className="mt-1 w-full rounded-t-md bg-transparent px-0.5 text-sm font-medium text-[#141416] placeholder:font-normal placeholder:text-zinc-400 focus:bg-[#F8F7FC]/60 focus:outline-none"
                  />
                </div>
              </div>

              <div
                className={`border-b-2 pb-1.5 transition-colors ${
                  focusedField === "familyAddress"
                    ? "border-[#473DE0]"
                    : "border-[#E4E4E7]"
                }`}
              >
                <label
                  htmlFor="nb-family-address"
                  className="block text-xs font-semibold text-zinc-600"
                >
                  Address <span className="font-normal text-zinc-400">(optional)</span>
                </label>
                <input
                  id="nb-family-address"
                  type="text"
                  value={familyAddress}
                  onFocus={() => setFocusedField("familyAddress")}
                  onChange={(e) => setFamilyAddress(e.target.value)}
                  placeholder="City or home address — skip if you prefer"
                  // 21st-review-disable-next-line focus-outline-none -- parent wrapper renders high-contrast #473DE0 bottom border & tint on focus-within
                  className="mt-1 w-full rounded-t-md bg-transparent px-0.5 text-sm font-medium text-[#141416] placeholder:font-normal placeholder:text-zinc-400 focus:bg-[#F8F7FC]/60 focus:outline-none"
                />
              </div>
            </section>

            {/* 02 · Add elderly profile (Warm Marigold Card) */}
            <section className="space-y-3 rounded-2xl border border-[#F5DEB3] bg-[#FFF9EC] p-4">
              <div className="flex items-baseline justify-between gap-2">
                <h2 className="flex items-center gap-2 text-sm font-bold text-[#0B0B0D]">
                  <span className="rounded-md bg-[#FEF3C7] px-2 py-0.5 font-mono text-xs font-bold text-[#B45309]">02</span>
                  Add elderly profile
                </h2>
                <span className="text-xs text-amber-900/75">Who Noor talks to</span>
              </div>

              <div className="grid grid-cols-1 gap-3.5 sm:grid-cols-2">
                <div
                  className={`border-b-2 pb-1.5 transition-colors ${
                    focusedField === "elderName"
                      ? "border-[#473DE0]"
                      : "border-[#E4E4E7]"
                  }`}
                >
                  <label
                    htmlFor="nb-elder-name"
                    className="block text-xs font-semibold text-zinc-600"
                  >
                    Elder&apos;s name
                  </label>
                  <input
                    id="nb-elder-name"
                    type="text"
                    required
                    value={elderName}
                    onFocus={() => setFocusedField("elderName")}
                    onChange={(e) => {
                      setElderName(e.target.value);
                      if (errorMsg) setErrorMsg(null);
                    }}
                    placeholder="e.g. Mummy, Papa, Dadi"
                    // 21st-review-disable-next-line focus-outline-none -- parent wrapper renders high-contrast #473DE0 bottom border & tint on focus-within
                    className="mt-1 w-full rounded-t-md bg-transparent px-0.5 text-sm font-medium text-[#141416] placeholder:font-normal placeholder:text-zinc-400 focus:bg-[#F8F7FC]/60 focus:outline-none"
                  />
                </div>

                <div
                  className={`border-b-2 pb-1.5 transition-colors ${
                    focusedField === "relation"
                      ? "border-[#473DE0]"
                      : "border-[#E4E4E7]"
                  }`}
                >
                  <label
                    htmlFor="nb-relation"
                    className="block text-xs font-semibold text-zinc-600"
                  >
                    Your relation
                  </label>
                  <select
                    id="nb-relation"
                    value={relation}
                    onFocus={() => setFocusedField("relation")}
                    onChange={(e) => setRelation(e.target.value)}
                    // 21st-review-disable-next-line focus-outline-none -- parent wrapper renders high-contrast #473DE0 bottom border & tint on focus-within
                    className="mt-1 w-full rounded-t-md bg-transparent text-sm font-medium text-[#141416] focus:bg-[#F8F7FC]/60 focus:outline-none"
                  >
                    {RELATION_OPTIONS.map((opt) => (
                      <option key={opt} value={opt}>
                        {opt}
                      </option>
                    ))}
                  </select>
                </div>
              </div>

              <div className="grid grid-cols-2 gap-3.5">
                <div
                  className={`border-b-2 pb-1.5 transition-colors ${
                    focusedField === "language"
                      ? "border-[#473DE0]"
                      : "border-[#E4E4E7]"
                  }`}
                >
                  <label
                    htmlFor="nb-language"
                    className="block text-xs font-semibold text-zinc-600"
                  >
                    Language
                  </label>
                  <select
                    id="nb-language"
                    value={language}
                    onFocus={() => setFocusedField("language")}
                    onChange={(e) => setLanguage(e.target.value)}
                    // 21st-review-disable-next-line focus-outline-none -- parent wrapper renders high-contrast #473DE0 bottom border & tint on focus-within
                    className="mt-1 w-full rounded-t-md bg-transparent text-sm font-medium text-[#141416] focus:bg-[#F8F7FC]/60 focus:outline-none"
                  >
                    {LANGUAGE_OPTIONS.map((lang) => (
                      <option key={lang} value={lang}>
                        {lang}
                      </option>
                    ))}
                  </select>
                </div>

                <div
                  className={`border-b-2 pb-1.5 transition-colors ${
                    focusedField === "callTime"
                      ? "border-[#473DE0]"
                      : "border-[#E4E4E7]"
                  }`}
                >
                  <label
                    htmlFor="nb-call-time"
                    className="block text-xs font-semibold text-zinc-600"
                  >
                    Daily check-in
                  </label>
                  <input
                    id="nb-call-time"
                    type="time"
                    value={callTime}
                    onFocus={() => setFocusedField("callTime")}
                    onChange={(e) => setCallTime(e.target.value)}
                    // 21st-review-disable-next-line focus-outline-none -- parent wrapper renders high-contrast #473DE0 bottom border & tint on focus-within
                    className="mt-1 w-full rounded-t-md bg-transparent text-sm font-medium text-[#141416] focus:bg-[#F8F7FC]/60 focus:outline-none"
                  />
                </div>
              </div>

              <div>
                <span className="block text-xs font-semibold text-zinc-600">
                  Daily reminders <span className="font-normal text-zinc-400">(tap to pick)</span>
                </span>
                <div
                  className="mt-2 flex flex-wrap items-center gap-2"
                  onFocus={() => setFocusedField("reminders")}
                >
                  {[...DEFAULT_HABITS, ...extraHabits].map((habit, idx) => {
                    const active = selectedHabits.includes(habit);
                    const activeStyle =
                      idx % 2 === 1
                        ? "border-[#F59E0B] bg-[#FEF08A] text-[#78350F]"
                        : "border-[#473DE0] bg-[#473DE0] text-white";
                    return (
                      <button
                        key={habit}
                        type="button"
                        onClick={() => {
                          setFocusedField("reminders");
                          handleToggleHabit(habit);
                        }}
                        className={`rounded-lg border px-3 py-1.5 text-xs font-semibold transition focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#473DE0] ${
                          active
                            ? activeStyle
                            : "border-[#E5DEC9] bg-white text-zinc-700 hover:bg-amber-50"
                        }`}
                      >
                        {habit}
                      </button>
                    );
                  })}
                  {showCustomInput ? (
                    <div className="inline-flex items-center gap-1.5">
                      <input
                        type="text"
                        value={customHabitInput}
                        onChange={(e) => setCustomHabitInput(e.target.value)}
                        onKeyDown={(e) => {
                          if (e.key === "Enter") {
                            e.preventDefault();
                            handleAddCustomHabit();
                          }
                        }}
                        placeholder="e.g. Thyroid pill"
                        className="h-8 w-32 rounded-lg border border-[#473DE0] bg-white px-2.5 text-xs text-[#141416] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#473DE0]"
                      />
                      <button
                        type="button"
                        onClick={handleAddCustomHabit}
                        className="h-8 rounded-lg bg-[#473DE0] px-2.5 text-xs font-semibold text-white"
                      >
                        Add
                      </button>
                    </div>
                  ) : (
                    <button
                      type="button"
                      onClick={() => {
                        setFocusedField("reminders");
                        setShowCustomInput(true);
                      }}
                      className="inline-flex items-center gap-1 rounded-lg border border-dashed border-zinc-300 bg-white px-3 py-1.5 text-xs font-semibold text-zinc-600 hover:bg-zinc-50 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#473DE0]"
                    >
                      <IconPlus />
                      Custom
                    </button>
                  )}
                </div>
              </div>

              <div
                className={`border-b-2 pb-1.5 transition-colors ${
                  focusedField === "elderPhone"
                    ? "border-[#473DE0]"
                    : "border-[#E4E4E7]"
                }`}
              >
                <label
                  htmlFor="nb-elder-phone"
                  className="block text-xs font-semibold text-zinc-600"
                >
                  Elder&apos;s phone <span className="font-normal text-zinc-400">(optional)</span>
                </label>
                <input
                  id="nb-elder-phone"
                  type="tel"
                  value={elderPhone}
                  onFocus={() => setFocusedField("elderPhone")}
                  onChange={(e) => setElderPhone(e.target.value)}
                  placeholder="Optional — for reference"
                  // 21st-review-disable-next-line focus-outline-none -- parent wrapper renders high-contrast #473DE0 bottom border & tint on focus-within
                  className="mt-1 w-full rounded-t-md bg-transparent px-0.5 text-sm font-medium text-[#141416] placeholder:font-normal placeholder:text-zinc-400 focus:bg-[#F8F7FC]/60 focus:outline-none"
                />
              </div>
            </section>

            {/* 03 · Family Access PIN (Soft Lavender Card) */}
            <section className="space-y-2.5 rounded-2xl border border-[#DCD8F2] bg-[#F5F3FF] p-4">
              <div className="flex items-baseline justify-between gap-2">
                <h2 className="flex items-center gap-2 text-sm font-bold text-[#0B0B0D]">
                  <span className="rounded-md bg-emerald-100 px-2 py-0.5 font-mono text-xs font-bold text-emerald-800">03</span>
                  Family Access PIN
                </h2>
                <span className="text-xs text-indigo-900/75">Keeps insights private</span>
              </div>

              <div
                className={`flex items-center justify-between gap-3 rounded-xl border bg-white px-3.5 py-2.5 transition-colors ${
                  focusedField === "pin" ? "border-[#473DE0]" : "border-[#DCD8F2]"
                }`}
              >
                <input
                  id="nb-family-pin"
                  aria-label="4 to 6 digit Family Access PIN"
                  type={showPin ? "text" : "password"}
                  inputMode="numeric"
                  maxLength={6}
                  value={familyPin}
                  onFocus={() => setFocusedField("pin")}
                  onChange={(e) => {
                    setFamilyPin(e.target.value.replace(/\D/g, "").slice(0, 6));
                    if (errorMsg) setErrorMsg(null);
                  }}
                  placeholder="Enter 4–6 digit PIN"
                  // 21st-review-disable-next-line focus-outline-none -- parent rounded card highlights border-[#473DE0] on focus
                  className="min-w-0 flex-1 bg-transparent font-mono text-base font-semibold tracking-[0.22em] text-[#141416] placeholder:font-sans placeholder:text-xs placeholder:font-normal placeholder:tracking-normal placeholder:text-zinc-400 focus:outline-none"
                />
                <button
                  type="button"
                  onClick={() => setShowPin((prev) => !prev)}
                  aria-label={showPin ? "Hide PIN" : "Show PIN"}
                  className="text-zinc-500 hover:text-zinc-800 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#473DE0]"
                >
                  {showPin ? <IconEye off /> : <IconEye off={false} />}
                </button>
                <span
                  className={`shrink-0 rounded-md px-2.5 py-1 text-xs font-semibold ${
                    pinValid
                      ? "bg-emerald-50 text-emerald-700"
                      : "bg-zinc-100 text-zinc-500"
                  }`}
                >
                  {pinValid ? `${cleanPinDigits.length} digits ready ✓` : "4–6 digits"}
                </span>
              </div>
            </section>

            <div className="space-y-2 pt-1">
              <button
                type="submit"
                disabled={saving}
                className="h-12 w-full rounded-2xl bg-[#473DE0] text-sm font-bold text-white shadow-[0_8px_20px_rgba(71,61,224,0.25)] transition hover:bg-[#3A30C9] disabled:opacity-60 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#473DE0]"
              >
                {saving ? "Creating Profile..." : "Create Family & Elder Profile →"}
              </button>
              <p className="text-center text-xs text-stone-500">
                Next step gives you the instant 6-digit Elder Phone pairing code
              </p>
            </div>
          </form>
        )}
      </main>
    </div>
  );
}
