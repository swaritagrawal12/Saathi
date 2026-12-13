"use client";

import { useRouter } from "next/navigation";
import { useEffect, useMemo, useState } from "react";
import { FamilyPinModal } from "../components/FamilyPinModal";
import {
  CreatedProfileResult,
  QuietNotebookOnboarding,
} from "../components/QuietNotebookOnboarding";
import { SaathiBrandMark } from "../components/SaathiBrandMark";
import { SaathiCompanion } from "../components/SaathiCompanion";

type RoleMode = "elder" | "family";

type ElderOption = {
  id?: string;
  name: string;
  preferred_language?: string;
  medicines?: string[];
};

type LiveDashboardSummary = {
  latest_mood?: number | null;
  open_needs_count?: number;
  active_followups_count?: number;
};

const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";
const STORAGE_ROLE_KEY = "saathi_device_role";
const STORAGE_ELDER_KEY = "saathi_device_elder";
const STORAGE_DEVICE_TOKEN_KEY = "saathi_device_token";
const STORAGE_PAIRED_LABEL_KEY = "saathi_paired_label";
const STORAGE_FAMILY_PROFILE_KEY = "saathi_family_profile";

function getTimeTheme(hour: number | null) {
  if (hour === null) {
    return {
      badge: "Namaste",
      kicker: "NAMASTE · MAIN NOOR HOON",
      gradient: "from-[#473DE0] via-[#5B4EF5] to-[#7C3AED]",
    };
  }
  if (hour < 12) {
    return {
      badge: "Suprabhat · Morning",
      kicker: "SUPRABHAT · MAIN NOOR HOON",
      gradient: "from-[#473DE0] via-[#6D5DFC] to-[#D97706]",
    };
  }
  if (hour < 17) {
    return {
      badge: "Namaste · Afternoon",
      kicker: "NAMASTE · MAIN NOOR HOON",
      gradient: "from-[#4338CA] via-[#5B4EF5] to-[#0284C7]",
    };
  }
  return {
    badge: "Shubh Sandhya · Evening",
    kicker: "SHUBH SANDHYA · MAIN NOOR HOON",
    gradient: "from-[#312E81] via-[#473DE0] to-[#7C3AED]",
  };
}

function buildTargetHref(role: RoleMode, elder: string): string {
  if (role === "elder") {
    return elder ? `/elder?elder=${encodeURIComponent(elder)}` : "/elder";
  }
  return elder ? `/dashboard?elder=${encodeURIComponent(elder)}` : "/dashboard?setup=1";
}

export default function RoleLandingPage() {
  const router = useRouter();
  const [ready, setReady] = useState(false);
  const [role, setRole] = useState<RoleMode>("elder");
  const [elders, setElders] = useState<ElderOption[]>([]);
  const [eldersLoaded, setEldersLoaded] = useState(false);
  const [selectedElder, setSelectedElder] = useState("");
  const [pinDevice, setPinDevice] = useState(true);
  const [clientHour, setClientHour] = useState<number | null>(null);
  const [liveStatus, setLiveStatus] = useState<LiveDashboardSummary | null>(null);
  const [pairCodeInput, setPairCodeInput] = useState("");
  const [pairingBusy, setPairingBusy] = useState(false);
  const [pairingError, setPairingError] = useState<string | null>(null);
  const [pairedTokenPresent, setPairedTokenPresent] = useState(false);
  const [wasElderPinned, setWasElderPinned] = useState(false);
  const [showFamilyPinGate, setShowFamilyPinGate] = useState(false);
  const [notebookMode, setNotebookMode] = useState<"auto" | "force" | "off">("auto");

  useEffect(() => {
    let active = true;
    queueMicrotask(() => {
      if (!active) return;
      const params = new URLSearchParams(window.location.search);
      const forceSwitch = params.get("switch") === "1";
      const forceSetup = params.get("setup") === "1";
      const queryElder = params.get("elder");
      const savedRole = window.localStorage.getItem(STORAGE_ROLE_KEY);
      const savedElder = window.localStorage.getItem(STORAGE_ELDER_KEY);
      const savedToken = window.localStorage.getItem(STORAGE_DEVICE_TOKEN_KEY);
      const hasToken = Boolean(savedToken);
      setPairedTokenPresent(hasToken);
      setWasElderPinned(savedRole === "elder");

      if (forceSetup) {
        setNotebookMode("force");
      } else {
        if (!forceSwitch && savedRole === "family") {
          const targetElder = queryElder || savedElder || "";
          router.replace(buildTargetHref("family", targetElder));
          return;
        }

        if (!forceSwitch && hasToken) {
          const targetElder = queryElder || savedElder || "";
          router.replace(buildTargetHref("elder", targetElder));
          return;
        }
      }

      setClientHour(new Date().getHours());
      if (savedRole === "elder" || savedRole === "family") {
        setRole(savedRole);
      }
      if (queryElder) {
        setSelectedElder(queryElder);
      } else if (savedElder) {
        setSelectedElder(savedElder);
      }
      setReady(true);
    });
    return () => {
      active = false;
    };
  }, [router]);

  useEffect(() => {
    let cancelled = false;
    async function loadElders() {
      try {
        const res = await fetch(`${API_URL}/dashboard/elders`);
        if (!res.ok) return;
        const list = (await res.json()) as ElderOption[];
        if (!cancelled && Array.isArray(list)) {
          setElders(list);
          if (list.length === 0 && typeof window !== "undefined") {
            window.localStorage.removeItem(STORAGE_ELDER_KEY);
            window.localStorage.removeItem(STORAGE_DEVICE_TOKEN_KEY);
            window.localStorage.removeItem(STORAGE_PAIRED_LABEL_KEY);
            setPairedTokenPresent(false);
            setWasElderPinned(false);
          }
          setSelectedElder((prev) =>
            list.length === 0
              ? ""
              : list.some((item) => item.name.toLowerCase() === prev.toLowerCase())
                ? prev
                : list[0].name,
          );
        }
      } catch {
        // Offline fallback leaves empty list until retry
      } finally {
        if (!cancelled) {
          setEldersLoaded(true);
        }
      }
    }
    loadElders();
    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => {
    if (!selectedElder || (role === "elder" && !pairedTokenPresent)) {
      return;
    }
    let cancelled = false;
    async function loadElderPulse() {
      try {
        const res = await fetch(
          `${API_URL}/dashboard?elder_name=${encodeURIComponent(selectedElder)}&limit=5`,
        );
        if (!res.ok) return;
        const payload = await res.json();
        if (cancelled) return;
        const latestMood =
          Array.isArray(payload.recent_calls) && payload.recent_calls[0]?.mood != null
            ? Number(payload.recent_calls[0].mood)
            : null;
        const openNeeds = Array.isArray(payload.open_needs)
          ? payload.open_needs.length
          : 0;
        const followups = Array.isArray(payload.active_followups)
          ? payload.active_followups.length
          : 0;
        setLiveStatus({
          latest_mood: latestMood,
          open_needs_count: openNeeds,
          active_followups_count: followups,
        });
      } catch {
        // Keep silent fallback status if backend is unavailable.
      }
    }
    loadElderPulse();
    return () => {
      cancelled = true;
    };
  }, [selectedElder, role, pairedTokenPresent]);

  const timeTheme = useMemo(() => getTimeTheme(clientHour), [clientHour]);
  const activeElderProfile = useMemo(
    () =>
      elders.find(
        (item) => item.name.toLowerCase() === selectedElder.toLowerCase(),
      ) ?? elders[0],
    [elders, selectedElder],
  );

  function completeEnterSaathi() {
    if (typeof window !== "undefined") {
      if (role === "family") {
        // Switching to Family mode clears any elder device token so this phone never rings.
        window.localStorage.removeItem(STORAGE_DEVICE_TOKEN_KEY);
        window.localStorage.removeItem(STORAGE_PAIRED_LABEL_KEY);
        setPairedTokenPresent(false);
      }
      if (pinDevice) {
        window.localStorage.setItem(STORAGE_ROLE_KEY, role);
        window.localStorage.setItem(STORAGE_ELDER_KEY, selectedElder);
      } else {
        window.localStorage.removeItem(STORAGE_ROLE_KEY);
      }
    }
    router.push(buildTargetHref(role, selectedElder));
  }

  function handleEnterSaathi() {
    if (role === "family" && elders.length > 0 && selectedElder && (pairedTokenPresent || wasElderPinned)) {
      setShowFamilyPinGate(true);
      return;
    }
    completeEnterSaathi();
  }

  async function handlePairWithCode() {
    const digits = pairCodeInput.replace(/\D/g, "");
    if (digits.length !== 6) {
      setPairingError("Please enter the 6-digit pairing code from the Family Dashboard.");
      return;
    }
    setPairingBusy(true);
    setPairingError(null);
    try {
      const res = await fetch(`${API_URL}/pairing/claim`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          code: digits,
          device_role: "elder",
          device_label: "Elder Phone",
        }),
      });
      const body = await res.json();
      if (!res.ok) {
        throw new Error(body.detail || "Invalid or expired pairing code");
      }
      if (typeof window !== "undefined") {
        window.localStorage.setItem(STORAGE_DEVICE_TOKEN_KEY, body.device_token);
        window.localStorage.setItem(STORAGE_ROLE_KEY, "elder");
        window.localStorage.setItem(STORAGE_ELDER_KEY, body.elder_name);
        window.localStorage.setItem(STORAGE_PAIRED_LABEL_KEY, body.device_label || "Elder Phone");
      }
      router.push(buildTargetHref("elder", body.elder_name));
    } catch (err) {
      setPairingError(err instanceof Error ? err.message : "Could not pair phone");
    } finally {
      setPairingBusy(false);
    }
  }

  function handleProfileCreated(result: CreatedProfileResult) {
    if (typeof window !== "undefined") {
      window.localStorage.removeItem(STORAGE_DEVICE_TOKEN_KEY);
      window.localStorage.removeItem(STORAGE_PAIRED_LABEL_KEY);
      window.localStorage.setItem(STORAGE_ROLE_KEY, "family");
      window.localStorage.setItem(STORAGE_ELDER_KEY, result.elderName);
      window.localStorage.setItem(
        STORAGE_FAMILY_PROFILE_KEY,
        JSON.stringify({
          name: result.familyName,
          phone: result.familyPhone,
          address: result.familyAddress,
          relation: result.relation,
        }),
      );
    }
    router.push(buildTargetHref("family", result.elderName));
  }

  if (!ready) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-[#FAF6EF] px-4 text-center text-stone-700">
        <div className="space-y-3">
          <SaathiBrandMark surface="light" subtitle="Opening your Saathi space..." />
        </div>
      </div>
    );
  }

  const shouldShowQuietNotebook =
    notebookMode === "force" ||
    (notebookMode === "auto" &&
      (eldersLoaded
        ? elders.length === 0
        : !wasElderPinned && !pairedTokenPresent && !selectedElder));

  if (shouldShowQuietNotebook) {
    return (
      <QuietNotebookOnboarding
        apiUrl={API_URL}
        existingEldersCount={elders.length}
        onSwitchToElderPairing={() => {
          setNotebookMode("off");
          setRole("elder");
        }}
        onCancelToSwitcher={
          elders.length > 0 ? () => setNotebookMode("off") : undefined
        }
        onProfileCreated={handleProfileCreated}
      />
    );
  }

  const isElder = role === "elder";
  const medCount = activeElderProfile?.medicines?.length ?? 0;
  const moodLabel =
    liveStatus?.latest_mood != null ? `Mood ${liveStatus.latest_mood}/5` : "Ready";
  const statusDetail = isElder
    ? pairedTokenPresent
      ? `${selectedElder} · Connected · ${medCount > 0 ? `${medCount} daily med reminder(s)` : "Voice check-in ready"}`
      : "Enter 6-digit Family Pairing Code to connect this Elder phone"
    : selectedElder
      ? `${selectedElder} · ${moodLabel} · ${liveStatus?.open_needs_count ?? 0} open need(s)`
      : eldersLoaded
        ? "First-time setup · Create your first elder profile"
        : "Connecting to Saathi care space...";

  return (
    <div className="min-h-screen bg-[#EFE9DF] px-3 py-4 text-zinc-900 sm:px-6 sm:py-8">
      <main className="mx-auto max-w-4xl overflow-hidden rounded-[32px] border border-[#DFD7E8] bg-[#FAF6EF] shadow-[0_24px_65px_rgba(30,27,75,0.16)]">
        {/* Ambient Time-of-Day Electric Violet Hero with Interactive Noor */}
        <section
          className={`relative rounded-b-[30px] bg-gradient-to-br ${timeTheme.gradient} px-5 py-6 text-white transition-all duration-500 sm:px-8 sm:py-7`}
        >
          <div className="flex flex-wrap items-center justify-between gap-3">
            <SaathiBrandMark
              surface="violet"
              size="sm"
              subtitle="प्यार और देखभाल · Family Care"
            />
            <span className="rounded-full bg-white/15 px-3 py-1 text-[11px] font-semibold text-indigo-50 backdrop-blur-xs">
              {timeTheme.badge}
            </span>
          </div>

          <div className="mt-5 flex flex-col items-start gap-4 sm:flex-row sm:items-center sm:gap-6">
            <div className="relative flex shrink-0 items-center justify-center rounded-full border-2 border-[#FDE68A]/90 bg-[#FFF9EE] p-1.5 shadow-lg">
              <SaathiCompanion
                mood={isElder ? 5 : 4}
                state={isElder ? "speaking" : "idle"}
                elderName={selectedElder || "Saathi"}
                sizeClass="h-24 w-24"
                showBadge={false}
              />
            </div>

            <div className="min-w-0 flex-1">
              <p className="text-[11px] font-bold tracking-wider text-[#FDE68A]">
                {timeTheme.kicker}
              </p>
              <h1 className="mt-1 font-serif text-2xl leading-snug font-medium text-white sm:text-3xl">
                {isElder
                  ? pairedTokenPresent
                    ? `“Chaliye ${selectedElder}, aaj ki pyaari gupshup shuru karein?”`
                    : "“Namaste! Apna 6-digit family pairing code dalein.”"
                  : selectedElder
                    ? `“Swagat hai! ${selectedElder} ki daily wellness aur updates dekhein.”`
                    : "“Swagat hai! Apne parivar ki pehli elder profile banayein.”"}
              </h1>
              <div className="mt-3 inline-flex max-w-full items-center gap-2 rounded-2xl bg-white/15 px-3.5 py-2 text-xs text-indigo-50 backdrop-blur-xs">
                <span className="h-2 w-2 shrink-0 rounded-full bg-emerald-400" />
                <span className="truncate font-medium">{statusDetail}</span>
              </div>
            </div>
          </div>
        </section>

        {/* Role Setup Panel */}
        <section className="space-y-4 px-5 py-6 sm:px-8 sm:py-7">
          <p className="text-[11px] font-bold tracking-wider text-stone-500 uppercase">
            1 · Set who uses this phone
          </p>

          <div className="grid gap-3 sm:grid-cols-2">
            {/* Elder Phone Card */}
            <button
              type="button"
              onClick={() => setRole("elder")}
              className={`group rounded-2xl border-2 p-4 text-left transition-all duration-200 ${
                isElder
                  ? "border-amber-500 bg-[#FFF7E6] shadow-[0_10px_26px_rgba(245,158,11,0.18)] -translate-y-0.5"
                  : "border-[#E6DFD2] bg-white opacity-90 hover:border-amber-300 hover:bg-[#FFFDF9]"
              }`}
            >
              <div className="flex items-center justify-between">
                <span className="rounded-full bg-amber-100 px-2.5 py-0.5 text-[11px] font-bold text-amber-900">
                  बुज़ुर्ग · Elder
                </span>
                <span
                  className={`text-sm font-bold ${
                    isElder ? "text-amber-700" : "text-zinc-400"
                  }`}
                >
                  {isElder ? "●" : "○"}
                </span>
              </div>
              <p className="mt-2.5 font-serif text-xl font-medium text-zinc-900">
                Elder Phone
              </p>
              <p className="mt-1 text-xs leading-relaxed text-stone-600">
                Calm voice chat with Noor in Hindi/Hinglish, big mic button &amp; 112 safety.
              </p>
            </button>

            {/* Family Phone Card */}
            <button
              type="button"
              onClick={() => setRole("family")}
              className={`group rounded-2xl border-2 p-4 text-left transition-all duration-200 ${
                !isElder
                  ? "border-[#473DE0] bg-[#F5F3FF] shadow-[0_10px_26px_rgba(71,61,224,0.16)] -translate-y-0.5"
                  : "border-[#E6DFD2] bg-white opacity-90 hover:border-indigo-300 hover:bg-[#FFFDF9]"
              }`}
            >
              <div className="flex items-center justify-between">
                <span className="rounded-full bg-violet-100 px-2.5 py-0.5 text-[11px] font-bold text-[#473DE0]">
                  परिवार · Family
                </span>
                <span
                  className={`text-sm font-bold ${
                    !isElder ? "text-[#473DE0]" : "text-zinc-400"
                  }`}
                >
                  {!isElder ? "●" : "○"}
                </span>
              </div>
              <p className="mt-2.5 font-serif text-xl font-medium text-zinc-900">
                Family Phone
              </p>
              <p className="mt-1 text-xs leading-relaxed text-stone-600">
                Mood trends, 14-day personal baseline, Noor reminders &amp; urgent alerts.
              </p>
            </button>
          </div>

          {/* Family Mode: Dynamic Elder Profile Selector OR First-Time Empty State */}
          {!isElder && (
            <div className="rounded-2xl border border-[#E6DFD2] bg-white p-4">
              {elders.length === 0 ? (
                <div>
                  <p className="text-xs font-bold text-stone-800">
                    Welcome to Saathi Family Care
                  </p>
                  <p className="mt-1 text-xs text-stone-600">
                    {eldersLoaded
                      ? "No elder profiles exist yet. Create your loved one's profile and 4–6 digit Family PIN to get started."
                      : "Loading family profiles..."}
                  </p>
                </div>
              ) : (
                <>
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="text-xs font-bold text-stone-700">
                      Elder Profile
                    </span>
                    <div className="flex flex-wrap gap-2">
                      {elders.map((profile) => {
                        const active =
                          profile.name.toLowerCase() === selectedElder.toLowerCase();
                        return (
                          <button
                            key={profile.id ?? profile.name}
                            type="button"
                            onClick={() => setSelectedElder(profile.name)}
                            className={`rounded-full border px-3.5 py-1 text-xs font-semibold transition ${
                              active
                                ? "border-zinc-900 bg-zinc-900 text-white shadow-2xs"
                                : "border-[#D6CCBC] bg-[#FAF6EF] text-zinc-900 hover:bg-[#EFE7D8]"
                            }`}
                          >
                            {profile.name}
                          </button>
                        );
                      })}
                      <button
                        type="button"
                        onClick={() => setNotebookMode("force")}
                        className="rounded-full border border-dashed border-[#473DE0]/50 bg-[#F5F3FF] px-3 py-1 text-xs font-semibold text-[#473DE0] transition hover:bg-[#EAE6FF]"
                      >
                        + New Profile
                      </button>
                    </div>
                  </div>

                  <p className="mt-2.5 text-xs text-[#473DE0]">
                    {`Opens ${selectedElder}'s Family Care Dashboard with 14-day baseline, Noor studio & alerts.`}
                  </p>
                </>
              )}
            </div>
          )}

          {/* Elder Mode: Must connect via 6-Digit Pairing Code first (and stays connected) */}
          {isElder && (
            <div className="rounded-2xl border border-amber-200 bg-[#FFF9EC] p-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <p className="text-xs font-bold text-amber-950">
                    {pairedTokenPresent
                      ? `Connected to ${selectedElder}'s Profile`
                      : "Step 2 · Enter 6-Digit Family Pairing Code"}
                  </p>
                  <p className="text-[11px] text-amber-900/80">
                    {pairedTokenPresent
                      ? "This phone stays linked to this elder profile automatically on every launch."
                      : "Ask your family member for the 6-digit code from their Family Dashboard. Once connected, it stays connected."}
                  </p>
                </div>
                {pairedTokenPresent && (
                  <span className="rounded-full bg-emerald-100 px-2.5 py-0.5 text-[11px] font-bold text-emerald-800">
                    ✓ Connected
                  </span>
                )}
              </div>

              <div className="mt-3 flex flex-col gap-2 sm:flex-row">
                <input
                  type="text"
                  inputMode="numeric"
                  maxLength={7}
                  value={pairCodeInput}
                  onChange={(e) => {
                    setPairCodeInput(e.target.value);
                    if (pairingError) setPairingError(null);
                  }}
                  placeholder={
                    pairedTokenPresent
                      ? "Switch elder? Enter new 6-digit code"
                      : "Enter 6-digit code (e.g. 482910)"
                  }
                  className="flex-1 rounded-xl border border-amber-300 bg-white px-3.5 py-2.5 text-center font-mono text-base font-bold tracking-[0.22em] text-zinc-900 placeholder:font-sans placeholder:text-xs placeholder:font-normal placeholder:tracking-normal placeholder:text-stone-400 focus:border-amber-500 focus:outline-none"
                />
                <button
                  type="button"
                  disabled={pairingBusy || pairCodeInput.replace(/\D/g, "").length !== 6}
                  onClick={() => void handlePairWithCode()}
                  className="rounded-xl bg-amber-600 px-4 py-2.5 text-xs font-bold text-white transition hover:bg-amber-700 disabled:opacity-50"
                >
                  {pairingBusy ? "Connecting..." : "Connect & Stay Linked →"}
                </button>
              </div>
              {pairingError && (
                <p className="mt-2 text-xs font-medium text-rose-700">{pairingError}</p>
              )}
              {elders.length === 0 && (
                <button
                  type="button"
                  onClick={() => setNotebookMode("force")}
                  className="mt-3 text-xs font-semibold text-amber-900 underline underline-offset-4 hover:text-amber-700"
                >
                  ← Setting up for the first time? Create Family &amp; Elder Profile instead
                </button>
              )}
            </div>
          )}

          {/* Pin Role to Device Toggle (for Family Mode or already-paired Elder Mode) */}
          {(!isElder || pairedTokenPresent) && (
            <>
              <button
                type="button"
                onClick={() => setPinDevice((prev) => !prev)}
                className="flex w-full items-center justify-between rounded-2xl border border-[#E6DFD2] bg-white px-4 py-3 text-left transition hover:bg-[#FFFDF9]"
              >
                <div>
                  <p className="text-sm font-semibold text-zinc-900">
                    Pin role to this device
                  </p>
                  <p className="text-xs text-stone-500">
                    {pinDevice
                      ? `Auto-opens ${isElder ? "Elder Mode" : "Family Dashboard"} on next launch`
                      : "Ask Elder vs Family each time"}
                  </p>
                </div>
                <span
                  className={`inline-flex h-6 w-11 shrink-0 items-center rounded-full p-0.5 transition ${
                    pinDevice ? "justify-end bg-[#473DE0]" : "justify-start bg-zinc-300"
                  }`}
                >
                  <span className="h-5 w-5 rounded-full bg-white shadow-xs" />
                </span>
              </button>

              {/* Primary Launch CTA */}
              <button
                type="button"
                onClick={handleEnterSaathi}
                className={`w-full rounded-full px-6 py-3.5 text-sm font-semibold text-white shadow-md transition active:scale-[0.99] ${
                  isElder
                    ? "bg-zinc-900 hover:bg-zinc-800"
                    : "bg-[#473DE0] hover:bg-[#3B32C4]"
                }`}
              >
                {isElder
                  ? `Open Noor for ${selectedElder} · बातचीत शुरू करें →`
                  : pairedTokenPresent || wasElderPinned
                    ? `🔒 Unlock Family Dashboard for ${selectedElder || "Family"} →`
                    : selectedElder
                      ? `Open Family Dashboard for ${selectedElder} →`
                      : "Set Up First Elder Profile →"}
              </button>
            </>
          )}
        </section>
      </main>

      {showFamilyPinGate && (
        <FamilyPinModal
          elderName={selectedElder}
          title="Enter Family Access PIN"
          subtitle={`This device was set up for ${selectedElder}. Enter the Family PIN to switch into Family Dashboard & Insights.`}
          confirmLabel="Switch to Family →"
          onVerified={() => {
            setShowFamilyPinGate(false);
            completeEnterSaathi();
          }}
          onCancel={() => setShowFamilyPinGate(false)}
        />
      )}
    </div>
  );
}
