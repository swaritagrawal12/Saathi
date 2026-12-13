"use client";

import Link from "next/link";
import { ChangeEvent, FormEvent, useEffect, useMemo, useRef, useState } from "react";
import { NoorMoodEmoji, SaathiCompanion } from "../../components/SaathiCompanion";
import { SaathiBrandMark } from "../../components/SaathiBrandMark";

const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

type DailyActivity = {
  activity: string;
  status: "completed" | "partial" | "skipped";
  time_hint: string | null;
  quote: string | null;
};

type ElderNeed = {
  item: string;
  category: "medicine" | "repair" | "food_stock" | "other";
  urgency: "normal" | "urgent";
  quote: string | null;
};

type DashboardNeed = ElderNeed & {
  id: string;
  call_id: string | null;
  status: "open" | "fulfilled";
  created_at: string;
  updated_at: string;
};

type ReminderCategory = "medicine" | "walk" | "meal" | "appointment" | "routine";

type DashboardReminder = {
  id: string;
  instruction: string;
  category: ReminderCategory;
  remind_at: string | null;
  recurrence: "once" | "daily";
  status: "scheduled" | "completed" | "cancelled";
  created_at: string;
  updated_at: string;
};

type ElderInfo = {
  id: string;
  name: string;
  preferred_language: string;
  call_time: string;
  medicines: string[];
  interests: string[];
  family_contacts: Record<string, unknown>[];
  avatar_url: string | null;
  phone: string | null;
  consent_date?: string | null;
  has_family_pin?: boolean;
};

type DashboardCall = {
  id: string;
  started_at: string;
  duration_seconds: number | null;
  summary: string | null;
  status: string;
  mood: number | null;
  mood_reason: string | null;
  sleep: string | null;
  meals: string | null;
  meds_taken: string | null;
  pain_sites: string[];
  confusion_markers: string[];
  red_flags: string[];
  daily_activities: DailyActivity[];
  elder_needs: ElderNeed[];
  evidence_quotes: Record<string, string>;
  confidence: number | null;
};

type DashboardMemory = {
  id: string;
  fact: string;
  type: string;
  status: string;
  first_seen: string;
  last_confirmed: string;
};

type DashboardAlert = {
  id: string;
  type: string;
  severity: string;
  message: string;
  evidence_call_ids?: string[];
  status: string;
  created_at: string;
};

type DashboardBaseline = {
  signal: string;
  label: string;
  avg_14d: number | null;
  spread: number | null;
  recent_avg: number | null;
  sample_count: number;
  status: "steady" | "improving" | "watch" | "insufficient_data";
  unit: string;
  note: string;
  updated_at?: string | null;
};

type DashboardData = {
  elder: ElderInfo | null;
  calls: DashboardCall[];
  memories: DashboardMemory[];
  alerts: DashboardAlert[];
  needs: DashboardNeed[];
  reminders: DashboardReminder[];
  baselines?: DashboardBaseline[];
};

type ScheduledCallJob = {
  id: string;
  elder_id: string;
  elder_name: string;
  schedule_date_ist: string;
  scheduled_for: string;
  kind: string;
  channel: string;
  status: string;
  attempt_count: number;
  reminder_instruction?: string | null;
  dispatched_at?: string | null;
  completed_at?: string | null;
};

type SchedulerSnapshot = {
  scheduler_enabled: boolean;
  channel_mode: string;
  poll_seconds: number;
  grace_minutes: number;
  jobs: ScheduledCallJob[];
};

type PairingCodeInfo = {
  id: string;
  elder_id: string;
  elder_name: string;
  code: string;
  status: string;
  expires_at: string;
};

type PairedDeviceInfo = {
  id: string;
  device_role: "elder" | "family";
  device_label: string;
  last_seen_at: string;
  created_at: string;
};

type ElderPairingStatus = {
  elder_id: string;
  elder_name: string;
  active_code: PairingCodeInfo | null;
  linked_elder_devices: PairedDeviceInfo[];
  linked_family_devices: PairedDeviceInfo[];
};

type ActivityRollupItem = DailyActivity & {
  callTime: string;
};

const MOOD_META: Record<
  number,
  {
    label: string;
    accentText: string;
    fallbackReason: string;
  }
> = {
  5: {
    label: "cheerful",
    accentText: "text-violet-700",
    fallbackReason: "High energy, warm tone, and positive conversation throughout the check-in.",
  },
  4: {
    label: "doing well",
    accentText: "text-violet-700",
    fallbackReason: "Calm, comfortable, and engaged warmly during the call.",
  },
  3: {
    label: "steady",
    accentText: "text-amber-700",
    fallbackReason: "Balanced overall with neither strong excitement nor clear distress.",
  },
  2: {
    label: "a bit low",
    accentText: "text-orange-700",
    fallbackReason: "Mentioned discomfort, fatigue, or quiet/low energy during the check-in.",
  },
  1: {
    label: "distressed",
    accentText: "text-rose-700",
    fallbackReason: "Expressed significant pain, worry, or emotional distress.",
  },
};

function extractApiError(body: unknown, fallback: string): string {
  if (!body || typeof body !== "object") return fallback;
  const detail = (body as { detail?: unknown }).detail;
  if (typeof detail === "string" && detail.trim()) return detail;
  if (Array.isArray(detail) && detail.length > 0) {
    const msgs = detail
      .map((item) =>
        item && typeof item === "object" && "msg" in item
          ? String((item as { msg: unknown }).msg)
          : String(item),
      )
      .filter(Boolean);
    if (msgs.length > 0) return msgs.join(", ");
  }
  return fallback;
}

const NEED_CATEGORY_META: Record<
  ElderNeed["category"],
  { label: string; icon: string; cardBg: string }
> = {
  medicine: { label: "Medicine", icon: "💊", cardBg: "bg-[#EAE6DC]" },
  repair: { label: "Repair", icon: "🔧", cardBg: "bg-[#F6F89A]" },
  food_stock: { label: "Food Stock", icon: "🛒", cardBg: "bg-[#EAE6DC]" },
  other: { label: "Other", icon: "📦", cardBg: "bg-slate-100" },
};

const REMINDER_CATEGORY_META: Record<
  ReminderCategory,
  { label: string; icon: string; chipClass: string }
> = {
  medicine: { label: "Medicine", icon: "💊", chipClass: "bg-sky-50 text-sky-700 border-sky-200" },
  walk: { label: "Walk", icon: "🚶", chipClass: "bg-emerald-50 text-emerald-700 border-emerald-200" },
  meal: { label: "Meal", icon: "🍽️", chipClass: "bg-amber-50 text-amber-700 border-amber-200" },
  appointment: { label: "Doctor", icon: "🩺", chipClass: "bg-violet-50 text-violet-700 border-violet-200" },
  routine: { label: "Routine", icon: "🔔", chipClass: "bg-slate-100 text-slate-700 border-slate-200" },
};

const QUICK_REMINDER_PRESETS: { label: string; category: ReminderCategory; text: string }[] = [
  {
    label: "💊 Evening Vitamin D",
    category: "medicine",
    text: "Remind her gently to take her Vitamin D tablet after meals.",
  },
  {
    label: "🚶 15-min Walk",
    category: "walk",
    text: "Encourage her to go for a gentle 15-minute evening walk if knees feel okay.",
  },
  {
    label: "💧 Drink Water",
    category: "meal",
    text: "Remind her to keep sipping warm water throughout the afternoon.",
  },
];

function formatDateTime(iso: string): string {
  const parsed = new Date(iso);
  if (Number.isNaN(parsed.getTime())) return iso;
  return parsed.toLocaleString(undefined, {
    month: "short",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
  });
}

function isSameLocalDay(aIso: string, now: Date): boolean {
  const d = new Date(aIso);
  if (Number.isNaN(d.getTime())) return false;
  return (
    d.getFullYear() === now.getFullYear() &&
    d.getMonth() === now.getMonth() &&
    d.getDate() === now.getDate()
  );
}

async function resizeImageToDataUrl(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onerror = () => reject(new Error("Failed to read selected image"));
    reader.onload = () => {
      const img = new Image();
      img.onerror = () => reject(new Error("Invalid image file"));
      img.onload = () => {
        const size = 256;
        const canvas = document.createElement("canvas");
        canvas.width = size;
        canvas.height = size;
        const ctx = canvas.getContext("2d");
        if (!ctx) {
          reject(new Error("Canvas unavailable"));
          return;
        }
        const scale = Math.max(size / img.width, size / img.height);
        const drawW = img.width * scale;
        const drawH = img.height * scale;
        const offsetX = (size - drawW) / 2;
        const offsetY = (size - drawH) / 2;
        ctx.drawImage(img, offsetX, offsetY, drawW, drawH);
        resolve(canvas.toDataURL("image/jpeg", 0.82));
      };
      img.src = String(reader.result);
    };
    reader.readAsDataURL(file);
  });
}

function isSleepActivity(text: string): boolean {
  return /sleep|neend/i.test(text);
}

function isMealActivity(text: string): boolean {
  return /meal|breakfast|lunch|dinner|eat|eating|khana|chai|nashta/i.test(text);
}

function isMedicineActivity(text: string): boolean {
  return /med|tablet|goli|dawai|pill/i.test(text);
}

function deriveDynamicActivities(
  calls: DashboardCall[],
  nowMs: number | null,
): {
  items: ActivityRollupItem[];
  scopeLabel: string;
} {
  if (calls.length === 0) {
    return { items: [], scopeLabel: "No check-ins yet" };
  }

  const now = nowMs !== null ? new Date(nowMs) : new Date(calls[0].started_at);
  const todaysCalls = calls.filter((c) => isSameLocalDay(c.started_at, now));
  const relevantCalls = todaysCalls.length > 0 ? todaysCalls : [calls[0]];
  const scopeLabel =
    todaysCalls.length > 0
      ? `Today (${todaysCalls.length} call${todaysCalls.length > 1 ? "s" : ""})`
      : `Latest (${formatDateTime(calls[0].started_at)})`;

  const ordered = [...relevantCalls].reverse();
  const byKey = new Map<string, ActivityRollupItem>();

  for (const call of ordered) {
    const itemsFromCall: DailyActivity[] = [...call.daily_activities];
    const hasMeds = itemsFromCall.some((item) => isMedicineActivity(item.activity));
    const hasMeals = itemsFromCall.some((item) => isMealActivity(item.activity));
    const hasSleep = itemsFromCall.some((item) => isSleepActivity(item.activity));

    if (!hasMeds && call.meds_taken && call.meds_taken !== "unknown") {
      itemsFromCall.push({
        activity: "Daily medicines",
        status: call.meds_taken === "yes" ? "completed" : "skipped",
        time_hint: "routine",
        quote: call.evidence_quotes.meds ?? null,
      });
    }
    if (!hasMeals && call.meals && call.meals !== "unknown") {
      itemsFromCall.push({
        activity: `Meals (${call.meals})`,
        status:
          call.meals === "skipped"
            ? "skipped"
            : call.meals === "light"
              ? "partial"
              : "completed",
        time_hint: "routine",
        quote: call.evidence_quotes.meals ?? null,
      });
    }
    if (!hasSleep && call.sleep && call.sleep !== "unknown") {
      itemsFromCall.push({
        activity: `Sleep (${call.sleep})`,
        status:
          call.sleep === "poor"
            ? "skipped"
            : call.sleep === "disturbed"
              ? "partial"
              : "completed",
        time_hint: "night",
        quote: call.evidence_quotes.sleep ?? null,
      });
    }

    const callUpdatesSleep = itemsFromCall.some((item) => isSleepActivity(item.activity));
    const callUpdatesMeals = itemsFromCall.some((item) => isMealActivity(item.activity));
    const callUpdatesMeds = itemsFromCall.some((item) => isMedicineActivity(item.activity));

    if (callUpdatesSleep) {
      for (const existingKey of Array.from(byKey.keys())) {
        if (existingKey.startsWith("__sleep__:") || isSleepActivity(existingKey)) {
          byKey.delete(existingKey);
        }
      }
    }
    if (callUpdatesMeals) {
      for (const existingKey of Array.from(byKey.keys())) {
        if (existingKey.startsWith("__meals__:") || isMealActivity(existingKey)) {
          byKey.delete(existingKey);
        }
      }
    }
    if (callUpdatesMeds) {
      for (const existingKey of Array.from(byKey.keys())) {
        if (existingKey === "__meds__") {
          byKey.delete(existingKey);
        }
      }
    }

    for (let idx = 0; idx < itemsFromCall.length; idx++) {
      const entry = itemsFromCall[idx];
      const normalized = entry.activity.trim().toLowerCase();
      let mapKey = normalized;
      if (isSleepActivity(normalized)) {
        mapKey = `__sleep__:${idx}`;
      } else if (isMealActivity(normalized)) {
        mapKey = `__meals__:${idx}`;
      } else if (normalized === "daily medicines") {
        mapKey = "__meds__";
      }
      byKey.set(mapKey, { ...entry, callTime: call.started_at });
    }
  }

  return { items: Array.from(byKey.values()).reverse(), scopeLabel };
}

type WeeklySleepDay = {
  dateKey: string;
  weekday: string;
  dayNum: number;
  sleep: string | null;
  mood: number | null;
  quote: string | null;
};

type WeeklyPainEntry = {
  callId: string;
  startedAt: string;
  painSites: string[];
  quote: string | null;
};

type WeeklyTrackerSummary = {
  sleepDays: WeeklySleepDay[];
  goodSleepDays: number;
  loggedSleepDays: number;
  medsAdherencePct: number;
  painFreePct: number;
  sleepHeadline: string;
  painStatus: "pain_free" | "recovering" | "ongoing" | "new";
  painHeadline: string;
  painEntries: WeeklyPainEntry[];
  weeklyEmergencies: {
    id: string;
    message: string;
    date: string;
    status: string;
  }[];
  elderFamilyReminders: {
    id: string;
    label: string;
    kind: string;
    date: string;
  }[];
};

function toLocalDateKey(date: Date): string {
  const y = date.getFullYear();
  const m = String(date.getMonth() + 1).padStart(2, "0");
  const d = String(date.getDate()).padStart(2, "0");
  return `${y}-${m}-${d}`;
}

function deriveWeeklyTracker(
  data: DashboardData | null,
  nowMs: number | null,
): WeeklyTrackerSummary {
  const calls = data?.calls ?? [];
  if (nowMs === null && calls.length === 0) {
    return {
      sleepDays: [],
      goodSleepDays: 0,
      loggedSleepDays: 0,
      sleepHeadline: "Loading weekly sleep log...",
      painStatus: "pain_free",
      painHeadline: "Loading pain recovery tracker...",
      painEntries: [],
      weeklyEmergencies: [],
      elderFamilyReminders: [],
      medsAdherencePct: 100,
      painFreePct: 100,
    };
  }

  const now =
    nowMs !== null
      ? new Date(nowMs)
      : new Date(calls[0].started_at);
  const weekCutoff = new Date(now);
  weekCutoff.setHours(0, 0, 0, 0);
  weekCutoff.setDate(weekCutoff.getDate() - 6);

  const weeklyCalls = calls.filter((c) => {
    const dt = new Date(c.started_at);
    return !Number.isNaN(dt.getTime()) && dt >= weekCutoff;
  });

  const sleepDays: WeeklySleepDay[] = [];
  for (let offset = 6; offset >= 0; offset--) {
    const dayDate = new Date(now);
    dayDate.setDate(now.getDate() - offset);
    const key = toLocalDateKey(dayDate);

    const dayCalls = weeklyCalls.filter((c) => {
      const dt = new Date(c.started_at);
      return !Number.isNaN(dt.getTime()) && toLocalDateKey(dt) === key;
    });
    const bestSleepCall =
      dayCalls.find((c) => c.sleep && c.sleep !== "unknown") ?? dayCalls[0] ?? null;

    sleepDays.push({
      dateKey: key,
      weekday: dayDate.toLocaleDateString(undefined, { weekday: "short" }),
      dayNum: dayDate.getDate(),
      sleep: bestSleepCall?.sleep ?? null,
      mood: dayCalls.find((c) => c.mood !== null)?.mood ?? null,
      quote: bestSleepCall?.evidence_quotes.sleep ?? null,
    });
  }

  const loggedDays = sleepDays.filter((d) => d.sleep && d.sleep !== "unknown");
  const goodSleepDays = loggedDays.filter(
    (d) => d.sleep?.toLowerCase() === "good",
  ).length;

  const medsLogged = weeklyCalls.filter(
    (c) => c.meds_taken === "yes" || c.meds_taken === "no",
  );
  const medsAdherencePct =
    medsLogged.length > 0
      ? Math.round(
          (medsLogged.filter((c) => c.meds_taken === "yes").length / medsLogged.length) *
            100,
        )
      : 0;

  const painFreePct =
    weeklyCalls.length > 0
      ? Math.round(
          (weeklyCalls.filter((c) => c.pain_sites.length === 0).length /
            weeklyCalls.length) *
            100,
        )
      : 100;

  let sleepHeadline = "No sleep logs recorded in the past 7 days";
  if (loggedDays.length > 0) {
    if (goodSleepDays === loggedDays.length) {
      sleepHeadline = `Restful week — slept well on all ${loggedDays.length} checked days.`;
    } else if (goodSleepDays >= Math.ceil(loggedDays.length / 2)) {
      sleepHeadline = `Mostly good sleep across ${goodSleepDays} of ${loggedDays.length} checked days.`;
    } else {
      sleepHeadline = `Sleep needed attention (${goodSleepDays}/${loggedDays.length} good nights).`;
    }
  }

  const weeklyOldestFirst = [...weeklyCalls].reverse();
  const painEntries: WeeklyPainEntry[] = weeklyOldestFirst
    .filter((c) => c.pain_sites.length > 0 || Boolean(c.evidence_quotes.pain))
    .map((c) => ({
      callId: c.id,
      startedAt: c.started_at,
      painSites: c.pain_sites,
      quote: c.evidence_quotes.pain ?? null,
    }));

  const callsWithPain = weeklyOldestFirst.filter((c) => c.pain_sites.length > 0);
  const latestWeeklyCall = weeklyCalls[0] ?? null;
  const latestHasPain = (latestWeeklyCall?.pain_sites.length ?? 0) > 0;

  let painStatus: WeeklyTrackerSummary["painStatus"] = "pain_free";
  let painHeadline = "Pain-free across all check-ins this week.";
  if (callsWithPain.length > 0) {
    if (!latestHasPain) {
      painStatus = "recovering";
      const earlierSites = Array.from(
        new Set(callsWithPain.flatMap((c) => c.pain_sites)),
      ).join(", ");
      painHeadline = `Recovering — ${earlierSites} reported earlier this week cleared in latest check-in.`;
    } else if (callsWithPain.length > 1) {
      painStatus = "ongoing";
      painHeadline = `Ongoing discomfort (${latestWeeklyCall?.pain_sites.join(", ")}) — monitor recovery.`;
    } else {
      painStatus = "new";
      painHeadline = `Newly reported discomfort: ${latestWeeklyCall?.pain_sites.join(", ")}.`;
    }
  }

  const weeklyEmergencies: WeeklyTrackerSummary["weeklyEmergencies"] = [];
  for (const alert of data?.alerts ?? []) {
    const dt = new Date(alert.created_at);
    if (!Number.isNaN(dt.getTime()) && dt >= weekCutoff) {
      weeklyEmergencies.push({
        id: `alert-${alert.id}`,
        message: alert.message,
        date: alert.created_at,
        status: alert.status,
      });
    }
  }
  for (const call of weeklyCalls) {
    for (const flag of call.red_flags) {
      const alreadyListed = weeklyEmergencies.some((e) =>
        e.message.toLowerCase().includes(flag.toLowerCase()),
      );
      if (!alreadyListed) {
        weeklyEmergencies.push({
          id: `callflag-${call.id}-${flag}`,
          message: flag,
          date: call.started_at,
          status: "logged",
        });
      }
    }
  }

  const elderFamilyReminders: WeeklyTrackerSummary["elderFamilyReminders"] = [];
  for (const need of data?.needs ?? []) {
    const dt = new Date(need.created_at);
    if (
      need.status === "open" ||
      (!Number.isNaN(dt.getTime()) && dt >= weekCutoff)
    ) {
      elderFamilyReminders.push({
        id: `need-${need.id}`,
        label: need.item,
        kind: NEED_CATEGORY_META[need.category]?.label ?? "Need",
        date: need.created_at,
      });
    }
  }
  for (const mem of data?.memories ?? []) {
    const dt = new Date(mem.last_confirmed);
    if (
      mem.type === "follow_up" &&
      !Number.isNaN(dt.getTime()) &&
      dt >= weekCutoff
    ) {
      elderFamilyReminders.push({
        id: `mem-${mem.id}`,
        label: mem.fact,
        kind: "Follow-up",
        date: mem.last_confirmed,
      });
    }
  }

  return {
    sleepDays,
    goodSleepDays,
    loggedSleepDays: loggedDays.length,
    medsAdherencePct,
    painFreePct,
    sleepHeadline,
    painStatus,
    painHeadline,
    painEntries: [...painEntries].reverse(),
    weeklyEmergencies,
    elderFamilyReminders,
  };
}

function HorizontalDotMatrix({
  label,
  percent,
  activeColor,
}: {
  label: string;
  percent: number;
  activeColor: string;
}) {
  const cols = 16;
  const activeCols = Math.round((Math.max(0, Math.min(100, percent)) / 100) * cols);

  return (
    <div>
      <div className="mb-1 flex items-center justify-between text-xs">
        <span className="font-medium text-slate-700">{label}</span>
        <span className="font-semibold text-slate-900">{percent}%</span>
      </div>
      <div
        className="grid gap-1"
        style={{ gridTemplateColumns: "repeat(16, minmax(0, 1fr))" }}
        aria-hidden="true"
      >
        {Array.from({ length: cols * 2 }).map((_, idx) => {
          const colIdx = idx % cols;
          const active = colIdx < activeCols;
          return (
            <span
              key={idx}
              className="h-2 w-2 rounded-full transition-colors"
              style={{
                backgroundColor: active ? activeColor : "#f1f5f9",
                opacity: active ? 0.55 + (colIdx / cols) * 0.45 : 1,
              }}
            />
          );
        })}
      </div>
    </div>
  );
}

function SegmentedIndigoProgress({ percent }: { percent: number }) {
  const totalPills = 18;
  const filledCount = Math.round((Math.max(0, Math.min(100, percent)) / 100) * totalPills);
  return (
    <div className="flex items-center gap-[3px]" aria-hidden="true">
      {Array.from({ length: totalPills }).map((_, idx) => {
        const filled = idx < filledCount;
        return (
          <span
            key={idx}
            className="h-5 flex-1 rounded-md transition-all"
            style={{
              backgroundColor: filled ? "#2B3192" : "#E5E7EB",
              opacity: filled ? 0.55 + (idx / totalPills) * 0.45 : 0.7,
            }}
          />
        );
      })}
    </div>
  );
}

function ElderAvatar({
  name,
  avatarUrl,
  sizeClass = "h-20 w-20 text-2xl",
}: {
  name: string;
  avatarUrl: string | null | undefined;
  sizeClass?: string;
}) {
  const initials = name
    .trim()
    .split(/\s+/)
    .slice(0, 2)
    .map((part) => part[0]?.toUpperCase() ?? "")
    .join("");

  if (avatarUrl) {
    return (
      // eslint-disable-next-line @next/next/no-img-element
      <img
        src={avatarUrl}
        alt={`${name} profile photo`}
        className={`${sizeClass} shrink-0 rounded-full object-cover ring-2 ring-white shadow-xs`}
      />
    );
  }

  return (
    <div
      aria-label={`${name} avatar`}
      className={`${sizeClass} flex shrink-0 items-center justify-center rounded-full bg-gradient-to-br from-violet-200 via-amber-100 to-rose-100 font-semibold text-slate-900 ring-2 ring-white shadow-xs`}
    >
      {initials || "E"}
    </div>
  );
}

export default function DashboardPage() {
  const [elders, setElders] = useState<ElderInfo[]>([]);
  const [eldersLoaded, setEldersLoaded] = useState(false);
  const [elderName, setElderName] = useState<string>("");
  const [data, setData] = useState<DashboardData | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [searchQuery, setSearchQuery] = useState("");
  const [expandedMoodIds, setExpandedMoodIds] = useState<Record<string, boolean>>({});
  const [navSection, setNavSection] = useState<
    "home" | "needs" | "reminders" | "calls" | "memories"
  >("home");
  const [needFilter, setNeedFilter] = useState<
    "all" | "urgent" | "medicine" | "repair" | "food_stock" | "other"
  >("all");
  const [showFulfilledNeeds, setShowFulfilledNeeds] = useState(false);
  const [showPastReminders, setShowPastReminders] = useState(false);
  const [busyActionId, setBusyActionId] = useState<string | null>(null);
  const [recomputingTrends, setRecomputingTrends] = useState(false);
  const [noorGuideTopic, setNoorGuideTopic] = useState<
    "brief" | "watch" | "needs" | "remind"
  >("brief");
  const [noorPokedCount, setNoorPokedCount] = useState(0);
  const [selectedBaselineSignal, setSelectedBaselineSignal] = useState<string | null>(null);

  // Reminder creation form state
  const [remInstruction, setRemInstruction] = useState("");
  const [remCategory, setRemCategory] = useState<ReminderCategory>("medicine");
  const [remAt, setRemAt] = useState("");
  const [remTimeSlot, setRemTimeSlot] = useState<
    "next" | "today_6pm" | "tomorrow_10am" | "custom"
  >("next");
  const [remRecurrence, setRemRecurrence] = useState<"once" | "daily">("once");
  const [savingReminder, setSavingReminder] = useState(false);

  // Add elder modal state
  const [showAddElder, setShowAddElder] = useState(false);
  const [newName, setNewName] = useState("");
  const [newLanguage, setNewLanguage] = useState("Hinglish");
  const [newCallTime, setNewCallTime] = useState("10:00");
  const [newMedicines, setNewMedicines] = useState("");
  const [newInterests, setNewInterests] = useState("");
  const [newContactName, setNewContactName] = useState("Swarit");
  const [newContactRelation, setNewContactRelation] = useState("son");
  const [newContactEmail, setNewContactEmail] = useState("");
  const [newConsentGranted, setNewConsentGranted] = useState(true);
  const [newPhone, setNewPhone] = useState("");
  const [newFamilyPin, setNewFamilyPin] = useState("");
  const [newAvatarUrl, setNewAvatarUrl] = useState<string | null>(null);
  const [savingElder, setSavingElder] = useState(false);
  const [createElderError, setCreateElderError] = useState<string | null>(null);

  const [familyPinInput, setFamilyPinInput] = useState("");
  const [savingFamilyPin, setSavingFamilyPin] = useState(false);
  const [familyPinNotice, setFamilyPinNotice] = useState<string | null>(null);

  // Direct family call + Alert email modal state
  const [showCallModal, setShowCallModal] = useState(false);
  const [phoneInput, setPhoneInput] = useState("");
  const [savingPhone, setSavingPhone] = useState(false);
  const [alertEmailInput, setAlertEmailInput] = useState("");
  const [savingAlertEmail, setSavingAlertEmail] = useState(false);
  const [emailTestNotice, setEmailTestNotice] = useState<string | null>(null);
  const [showCareDockSheet, setShowCareDockSheet] = useState(false);
  const [showMobileTopBar, setShowMobileTopBar] = useState(false);
  const [clientNowMs, setClientNowMs] = useState<number | null>(null);
  const [schedulerState, setSchedulerState] = useState<SchedulerSnapshot | null>(null);
  const [runningTick, setRunningTick] = useState(false);
  const [triggeringRing, setTriggeringRing] = useState(false);
  const [schedulerNotice, setSchedulerNotice] = useState<string | null>(null);
  const [pairingStatus, setPairingStatus] = useState<ElderPairingStatus | null>(null);
  const [generatingCode, setGeneratingCode] = useState(false);
  const [pairingNotice, setPairingNotice] = useState<string | null>(null);
  const [copiedCode, setCopiedCode] = useState(false);

  const heroPhotoInputRef = useRef<HTMLInputElement | null>(null);
  const heroPullStartYRef = useRef<number | null>(null);

  useEffect(() => {
    if (!showMobileTopBar) return;
    function handleScroll() {
      if (window.scrollY > 40) {
        setShowMobileTopBar(false);
      }
    }
    window.addEventListener("scroll", handleScroll, { passive: true });
    return () => window.removeEventListener("scroll", handleScroll);
  }, [showMobileTopBar]);

  useEffect(() => {
    const rafId = window.requestAnimationFrame(() => {
      setClientNowMs(Date.now());
    });
    return () => window.cancelAnimationFrame(rafId);
  }, []);

  useEffect(() => {
    let cancelled = false;

    async function loadEldersList() {
      try {
        const res = await fetch(`${API_URL}/dashboard/elders`);
        if (!res.ok) return;
        const rows = (await res.json()) as ElderInfo[];
        if (!cancelled) {
          setElders(rows);
          if (rows.length > 0) {
            const paramElder =
              typeof window !== "undefined"
                ? new URLSearchParams(window.location.search).get("elder")?.trim()
                : null;
            setElderName((current) => {
              if (paramElder && rows.some((r) => r.name.toLowerCase() === paramElder.toLowerCase())) {
                return rows.find((r) => r.name.toLowerCase() === paramElder.toLowerCase())!.name;
              }
              return rows.some((r) => r.name.toLowerCase() === current.toLowerCase())
                ? current
                : rows[0].name;
            });
          } else {
            setElderName("");
            setData(null);
            setLoading(false);
            if (
              typeof window !== "undefined" &&
              new URLSearchParams(window.location.search).get("setup") === "1"
            ) {
              setShowAddElder(true);
            }
          }
        }
      } catch {
        // Silent fallback until main snapshot loads
      } finally {
        if (!cancelled) {
          setEldersLoaded(true);
        }
      }
    }

    void loadEldersList();
    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => {
    if (!elderName) return;
    let cancelled = false;

    async function loadDashboard() {
      try {
        const [response, schedRes, pairRes] = await Promise.all([
          fetch(`${API_URL}/dashboard?elder_name=${encodeURIComponent(elderName)}&limit=30`),
          fetch(`${API_URL}/scheduler/jobs?elder_name=${encodeURIComponent(elderName)}&limit=6`).catch(
            () => null,
          ),
          fetch(`${API_URL}/pairing/status?elder_name=${encodeURIComponent(elderName)}`).catch(
            () => null,
          ),
        ]);
        const body = await response.json();
        if (!response.ok) {
          throw new Error(
            body.detail || `Failed to load dashboard (${response.status})`,
          );
        }
        const schedBody =
          schedRes && schedRes.ok
            ? ((await schedRes.json()) as SchedulerSnapshot)
            : null;
        const pairBody =
          pairRes && pairRes.ok
            ? ((await pairRes.json()) as ElderPairingStatus)
            : null;
        if (!cancelled) {
          setData(body as DashboardData);
          if (schedBody) setSchedulerState(schedBody);
          if (pairBody) setPairingStatus(pairBody);
          setError(null);
        }
      } catch (err) {
        if (!cancelled) {
          setError(
            err instanceof Error ? err.message : "Failed to load dashboard",
          );
        }
      } finally {
        if (!cancelled) {
          setLoading(false);
        }
      }
    }

    void loadDashboard();

    const handleWindowFocus = () => {
      void loadDashboard();
    };
    window.addEventListener("focus", handleWindowFocus);
    return () => {
      cancelled = true;
      window.removeEventListener("focus", handleWindowFocus);
    };
  }, [elderName]);

  async function refreshCurrent() {
    if (!elderName) {
      setLoading(false);
      return;
    }
    setLoading(true);
    setError(null);
    try {
      const [dashRes, eldersRes, schedRes, pairRes] = await Promise.all([
        fetch(`${API_URL}/dashboard?elder_name=${encodeURIComponent(elderName)}&limit=30`),
        fetch(`${API_URL}/dashboard/elders`),
        fetch(`${API_URL}/scheduler/jobs?elder_name=${encodeURIComponent(elderName)}&limit=6`).catch(
          () => null,
        ),
        fetch(`${API_URL}/pairing/status?elder_name=${encodeURIComponent(elderName)}`).catch(
          () => null,
        ),
      ]);
      const dashBody = await dashRes.json();
      if (!dashRes.ok) {
        throw new Error(
          dashBody.detail || `Failed to load dashboard (${dashRes.status})`,
        );
      }
      setData(dashBody as DashboardData);
      if (eldersRes.ok) {
        setElders((await eldersRes.json()) as ElderInfo[]);
      }
      if (schedRes && schedRes.ok) {
        setSchedulerState((await schedRes.json()) as SchedulerSnapshot);
      }
      if (pairRes && pairRes.ok) {
        setPairingStatus((await pairRes.json()) as ElderPairingStatus);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load dashboard");
    } finally {
      setLoading(false);
    }
  }

  async function handleRunSchedulerTick() {
    setRunningTick(true);
    setSchedulerNotice(null);
    try {
      const res = await fetch(`${API_URL}/scheduler/tick`, { method: "POST" });
      const body = await res.json();
      if (!res.ok) {
        throw new Error(body.detail || "Scheduler tick failed");
      }
      setSchedulerNotice(
        `Tick ok: ${body.planned_count} planned, ${body.dispatched_count} ringing, ${body.missed_count} missed.`,
      );
      await refreshCurrent();
    } catch (err) {
      setSchedulerNotice(
        err instanceof Error ? err.message : "Could not run scheduler tick",
      );
    } finally {
      setRunningTick(false);
    }
  }

  async function handleTriggerRingNow() {
    setTriggeringRing(true);
    setSchedulerNotice(null);
    try {
      const res = await fetch(`${API_URL}/scheduler/trigger-now`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          elder_name: elderName,
          instruction: remInstruction.trim() || undefined,
        }),
      });
      const body = await res.json();
      if (!res.ok) {
        throw new Error(body.detail || "Could not trigger incoming call");
      }
      setSchedulerNotice(
        `Ringing ${elderName}'s paired Elder Phone! It will ring only on the elder device.`,
      );
      await refreshCurrent();
    } catch (err) {
      setSchedulerNotice(
        err instanceof Error ? err.message : "Could not trigger ring",
      );
    } finally {
      setTriggeringRing(false);
    }
  }

  async function handleGeneratePairingCode() {
    setGeneratingCode(true);
    setPairingNotice(null);
    setCopiedCode(false);
    try {
      const res = await fetch(`${API_URL}/pairing/codes`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ elder_name: elderName, ttl_minutes: 15 }),
      });
      const body = await res.json();
      if (!res.ok) {
        throw new Error(body.detail || "Could not create pairing code");
      }
      setPairingNotice(
        `Enter code ${body.code.slice(0, 3)} ${body.code.slice(3)} on ${elderName}'s phone within 15 minutes.`,
      );
      await refreshCurrent();
    } catch (err) {
      setPairingNotice(
        err instanceof Error ? err.message : "Could not generate pairing code",
      );
    } finally {
      setGeneratingCode(false);
    }
  }

  async function handleRevokePairedDevice(deviceId: string) {
    setPairingNotice(null);
    try {
      const res = await fetch(`${API_URL}/pairing/devices/${deviceId}/revoke`, {
        method: "POST",
      });
      if (!res.ok) {
        throw new Error("Could not unpair device");
      }
      setPairingNotice("Unpaired elder device.");
      await refreshCurrent();
    } catch (err) {
      setPairingNotice(err instanceof Error ? err.message : "Could not unpair device");
    }
  }

  function handleCopyPairingCode(code: string) {
    if (typeof navigator === "undefined" || !navigator.clipboard) return;
    void navigator.clipboard.writeText(code).then(() => {
      setCopiedCode(true);
      window.setTimeout(() => setCopiedCode(false), 2000);
    });
  }

  async function handleHeroPhotoChange(e: ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    e.target.value = "";
    if (!file || !data?.elder) return;

    setBusyActionId("avatar");
    try {
      const resized = await resizeImageToDataUrl(file);
      const res = await fetch(`${API_URL}/dashboard/elders/${data.elder.id}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ avatar_url: resized }),
      });
      const body = await res.json();
      if (!res.ok) {
        throw new Error(body.detail || "Failed to update elder photo");
      }
      const updated = body as ElderInfo;
      setData((prev) => (prev ? { ...prev, elder: updated } : prev));
      setElders((prev) => prev.map((el) => (el.id === updated.id ? updated : el)));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Photo upload failed");
    } finally {
      setBusyActionId(null);
    }
  }

  async function handleNewModalPhotoChange(e: ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (!file) return;
    try {
      const resized = await resizeImageToDataUrl(file);
      setNewAvatarUrl(resized);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not process image");
    }
  }

  async function handleCreateElder(e: FormEvent) {
    e.preventDefault();
    const cleanName = newName.trim();
    if (!cleanName) return;

    const cleanPin = newFamilyPin.replace(/\D/g, "");
    if (cleanPin.length < 4 || cleanPin.length > 6) {
      setCreateElderError("Please set a 4 to 6 digit Family Access PIN for switching to Dashboard.");
      return;
    }

    setSavingElder(true);
    setCreateElderError(null);
    setError(null);
    try {
      const medicines = newMedicines
        .split(",")
        .map((m) => m.trim())
        .filter(Boolean);
      const interests = newInterests
        .split(",")
        .map((i) => i.trim())
        .filter(Boolean);

      const res = await fetch(`${API_URL}/dashboard/elders`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          name: cleanName,
          preferred_language: newLanguage,
          call_time: newCallTime || "10:00",
          medicines,
          interests,
          family_contact_name: newContactName.trim() || "Swarit",
          family_relation: newContactRelation.trim() || "family",
          family_contact_email: newContactEmail.trim() || null,
          phone: newPhone.trim() || null,
          avatar_url: newAvatarUrl,
          consent_granted: newConsentGranted,
          family_pin: cleanPin,
        }),
      });
      const body = await res.json();
      if (!res.ok) {
        throw new Error(extractApiError(body, "Failed to add elder profile"));
      }
      const created = body as ElderInfo;
      setElders((prev) => [...prev, created]);
      setElderName(created.name);
      setLoading(true);
      setShowAddElder(false);
      setNewName("");
      setNewMedicines("");
      setNewInterests("");
      setNewContactEmail("");
      setNewConsentGranted(true);
      setNewPhone("");
      setNewFamilyPin("");
      setNewAvatarUrl(null);
    } catch (err) {
      setCreateElderError(err instanceof Error ? err.message : "Failed to add profile");
    } finally {
      setSavingElder(false);
    }
  }

  async function handleSaveFamilyPin(e: FormEvent) {
    e.preventDefault();
    if (!data?.elder?.id) {
      setFamilyPinNotice("Wait for elder profile to finish loading, then try again.");
      return;
    }
    const cleaned = familyPinInput.replace(/\D/g, "");
    if (cleaned.length < 4 || cleaned.length > 6) {
      setFamilyPinNotice("Enter a 4 to 6 digit PIN.");
      return;
    }
    setSavingFamilyPin(true);
    setFamilyPinNotice(null);
    try {
      const res = await fetch(`${API_URL}/dashboard/elders/${data.elder.id}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ family_pin: cleaned }),
      });
      const body = await res.json();
      if (!res.ok) {
        throw new Error(extractApiError(body, "Could not save Family PIN"));
      }
      setData((prev) =>
        prev && prev.elder
          ? { ...prev, elder: { ...prev.elder, has_family_pin: true } }
          : prev,
      );
      setFamilyPinInput("");
      setFamilyPinNotice(
        `Family PIN saved for ${data.elder.name}. Elder phone now requires this PIN to open Family Dashboard.`,
      );
      await refreshCurrent();
    } catch (err) {
      setFamilyPinNotice(err instanceof Error ? err.message : "Could not save PIN");
    } finally {
      setSavingFamilyPin(false);
    }
  }

  function openDirectCallModal() {
    setPhoneInput(data?.elder?.phone ?? "");
    const firstContact = data?.elder?.family_contacts?.[0] as
      | { email?: unknown }
      | undefined;
    setAlertEmailInput(
      typeof firstContact?.email === "string" ? firstContact.email : "",
    );
    setEmailTestNotice(null);
    setShowCallModal(true);
  }

  async function handleToggleConsent() {
    if (!data?.elder) return;
    const nextGranted = !data.elder.consent_date;
    setBusyActionId("consent");
    setError(null);
    try {
      const res = await fetch(`${API_URL}/dashboard/elders/${data.elder.id}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ consent_granted: nextGranted }),
      });
      const body = await res.json();
      if (!res.ok) {
        throw new Error(body.detail || "Failed to update consent");
      }
      const updated = body as ElderInfo;
      setData((prev) => (prev ? { ...prev, elder: updated } : prev));
      setElders((prev) => prev.map((el) => (el.id === updated.id ? updated : el)));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to update consent");
    } finally {
      setBusyActionId(null);
    }
  }

  async function handleSaveAlertEmail(e: FormEvent) {
    e.preventDefault();
    if (!data?.elder) return;
    setSavingAlertEmail(true);
    setEmailTestNotice(null);
    setError(null);
    try {
      const res = await fetch(`${API_URL}/dashboard/elders/${data.elder.id}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ family_alert_email: alertEmailInput.trim() }),
      });
      const body = await res.json();
      if (!res.ok) {
        throw new Error(body.detail || "Failed to save alert email");
      }
      const updated = body as ElderInfo;
      setData((prev) => (prev ? { ...prev, elder: updated } : prev));
      setElders((prev) => prev.map((el) => (el.id === updated.id ? updated : el)));
      setEmailTestNotice("Alert email saved on profile.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save alert email");
    } finally {
      setSavingAlertEmail(false);
    }
  }

  async function handleSendTestEmail() {
    setSavingAlertEmail(true);
    setEmailTestNotice(null);
    try {
      const res = await fetch(
        `${API_URL}/dashboard/alerts/test-email?elder_name=${encodeURIComponent(elderName)}`,
        { method: "POST" },
      );
      const body = (await res.json()) as {
        sent?: boolean;
        recipient?: string | null;
        reason?: string;
      };
      if (body.sent) {
        setEmailTestNotice(`Test alert emailed to ${body.recipient}.`);
      } else {
        setEmailTestNotice(
          body.reason === "resend_api_key_missing"
            ? "Email saved! Add RESEND_API_KEY in .env to enable live Resend sending."
            : (body.reason ?? "Could not send test email yet."),
        );
      }
    } catch (err) {
      setEmailTestNotice(
        err instanceof Error ? err.message : "Test email request failed",
      );
    } finally {
      setSavingAlertEmail(false);
    }
  }

  async function handleSaveElderPhone(e: FormEvent) {
    e.preventDefault();
    if (!data?.elder) return;
    setSavingPhone(true);
    setError(null);
    try {
      const res = await fetch(`${API_URL}/dashboard/elders/${data.elder.id}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ phone: phoneInput.trim() }),
      });
      const body = await res.json();
      if (!res.ok) {
        throw new Error(body.detail || "Failed to save phone number");
      }
      const updated = body as ElderInfo;
      setData((prev) => (prev ? { ...prev, elder: updated } : prev));
      setElders((prev) => prev.map((el) => (el.id === updated.id ? updated : el)));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save phone number");
    } finally {
      setSavingPhone(false);
    }
  }

  async function handleCreateReminder(e: FormEvent) {
    e.preventDefault();
    const cleanInstruction = remInstruction.trim();
    if (!cleanInstruction) return;

    setSavingReminder(true);
    setError(null);
    try {
      const remindAtIso = remAt ? new Date(remAt).toISOString() : null;
      const res = await fetch(`${API_URL}/dashboard/reminders`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          elder_name: elderName,
          instruction: cleanInstruction,
          category: remCategory,
          remind_at: remindAtIso,
          recurrence: remRecurrence,
        }),
      });
      const body = await res.json();
      if (!res.ok) {
        throw new Error(body.detail || "Failed to save reminder");
      }
      const created = body as DashboardReminder;
      setData((prev) =>
        prev ? { ...prev, reminders: [created, ...prev.reminders] } : prev,
      );
      setRemInstruction("");
      setRemAt("");
      setRemTimeSlot("next");
      setNavSection("reminders");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create reminder");
    } finally {
      setSavingReminder(false);
    }
  }

  async function handleUpdateReminderStatus(
    reminderId: string,
    nextStatus: "scheduled" | "completed" | "cancelled",
  ) {
    setBusyActionId(reminderId);
    try {
      const res = await fetch(`${API_URL}/dashboard/reminders/${reminderId}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ status: nextStatus }),
      });
      if (!res.ok) {
        const body = await res.json().catch(() => ({}));
        throw new Error(body.detail || "Could not update reminder");
      }
      setData((prev) =>
        prev
          ? {
              ...prev,
              reminders: prev.reminders.map((r) =>
                r.id === reminderId ? { ...r, status: nextStatus } : r,
              ),
            }
          : prev,
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to update reminder");
    } finally {
      setBusyActionId(null);
    }
  }

  async function handleToggleNeedStatus(need: DashboardNeed) {
    const nextStatus = need.status === "open" ? "fulfilled" : "open";
    setBusyActionId(need.id);
    try {
      const response = await fetch(`${API_URL}/dashboard/needs/${need.id}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ status: nextStatus }),
      });
      if (!response.ok) {
        const body = await response.json().catch(() => ({}));
        throw new Error(body.detail || "Could not update item status");
      }
      setData((prev) =>
        prev
          ? {
              ...prev,
              needs: prev.needs.map((n) =>
                n.id === need.id ? { ...n, status: nextStatus } : n,
              ),
            }
          : prev,
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to update need");
    } finally {
      setBusyActionId(null);
    }
  }

  async function handleResolveAlert(alertId: string) {
    setBusyActionId(alertId);
    try {
      const response = await fetch(`${API_URL}/dashboard/alerts/${alertId}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ status: "resolved" }),
      });
      if (!response.ok) {
        const body = await response.json().catch(() => ({}));
        throw new Error(body.detail || "Could not resolve alert");
      }
      setData((prev) =>
        prev
          ? {
              ...prev,
              alerts: prev.alerts.map((a) =>
                a.id === alertId ? { ...a, status: "resolved" } : a,
              ),
            }
          : prev,
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to resolve alert");
    } finally {
      setBusyActionId(null);
    }
  }

  async function handleRecomputeTrends() {
    setRecomputingTrends(true);
    setError(null);
    try {
      const response = await fetch(
        `${API_URL}/dashboard/trends/recompute?elder_name=${encodeURIComponent(elderName)}`,
        { method: "POST" },
      );
      if (!response.ok) {
        const body = await response.json().catch(() => ({}));
        throw new Error(body.detail || "Could not recompute 14-day baselines");
      }
      await refreshCurrent();
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to recompute trends",
      );
    } finally {
      setRecomputingTrends(false);
    }
  }

  function toggleMoodDetails(key: string) {
    setExpandedMoodIds((prev) => ({ ...prev, [key]: !prev[key] }));
  }

  const latestCall = data?.calls[0] ?? null;
  const latestMoodMeta =
    latestCall?.mood !== null &&
    latestCall?.mood !== undefined &&
    MOOD_META[latestCall.mood]
      ? MOOD_META[latestCall.mood]
      : {
          label: latestCall ? "unclear" : "ready",
          accentText: "text-violet-700",
          fallbackReason: "Complete a check-in call to see Saathi's mood interpretation.",
        };

  const activityRollup = useMemo(
    () => deriveDynamicActivities(data?.calls ?? [], clientNowMs),
    [data?.calls, clientNowMs],
  );
  const weeklyTracker = useMemo(
    () => deriveWeeklyTracker(data, clientNowMs),
    [data, clientNowMs],
  );

  const completedCount = activityRollup.items.filter(
    (item) => item.status === "completed",
  ).length;
  const dailyWorkPct =
    activityRollup.items.length > 0
      ? Math.round((completedCount / activityRollup.items.length) * 100)
      : 0;

  const openAlerts = (data?.alerts ?? []).filter((a) => a.status !== "resolved");

  const sleepGoodPct =
    weeklyTracker.loggedSleepDays > 0
      ? Math.round((weeklyTracker.goodSleepDays / weeklyTracker.loggedSleepDays) * 100)
      : 0;

  const q = searchQuery.trim().toLowerCase();

  const visibleNeeds = (data?.needs ?? []).filter((n) => {
    if (!showFulfilledNeeds && n.status === "fulfilled") return false;
    if (needFilter === "urgent" && n.urgency !== "urgent") return false;
    if (needFilter !== "all" && needFilter !== "urgent" && n.category !== needFilter)
      return false;
    if (q && !`${n.item} ${n.quote ?? ""} ${n.category}`.toLowerCase().includes(q)) return false;
    return true;
  });
  const openNeedsCount = (data?.needs ?? []).filter((n) => n.status === "open").length;

  const visibleReminders = (data?.reminders ?? []).filter((r) => {
    if (!showPastReminders && r.status !== "scheduled") return false;
    if (q && !`${r.instruction} ${r.category}`.toLowerCase().includes(q)) return false;
    return true;
  });
  const scheduledRemindersCount = (data?.reminders ?? []).filter(
    (r) => r.status === "scheduled",
  ).length;

  const filteredCalls = (data?.calls ?? []).filter((c) => {
    if (!q) return true;
    const text = `${c.summary ?? ""} ${c.mood_reason ?? ""} ${c.pain_sites.join(" ")} ${Object.values(c.evidence_quotes).join(" ")}`;
    return text.toLowerCase().includes(q);
  });

  const filteredMemories = (data?.memories ?? []).filter((m) =>
    q ? `${m.fact} ${m.type}`.toLowerCase().includes(q) : true,
  );

  const profileOptions =
    elders.length > 0
      ? elders
      : data?.elder
        ? [data.elder]
        : [
            {
              id: "default-mummy",
              name: elderName,
              preferred_language: "Hinglish",
              call_time: "10:00",
              medicines: [],
              interests: [],
              family_contacts: [],
              avatar_url: null,
              phone: null,
            },
          ];

  // Lime area chart geometry (inspired by "Weekly Progress" in uploaded Design 1)
  const moodPoints = useMemo(() => {
    const recent = [...(data?.calls ?? [])].slice(0, 7).reverse();
    if (recent.length === 0) {
      return [
        { x: 10, y: 42 },
        { x: 115, y: 36 },
        { x: 220, y: 28 },
      ];
    }
    if (recent.length === 1) {
      const y = 66 - (((recent[0].mood ?? 4) - 1) / 4) * 50;
      return [
        { x: 10, y },
        { x: 115, y },
        { x: 220, y },
      ];
    }
    return recent.map((c, idx) => ({
      x: 10 + (idx / (recent.length - 1)) * 210,
      y: 66 - (((c.mood ?? 3) - 1) / 4) * 50,
    }));
  }, [data?.calls]);

  const limeLinePath = moodPoints
    .map((pt, i) => `${i === 0 ? "M" : "L"} ${pt.x.toFixed(1)} ${pt.y.toFixed(1)}`)
    .join(" ");
  const limeAreaPath = `${limeLinePath} L 220 74 L 10 74 Z`;

  const watchBaselines = (data?.baselines ?? []).filter(
    (b) => b.status === "watch",
  );
  const steadyBaselinesCount = (data?.baselines ?? []).filter(
    (b) => b.status === "steady" || b.status === "improving",
  ).length;
  const buildingBaselinesCount = (data?.baselines ?? []).filter(
    (b) => b.status === "insufficient_data",
  ).length;

  const activeBaseline =
    (data?.baselines ?? []).find((b) => b.signal === selectedBaselineSignal) ??
    watchBaselines[0] ??
    (data?.baselines ?? [])[0] ??
    null;

  const formatBaselineVal = (
    val: number | null,
    unit: string,
  ): string => {
    if (val === null) return "—";
    if (unit === "%") return `${Math.round(val)}%`;
    return `${val.toFixed(1)}${unit}`;
  };

  const baselineChart = (() => {
    const signal = activeBaseline?.signal ?? "mood";
    const recentCalls = [...(data?.calls ?? [])]
      .filter((c) => c.status !== "missed")
      .slice(0, 14)
      .reverse();

    const extractScore = (call: DashboardCall): number | null => {
      if (signal === "mood") return call.mood !== null ? call.mood : null;
      if (signal === "meds_adherence") {
        if (call.meds_taken === "yes") return 100;
        if (call.meds_taken === "no") return 0;
        return null;
      }
      if (signal === "sleep_quality" || signal === "meals_quality") {
        const raw = (
          signal === "sleep_quality" ? call.sleep : call.meals
        )?.toLowerCase() ?? "";
        if (!raw || raw === "unknown") return null;
        if (
          /\b(poor|bad|broken|restless|insomnia|nahi|nahin|skipped|nothing|none)\b/i.test(
            raw,
          )
        ) {
          return 0;
        }
        if (/\b(okay|light|average|little|less|kam|thodi|thoda|disturbed)\b/i.test(raw)) {
          return 50;
        }
        return 100;
      }
      if (signal === "pain_reports") return call.pain_sites.length;
      if (signal === "confusion_markers") return call.confusion_markers.length;
      return null;
    };

    const rawValues = recentCalls
      .map(extractScore)
      .filter((v): v is number => v !== null);
    const series =
      rawValues.length >= 2
        ? rawValues
        : rawValues.length === 1
          ? [rawValues[0], rawValues[0]]
          : [activeBaseline?.recent_avg ?? 0, activeBaseline?.avg_14d ?? 0];

    const isMood = signal === "mood";
    const isCount = signal === "pain_reports" || signal === "confusion_markers";
    const minVal = isMood ? 1 : 0;
    const maxVal = isMood
      ? 5
      : isCount
        ? Math.max(3, ...series, activeBaseline?.avg_14d ?? 1)
        : 100;
    const span = Math.max(1, maxVal - minVal);
    const toY = (v: number) => 78 - ((v - minVal) / span) * 62;

    const coords = series.map((v, i) => ({
      x: series.length === 1 ? 160 : 8 + (i / (series.length - 1)) * 304,
      y: toY(v),
    }));
    const linePath = coords
      .map((pt, idx) => `${idx === 0 ? "M" : "L"} ${pt.x.toFixed(1)} ${pt.y.toFixed(1)}`)
      .join(" ");
    const areaPath = `${linePath} L ${coords[coords.length - 1].x.toFixed(1)} 88 L ${coords[0].x.toFixed(1)} 88 Z`;
    const avgY =
      activeBaseline?.avg_14d !== null && activeBaseline?.avg_14d !== undefined
        ? toY(activeBaseline.avg_14d)
        : null;
    return {
      linePath,
      areaPath,
      avgY,
      lastPoint: coords[coords.length - 1],
      pointsCount: rawValues.length,
    };
  })();

  const BASELINE_META: Record<
    string,
    {
      icon: string;
      category: ReminderCategory;
      prompt: string;
    }
  > = {
    mood: {
      icon: "😄",
      category: "routine",
      prompt: `Ask ${elderName} warmly about what made her smile today or if anything is bothering her.`,
    },
    meds_adherence: {
      icon: "💊",
      category: "medicine",
      prompt: `Check gently if ${elderName} took all her scheduled medicines today.`,
    },
    sleep_quality: {
      icon: "😴",
      category: "routine",
      prompt: `Ask ${elderName} softly how she slept last night and whether she felt rested.`,
    },
    meals_quality: {
      icon: "🍽️",
      category: "meal",
      prompt: `Ask ${elderName} lovingly if she ate her meals properly and drank warm water.`,
    },
    pain_reports: {
      icon: "🩺",
      category: "appointment",
      prompt: `Check softly if ${elderName} has any knee, back, or joint discomfort today.`,
    },
    confusion_markers: {
      icon: "🧠",
      category: "routine",
      prompt: `Have a slow, reassuring chat with ${elderName} to check how her day and routine feel.`,
    },
  };

  const wellbeingScore = (() => {
    if (!latestCall) return null;
    const moodPart = latestCall.mood !== null ? (latestCall.mood / 5) * 40 : 28;
    const medsPart = (weeklyTracker.medsAdherencePct / 100) * 25;
    const sleepPart =
      ((weeklyTracker.loggedSleepDays > 0 ? sleepGoodPct : 75) / 100) * 20;
    const actPart =
      ((activityRollup.items.length > 0 ? dailyWorkPct : 75) / 100) * 15;
    return Math.min(100, Math.max(20, Math.round(moodPart + medsPart + sleepPart + actPart)));
  })();

  const primaryContactName = (() => {
    const first = data?.elder?.family_contacts?.[0] as
      | { name?: unknown }
      | undefined;
    return typeof first?.name === "string" && first.name.trim()
      ? first.name.trim()
      : "Swarit";
  })();

  const primaryContactEmail = (() => {
    const first = data?.elder?.family_contacts?.[0] as
      | { email?: unknown }
      | undefined;
    return typeof first?.email === "string" ? first.email.trim() : "";
  })();

  const activeWatch = watchBaselines[0] ?? null;
  const topNeed = visibleNeeds.find((n) => n.status === "open") ?? visibleNeeds[0] ?? null;
  const topReminder =
    visibleReminders.find((r) => r.status === "scheduled") ??
    visibleReminders[0] ??
    null;

  const noorGuideLine =
    noorPokedCount > 0 && noorGuideTopic === "brief"
      ? `Main bilkul yahan hoon ${primaryContactName}! Kisi bhi chip par tap karein ya seedha check-in shuru karein.`
      : noorGuideTopic === "watch"
        ? activeWatch
          ? `${data?.elder?.name ?? elderName} ka ${activeWatch.label.toLowerCase()} abhi watch par hai (${activeWatch.note}). Agli call mein main aaraam se poochungi.`
          : `Abhi sabhi 14-day signals bilkul steady chal rahe hain! Koi tension ki baat nahi hai.`
        : noorGuideTopic === "needs"
          ? topNeed
            ? `${data?.elder?.name ?? elderName} ne "${topNeed.item}" ke baare mein bataya hai — neeche Needs list mein ready hai.`
            : `Abhi koi pending need nahi hai — sab kuch up-to-date hai!`
          : noorGuideTopic === "remind"
            ? topReminder
              ? `Main agli call mein "${topReminder.instruction}" zaroor yaad dila dungi!`
              : `Aap right side scheduler se koi bhi naya reminder set kar sakte hain — main pyaar se pooch lungi.`
            : latestCall
              ? `Main Noor hoon — ${data?.elder?.name ?? elderName} abhi ${latestMoodMeta.label} hain. ${
                  openAlerts.length > 0
                    ? `${openAlerts.length} alert par ek nazar daal lein.`
                    : topReminder
                      ? `Agli call mein "${topReminder.instruction}" cover karungi.`
                      : "Sab kuch steady chal raha hai!"
                }`
              : loading && !data
                ? `Syncing ${elderName}'s care notes and 14-day personal baseline...`
                : `Namaste ${primaryContactName}! Pehli check-in call shuru karein, main poori report yahan bana dungi.`;

  const spotlightContent =
    noorGuideTopic === "watch"
      ? {
          badge: "Noor Spotlight · 14d Baseline Watch",
          title: activeWatch
            ? `${activeWatch.label}: Shift Detected`
            : "All 14-Day Baselines Steady",
          subtitle: activeWatch
            ? activeWatch.note
            : "Mood, sleep, medicines, and appetite are holding close to personal norms.",
          chip: `${watchBaselines.length} watch`,
        }
      : noorGuideTopic === "needs"
        ? {
            badge: `Noor Spotlight · Open Needs (${openNeedsCount})`,
            title: topNeed ? topNeed.item : "No Pending Elder Needs",
            subtitle: topNeed?.quote
              ? `"${topNeed.quote}"`
              : "Items requested during calls appear here automatically.",
            chip: topNeed ? topNeed.category.replace("_", " ") : "All clear",
          }
        : noorGuideTopic === "remind"
          ? {
              badge: `Noor Spotlight · Scheduled Reminders (${scheduledRemindersCount})`,
              title: topReminder
                ? topReminder.instruction
                : "No Scheduled Reminders",
              subtitle: topReminder
                ? `Noor weaves this (${topReminder.recurrence}) reminder gently into the next call.`
                : "Add a medicine, walk, or doctor note below.",
              chip: topReminder ? topReminder.category : "Ready",
            }
          : {
              badge: "Noor Spotlight · Latest Check-in",
              title: latestCall
                ? `${latestCall.mood ? `Mood ${latestCall.mood}/5 (${latestMoodMeta.label})` : "Recent Check-in Logged"}`
                : "Ready for Today's Check-in",
              subtitle:
                latestCall?.mood_reason ||
                latestCall?.summary ||
                latestMoodMeta.fallbackReason,
              chip: latestCall ? formatDateTime(latestCall.started_at) : "New profile",
            };

  return (
    <div className="min-h-screen bg-[#E4E6E9] pb-28 text-slate-900 md:p-4 lg:p-6">
      {/* Main Rounded Workspace Frame with Obsidian Sidebar (Design 2 + 3) */}
      <div className="mx-auto flex max-w-[1360px] overflow-clip bg-[#F7F8FA] shadow-[0_24px_60px_rgba(15,23,42,0.12)] md:rounded-[30px] md:border md:border-slate-200/80">
        {/* Bold Obsidian Left Navigation & Profile Sidebar */}
        <aside className="hidden w-64 shrink-0 bg-[#0B0B0D] px-5 py-6 text-white md:block">
          <div className="flex flex-col justify-between md:sticky md:top-6 md:max-h-[calc(100vh-3rem)] md:overflow-y-auto">
          <div>
            <div className="mb-5 px-1">
              <SaathiBrandMark
                surface="dark"
                subtitle="प्यार और देखभाल · Daily Care"
              />
            </div>

            {/* Active Elder Profile Section in Sidebar */}
            <div className="rounded-2xl border border-white/10 bg-white/5 p-3.5">
              <div className="flex items-start justify-between gap-2">
                <div className="flex items-center gap-3">
                  <ElderAvatar
                    name={data?.elder?.name ?? elderName}
                    avatarUrl={data?.elder?.avatar_url}
                    sizeClass="h-12 w-12 text-sm"
                  />
                  <div className="min-w-0">
                    <p className="truncate font-serif text-base font-medium text-white">
                      {data?.elder?.name ?? elderName}
                    </p>
                    <p className="text-[11px] text-neutral-400">
                      {data?.elder
                        ? `${data.elder.preferred_language} · ${data.elder.call_time}`
                        : "Profile pending"}
                    </p>
                  </div>
                </div>

                <div
                  title={`${openAlerts.length} active safety alerts`}
                  className="relative flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-white/10 text-neutral-200"
                >
                  <svg className="h-3.5 w-3.5" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7">
                    <path d="M18 8a6 6 0 0 0-12 0c0 7-3 9-3 9h18s-3-2-3-9" strokeLinecap="round" strokeLinejoin="round" />
                    <path d="M13.73 21a2 2 0 0 1-3.46 0" strokeLinecap="round" strokeLinejoin="round" />
                  </svg>
                  {openAlerts.length > 0 && (
                    <span className="absolute -right-0.5 -top-0.5 flex h-4 w-4 items-center justify-center rounded-full bg-[#FF5722] text-[10px] font-bold text-white">
                      {openAlerts.length}
                    </span>
                  )}
                </div>
              </div>

              {data?.elder && (
                <div className="mt-3 space-y-2 border-t border-white/10 pt-2.5 text-[11px]">
                  {data.elder.medicines.length > 0 && (
                    <div>
                      <span className="text-neutral-500">Medicines:</span>{" "}
                      <span className="text-neutral-200">
                        {data.elder.medicines.join(", ")}
                      </span>
                    </div>
                  )}
                  {data.elder.interests.length > 0 && (
                    <div>
                      <span className="text-neutral-500">Interests:</span>{" "}
                      <span className="text-neutral-300">
                        {data.elder.interests.join(", ")}
                      </span>
                    </div>
                  )}
                  <div className="flex items-center justify-between gap-2 pt-0.5">
                    <span className="truncate text-neutral-300">
                      {data.elder.phone ? `Tel: ${data.elder.phone}` : "No phone saved"}
                    </span>
                    <button
                      type="button"
                      onClick={openDirectCallModal}
                      className="shrink-0 font-semibold text-[#FF784F] hover:underline"
                    >
                      {data.elder.phone ? "Call / Alerts" : "+ Add Contact"}
                    </button>
                  </div>
                  <div className="flex items-center justify-between gap-2">
                    <span
                      className={`truncate ${
                        data.elder.consent_date
                          ? "text-emerald-300"
                          : "text-amber-300"
                      }`}
                    >
                      {data.elder.consent_date
                        ? "Consent ✓"
                        : "Consent paused"}
                    </span>
                    <button
                      type="button"
                      disabled={busyActionId === "consent"}
                      onClick={() => void handleToggleConsent()}
                      className="shrink-0 text-[11px] font-medium text-neutral-300 underline hover:text-white disabled:opacity-50"
                    >
                      {busyActionId === "consent"
                        ? "..."
                        : data.elder.consent_date
                          ? "Pause"
                          : "Grant"}
                    </button>
                  </div>
                  <input
                    ref={heroPhotoInputRef}
                    type="file"
                    accept="image/*"
                    onChange={handleHeroPhotoChange}
                    className="hidden"
                  />
                  <button
                    type="button"
                    disabled={busyActionId === "avatar"}
                    onClick={() => heroPhotoInputRef.current?.click()}
                    className="w-full rounded-xl bg-white/10 py-1.5 text-center text-[11px] font-semibold text-neutral-100 transition hover:bg-white/15"
                  >
                    {busyActionId === "avatar"
                      ? "Saving photo..."
                      : data.elder.avatar_url
                        ? "Change Elder Photo"
                        : "+ Add Elder Photo"}
                  </button>
                </div>
              )}
            </div>

            {/* Search Input inside Sidebar */}
            <div className="relative mt-4">
              <svg
                className="pointer-events-none absolute left-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-neutral-400"
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                strokeWidth="2"
              >
                <circle cx="11" cy="11" r="8" />
                <path d="m21 21-4.3-4.3" strokeLinecap="round" />
              </svg>
              <input
                type="search"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder="Search needs, calls..."
                className="w-full rounded-xl border border-white/10 bg-white/10 py-2 pl-8 pr-3 text-xs text-white placeholder:text-neutral-400 focus:border-white/30 focus:outline-none"
              />
            </div>

            <nav className="mt-6 space-y-2 text-sm">
              {(
                [
                  ["home", "Home"],
                  ["needs", `Needs (${openNeedsCount})`],
                  ["reminders", `Reminders (${scheduledRemindersCount})`],
                  ["calls", `Call History (${filteredCalls.length})`],
                  ["memories", `Memories (${filteredMemories.length})`],
                ] as const
              ).map(([key, label]) => {
                const active = navSection === key;
                return (
                  <button
                    key={key}
                    type="button"
                    onClick={() => setNavSection(key)}
                    className={`block w-full pb-1.5 text-left transition ${
                      active
                        ? "border-b border-white font-medium text-white"
                        : "text-neutral-400 hover:text-neutral-100"
                    }`}
                  >
                    {label}
                  </button>
                );
              })}
              <Link
                href={`/elder?elder=${encodeURIComponent(elderName)}`}
                className="flex w-full items-center justify-between pt-1 text-left text-violet-300 transition hover:text-white"
              >
                <span>Elder Screen</span>
                <span className="text-[11px]">↗</span>
              </Link>
              <Link
                href="/?switch=1"
                className="block w-full pt-1 text-left text-amber-300/90 transition hover:text-amber-200"
              >
                Switch Role ⇄
              </Link>
            </nav>

            {/* Elder Switcher Inside Sidebar */}
            <div className="mt-6 border-t border-white/10 pt-4">
              <div className="mb-2 flex items-center justify-between">
                <p className="text-[11px] font-medium uppercase tracking-wider text-neutral-500">
                  Switch Elder
                </p>
                <button
                  type="button"
                  onClick={() => setShowAddElder(true)}
                  className="text-[11px] font-semibold text-neutral-300 hover:text-white"
                >
                  + Add
                </button>
              </div>
              <div className="space-y-1.5">
                {profileOptions.map((profile) => {
                  const active =
                    profile.name.toLowerCase() === elderName.toLowerCase();
                  return (
                    <button
                      key={profile.id}
                      type="button"
                      onClick={() => {
                        if (profile.name !== elderName) {
                          setElderName(profile.name);
                          setLoading(true);
                          setError(null);
                          setExpandedMoodIds({});
                        }
                      }}
                      className={`flex w-full items-center gap-2 rounded-xl px-2 py-1.5 text-left text-xs transition ${
                        active
                          ? "bg-white/15 font-semibold text-white"
                          : "text-neutral-400 hover:bg-white/5 hover:text-white"
                      }`}
                    >
                      <ElderAvatar
                        name={profile.name}
                        avatarUrl={profile.avatar_url}
                        sizeClass="h-6 w-6 text-[10px]"
                      />
                      <span className="truncate">{profile.name}</span>
                    </button>
                  );
                })}
              </div>
            </div>
          </div>

          {/* Bottom Sidebar Actions */}
          <div className="mt-6 flex items-center gap-2 border-t border-white/10 pt-4">
            <button
              type="button"
              onClick={() => setShowAddElder(true)}
              className="flex-1 rounded-full bg-white/10 py-2 text-xs font-semibold text-white transition hover:bg-white/20"
            >
              + Elder
            </button>
            <button
              type="button"
              onClick={refreshCurrent}
              disabled={loading}
              className="flex-1 rounded-full bg-white/10 py-2 text-xs font-medium text-neutral-200 transition hover:bg-white/20 disabled:opacity-50"
            >
              {loading ? "Syncing..." : "↻ Sync"}
            </button>
          </div>
          </div>
        </aside>

        {/* Main Vivid Bento Workspace (Option 1: Nixtio Peeking Hero + Overlapping Cards) */}
        <div className="min-w-0 flex-1 bg-[#F5F4FB]">
          {/* Vivid Electric-Violet Noor Peeking Hero */}
          <section
            onTouchStart={(e) => {
              if (window.scrollY <= 4 && e.touches.length === 1) {
                heroPullStartYRef.current = e.touches[0].clientY;
              } else {
                heroPullStartYRef.current = null;
              }
            }}
            onTouchMove={(e) => {
              const startY = heroPullStartYRef.current;
              if (startY === null || e.touches.length !== 1) return;
              const dy = e.touches[0].clientY - startY;
              if (window.scrollY <= 4 && dy >= 56 && !showMobileTopBar) {
                setShowMobileTopBar(true);
                heroPullStartYRef.current = null;
              } else if (dy <= -40 && showMobileTopBar) {
                setShowMobileTopBar(false);
                heroPullStartYRef.current = null;
              }
            }}
            onTouchEnd={() => {
              heroPullStartYRef.current = null;
            }}
            onPointerDown={(e) => {
              if (e.pointerType === "mouse" && window.scrollY <= 4) {
                heroPullStartYRef.current = e.clientY;
              }
            }}
            onPointerMove={(e) => {
              if (e.pointerType !== "mouse") return;
              const startY = heroPullStartYRef.current;
              if (startY === null) return;
              const dy = e.clientY - startY;
              if (dy >= 56 && !showMobileTopBar) {
                setShowMobileTopBar(true);
                heroPullStartYRef.current = null;
              } else if (dy <= -40 && showMobileTopBar) {
                setShowMobileTopBar(false);
                heroPullStartYRef.current = null;
              }
            }}
            onPointerUp={() => {
              heroPullStartYRef.current = null;
            }}
            className="relative overflow-hidden bg-gradient-to-br from-[#4338CA] via-[#5B4EF5] to-[#9486FF] px-4 pb-14 pt-2 text-white sm:px-7 sm:pt-6"
          >
            {/* Discrete Mobile Pull Handle Pill */}
            <div className="mb-2 flex justify-center md:hidden">
              <button
                type="button"
                onClick={() => setShowMobileTopBar((prev) => !prev)}
                aria-label={
                  showMobileTopBar
                    ? "Hide elder & quick action controls"
                    : "Pull down or tap to show elder & quick action controls"
                }
                aria-expanded={showMobileTopBar}
                className="flex flex-col items-center gap-1 rounded-full px-4 py-1 text-indigo-100/75 transition hover:text-white"
              >
                <span className="h-1 w-9 rounded-full bg-white/40" />
                {!showMobileTopBar && (
                  <span className="text-[9px] font-medium tracking-wide text-indigo-100/70">
                    Pull down for controls
                  </span>
                )}
              </button>
            </div>

            {/* Mobile Top Controls: Hidden by default, revealed only on purposeful slide-down */}
            <div
              className={`overflow-hidden transition-all duration-300 ease-out md:hidden ${
                showMobileTopBar
                  ? "mb-4 max-h-48 opacity-100"
                  : "pointer-events-none max-h-0 opacity-0"
              }`}
            >
              <div className="mb-3 flex items-center justify-between gap-2">
                <SaathiBrandMark
                  surface="violet"
                  size="sm"
                  subtitle="प्यार और देखभाल · Family Care"
                />
                <button
                  type="button"
                  onClick={() => setShowMobileTopBar(false)}
                  className="shrink-0 rounded-full bg-white/15 px-2.5 py-1 text-[10px] font-semibold text-white"
                >
                  Hide ⌃
                </button>
              </div>
              <div className="flex flex-wrap items-center gap-2">
                <select
                  aria-label="Elder profile"
                  value={elderName}
                  onChange={(e) => {
                    setElderName(e.target.value);
                    setLoading(true);
                    setError(null);
                    setExpandedMoodIds({});
                    setShowMobileTopBar(false);
                  }}
                  className="rounded-full border border-white/25 bg-white/15 px-3.5 py-2 text-xs font-medium text-white backdrop-blur-xs"
                >
                  {profileOptions.map((profile) => (
                    <option key={profile.id} value={profile.name} className="text-slate-900">
                      {profile.name}
                    </option>
                  ))}
                </select>
                <button
                  type="button"
                  onClick={() => {
                    setShowMobileTopBar(false);
                    setShowAddElder(true);
                  }}
                  className="rounded-full border border-white/25 bg-white/15 px-3 py-2 text-xs font-semibold text-white"
                >
                  + Add
                </button>
                <button
                  type="button"
                  onClick={() => {
                    setShowMobileTopBar(false);
                    openDirectCallModal();
                  }}
                  className="inline-flex items-center gap-1.5 rounded-full bg-white/20 px-3.5 py-2 text-xs font-semibold text-white backdrop-blur-xs"
                >
                  <svg className="h-3.5 w-3.5" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                    <path d="M22 16.92v3a2 2 0 0 1-2.18 2 19.79 19.79 0 0 1-8.63-3.07 19.5 19.5 0 0 1-6-6 19.79 19.79 0 0 1-3.07-8.67A2 2 0 0 1 4.11 2h3a2 2 0 0 1 2 1.72 12.84 12.84 0 0 0 .7 2.81 2 2 0 0 1-.45 2.11L8.09 9.91a16 16 0 0 0 6 6l1.27-1.27a2 2 0 0 1 2.11-.45 12.84 12.84 0 0 0 2.81.7A2 2 0 0 1 22 16.92z" strokeLinecap="round" strokeLinejoin="round" />
                  </svg>
                  Call {data?.elder?.name ?? elderName}
                </button>
                <Link
                  href={`/elder?elder=${encodeURIComponent(elderName)}`}
                  className="inline-flex items-center gap-1.5 rounded-full bg-[#0B0B0D] px-3.5 py-2 text-xs font-semibold text-white shadow-sm"
                >
                  Start AI Check-in
                </Link>
              </div>
            </div>

            {/* Desktop Top Bar inside Hero (untouched) */}
            <div className="mb-5 hidden flex-wrap items-center justify-between gap-3 md:flex">
              <div className="flex items-center gap-2">
                <span className="inline-flex items-center gap-1.5 rounded-full bg-white/15 px-3 py-1 text-[11px] font-semibold text-white backdrop-blur-xs">
                  Noor Live Care Guide · {data?.elder?.preferred_language ?? "Hinglish"} ·{" "}
                  {data?.elder?.call_time ?? "10:00"}
                </span>
                {openAlerts.length > 0 && (
                  <span className="inline-flex items-center gap-1 rounded-full bg-rose-500/90 px-2.5 py-1 text-[11px] font-bold text-white shadow-xs">
                    {openAlerts.length} Alert{openAlerts.length > 1 ? "s" : ""}
                  </span>
                )}
              </div>

              <div className="ml-auto flex flex-wrap items-center gap-2">
                <button
                  type="button"
                  onClick={openDirectCallModal}
                  className="inline-flex items-center gap-1.5 rounded-full bg-white/20 px-4 py-2 text-xs font-semibold text-white backdrop-blur-xs transition hover:bg-white/30"
                >
                  <svg className="h-3.5 w-3.5" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                    <path d="M22 16.92v3a2 2 0 0 1-2.18 2 19.79 19.79 0 0 1-8.63-3.07 19.5 19.5 0 0 1-6-6 19.79 19.79 0 0 1-3.07-8.67A2 2 0 0 1 4.11 2h3a2 2 0 0 1 2 1.72 12.84 12.84 0 0 0 .7 2.81 2 2 0 0 1-.45 2.11L8.09 9.91a16 16 0 0 0 6 6l1.27-1.27a2 2 0 0 1 2.11-.45 12.84 12.84 0 0 0 2.81.7A2 2 0 0 1 22 16.92z" strokeLinecap="round" strokeLinejoin="round" />
                  </svg>
                  Call {data?.elder?.name ?? elderName}
                </button>

                <Link
                  href={`/elder?elder=${encodeURIComponent(elderName)}`}
                  className="inline-flex items-center gap-1.5 rounded-full bg-[#0B0B0D] px-4 py-2 text-xs font-semibold text-white shadow-sm transition hover:bg-neutral-800"
                >
                  Start AI Check-in
                </Link>
              </div>
            </div>

            {error && (
              <div className="mb-4 rounded-2xl border border-rose-300/60 bg-rose-950/60 px-4 py-3 text-xs text-rose-100">
                {error}
              </div>
            )}

            {/* Hero Greeting + Guide Chips + Exact Noor Peeking Over Overlapping Cards */}
            <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-end">
              <div className="max-w-xl">
                <div className="flex items-center gap-3">
                  <ElderAvatar
                    name={data?.elder?.name ?? elderName}
                    avatarUrl={data?.elder?.avatar_url}
                    sizeClass="h-14 w-14 text-lg"
                  />
                  <button
                    type="button"
                    onClick={() => toggleMoodDetails("hero")}
                    title="Click to inspect Noor's mood analysis"
                    className="inline-flex shrink-0 items-center justify-center transition hover:scale-105 focus:outline-none"
                  >
                    <NoorMoodEmoji mood={latestCall?.mood ?? null} sizeClass="h-14 w-14" />
                  </button>
                  <div>
                    <p className="text-xs font-medium text-indigo-100">
                      Namaste {primaryContactName}
                    </p>
                    <h1 className="font-serif text-2xl font-medium leading-tight tracking-tight text-white sm:text-[32px]">
                      {data?.elder?.name ?? elderName} is{" "}
                      <span className="italic text-[#FEF08A]">
                        {latestMoodMeta.label}
                      </span>
                    </h1>
                  </div>
                </div>

                <p className="mt-3 text-sm leading-relaxed text-indigo-50">
                  {noorGuideLine}
                </p>

                <div className="mt-3.5 flex flex-wrap gap-2">
                  {(
                    [
                      ["brief", "Daily Brief"],
                      ["watch", `14d Watch (${watchBaselines.length})`],
                      ["needs", `Open Needs (${openNeedsCount})`],
                      ["remind", `Reminders (${scheduledRemindersCount})`],
                    ] as const
                  ).map(([topic, label]) => (
                    <button
                      key={topic}
                      type="button"
                      onClick={() => setNoorGuideTopic(topic)}
                      className={`rounded-full px-3.5 py-1.5 text-xs font-semibold transition ${
                        noorGuideTopic === topic
                          ? "bg-white text-[#3730A3] shadow-xs"
                          : "bg-white/15 text-white hover:bg-white/25"
                      }`}
                    >
                      {label}
                    </button>
                  ))}
                </div>
              </div>

              {/* Exact Noor Character Peeking Above the White Bento Sheet */}
              <div className="relative z-20 -mb-11 flex shrink-0 flex-col items-center self-center sm:self-end">
                <SaathiCompanion
                  mood={latestCall?.mood ?? null}
                  state="idle"
                  elderName={elderName}
                  sizeClass="h-36 w-36 sm:h-44 sm:w-44"
                  onClick={() => {
                    setNoorPokedCount((c) => c + 1);
                    setNoorGuideTopic("brief");
                    toggleMoodDetails("hero");
                  }}
                />
              </div>
            </div>
          </section>

          {/* Overlapping Floating Bento Body Right Under Noor */}
          <div className="relative z-10 -mt-6 space-y-5 px-4 pb-6 sm:px-7">
            {eldersLoaded && elders.length === 0 ? (
              <section className="rounded-[28px] border border-white bg-white p-8 text-center shadow-[0_14px_34px_rgba(30,27,75,0.08)]">
                <span className="inline-flex items-center gap-1.5 rounded-full bg-violet-100 px-3 py-1 text-[11px] font-bold text-[#473DE0]">
                  First-Time Setup · स्वागत है
                </span>
                <h2 className="mt-3 font-serif text-2xl font-medium text-slate-950">
                  Create Your First Elder Profile
                </h2>
                <p className="mx-auto mt-2 max-w-md text-xs leading-relaxed text-slate-600">
                  Add your loved one&apos;s name, daily call time, medicines, and a 4–6 digit Family PIN. Then you can generate a 6-digit code to connect their phone!
                </p>
                <button
                  type="button"
                  onClick={() => setShowAddElder(true)}
                  className="mt-5 rounded-full bg-[#0B0B0D] px-6 py-3 text-sm font-semibold text-white shadow-sm transition hover:bg-neutral-800"
                >
                  + Add Loved One&apos;s Profile
                </button>
              </section>
            ) : (
              <>
            {/* Row A: Noor Spotlight Card + Lime Wellbeing Index Hero */}
            <div className="grid gap-4 lg:grid-cols-12">
              <section className="flex flex-col justify-between rounded-[26px] border border-white bg-white p-5 shadow-[0_14px_34px_rgba(30,27,75,0.08)] lg:col-span-7">
                <div>
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="rounded-full bg-violet-100 px-3 py-1 text-[11px] font-bold text-violet-900">
                      {spotlightContent.badge}
                    </span>
                    <span className="rounded-full bg-slate-100 px-3 py-1 text-[11px] font-semibold text-slate-700">
                      {spotlightContent.chip}
                    </span>
                  </div>

                  <h2 className="mt-3 font-serif text-xl font-medium text-slate-900">
                    {spotlightContent.title}
                  </h2>
                  <p className="mt-1 text-xs leading-relaxed text-slate-600">
                    {spotlightContent.subtitle}
                  </p>
                  {latestCall?.evidence_quotes.mood && noorGuideTopic === "brief" && (
                    <p className="mt-2 border-l-2 border-violet-400 pl-2.5 text-xs italic text-slate-600">
                      &ldquo;{latestCall.evidence_quotes.mood}&rdquo;
                    </p>
                  )}
                </div>

                <div className="mt-4 grid grid-cols-3 gap-2.5">
                  <div className="rounded-2xl bg-[#F5F3FF] px-3 py-2.5">
                    <p className="text-[10px] font-medium text-slate-500">Sleep</p>
                    <p className="mt-0.5 truncate text-xs font-bold text-slate-900">
                      {latestCall?.sleep || "Not logged"}
                    </p>
                  </div>
                  <div className="rounded-2xl bg-[#F0FDF4] px-3 py-2.5">
                    <p className="text-[10px] font-medium text-slate-500">Meals</p>
                    <p className="mt-0.5 truncate text-xs font-bold text-slate-900">
                      {latestCall?.meals || "Not logged"}
                    </p>
                  </div>
                  <div className="rounded-2xl bg-[#FFFBEB] px-3 py-2.5">
                    <p className="text-[10px] font-medium text-slate-500">Medicines</p>
                    <p className="mt-0.5 truncate text-xs font-bold capitalize text-slate-900">
                      {latestCall?.meds_taken ?? "unknown"}
                    </p>
                  </div>
                </div>
              </section>

              {/* Ref #1 Lime/Pistachio Wellbeing Hero Card */}
              <section className="flex flex-col justify-between rounded-[26px] border border-[#C2DF96] bg-gradient-to-br from-[#D7ECB8] via-[#E5F3CF] to-[#F3FAE8] p-5 shadow-[0_14px_34px_rgba(30,27,75,0.06)] lg:col-span-5">
                <div className="flex items-start justify-between gap-3">
                  <div>
                    <p className="text-xs font-bold text-[#365314]">
                      ● Wellbeing Today
                    </p>
                    <div className="mt-1.5 flex items-baseline gap-1.5">
                      <span className="font-mono text-4xl font-bold tracking-tight text-slate-950">
                        {wellbeingScore !== null ? wellbeingScore : "—"}
                      </span>
                      <span className="text-sm font-semibold text-[#3F6212]">
                        / 100
                      </span>
                    </div>
                    <p className="mt-1 text-xs text-[#365314]">
                      Confidence{" "}
                      {latestCall?.confidence !== null &&
                      latestCall?.confidence !== undefined
                        ? `${Math.round(latestCall.confidence * 100)}%`
                        : "—"}
                    </p>
                  </div>

                  <svg viewBox="0 0 90 46" className="h-12 w-24 shrink-0">
                    <path
                      d="M4 36 C 22 32, 32 14, 48 20 C 64 26, 72 10, 86 8"
                      fill="none"
                      stroke="#3F6212"
                      strokeWidth="3"
                      strokeLinecap="round"
                    />
                    <circle cx="86" cy="8" r="4" fill="#0B0B0D" />
                  </svg>
                </div>

                <div className="mt-4 grid grid-cols-2 gap-2.5">
                  <div className="rounded-2xl bg-white/90 px-3 py-2.5">
                    <p className="text-[10px] font-medium text-slate-500">
                      Daily Activities
                    </p>
                    <p className="mt-0.5 text-sm font-bold text-slate-900">
                      {activityRollup.items.length > 0
                        ? `${dailyWorkPct}% (${completedCount}/${activityRollup.items.length})`
                        : "Ready"}
                    </p>
                  </div>
                  <div className="rounded-2xl bg-white/90 px-3 py-2.5">
                    <p className="text-[10px] font-medium text-slate-500">
                      Alerts &amp; Needs
                    </p>
                    <p className="mt-0.5 text-sm font-bold text-rose-700">
                      {openAlerts.length} alert · {openNeedsCount} needs
                    </p>
                  </div>
                </div>
              </section>
            </div>

            {/* Middle Analytics Row: Lavender Today's Daily Work + Sky-Blue Progress + Warm Sand Pain Strip */}
            <div className="grid gap-4 lg:grid-cols-12">
              {/* Today's Plan & Segmented Indigo Progress Bar (Lavender Bento) */}
              <section className="flex flex-col justify-between rounded-[24px] border border-[#D4C4FB] bg-gradient-to-br from-[#E7DFFF] to-[#F4F0FF] p-5 lg:col-span-5">
              <div>
                <div className="flex items-center justify-between gap-2">
                  <h2 className="font-serif text-lg font-medium text-slate-900">
                    Today&apos;s Daily Work
                  </h2>
                  <span className="rounded-full bg-slate-100 px-2.5 py-0.5 text-[11px] font-medium text-slate-600">
                    {activityRollup.scopeLabel}
                  </span>
                </div>

                {activityRollup.items.length > 0 ? (
                  <ul className="mt-3 space-y-2">
                    {activityRollup.items.map((item) => {
                      const isDone = item.status === "completed";
                      return (
                        <li
                          key={`${item.activity}-${item.time_hint ?? ""}`}
                          className="flex items-center justify-between gap-2 text-xs"
                        >
                          <div className="flex min-w-0 items-center gap-2.5">
                            <span
                              className={`flex h-5 w-5 shrink-0 items-center justify-center rounded-full text-[11px] font-bold ${
                                isDone
                                  ? "bg-[#FACC15] text-slate-900"
                                  : item.status === "partial"
                                    ? "bg-amber-100 text-amber-800"
                                    : "border border-slate-300 bg-white text-slate-400"
                              }`}
                            >
                              {isDone ? "✓" : item.status === "partial" ? "◐" : "○"}
                            </span>
                            <div className="min-w-0">
                              <p
                                className={`truncate font-medium ${
                                  isDone
                                    ? "text-slate-900"
                                    : "text-slate-600"
                                }`}
                              >
                                {item.activity}
                              </p>
                              {item.quote && (
                                <p className="truncate text-[11px] italic text-slate-400">
                                  &ldquo;{item.quote}&rdquo;
                                </p>
                              )}
                            </div>
                          </div>
                          <span className="shrink-0 text-[10px] font-semibold uppercase text-slate-400">
                            {item.status}
                          </span>
                        </li>
                      );
                    })}
                  </ul>
                ) : (
                  <p className="mt-3 text-xs text-slate-500">
                    Daily routine tasks (sleep, eating, medicines, walk) appear here and replace older statuses automatically after each call.
                  </p>
                )}
              </div>

              {/* Segmented Indigo Pill Progress Bar ("Continue Learning" style from Design 1) */}
              <div className="mt-5 border-t border-slate-100 pt-3.5">
                <div className="mb-2 flex items-center justify-between text-xs">
                  <span className="font-semibold text-slate-800">
                    Daily Routine Completion
                  </span>
                  <span className="font-semibold text-[#2B3192]">
                    {dailyWorkPct}% Complete
                  </span>
                </div>
                <SegmentedIndigoProgress percent={dailyWorkPct} />
              </div>
            </section>

            {/* Weekly Progress Area + Wellness Dot Analytics (Sky-Blue Bento) */}
            <section className="flex flex-col justify-between rounded-[24px] border border-[#BDD6FC] bg-gradient-to-br from-[#D5E6FF] to-[#EBF3FF] p-5 lg:col-span-4">
              <div>
                <div className="flex items-center justify-between gap-2">
                  <h2 className="font-serif text-lg font-medium text-slate-900">
                    Weekly Progress &amp; Sleep
                  </h2>
                  <span className="text-[11px] font-medium text-slate-500">
                    7 days
                  </span>
                </div>

                {/* Lime Green Gradient Area Sparkline (from Design 1) */}
                <div className="mt-2.5 rounded-2xl bg-slate-50/70 p-2">
                  <svg viewBox="0 0 230 80" className="h-24 w-full overflow-visible">
                    <defs>
                      <linearGradient id="limeFill" x1="0" y1="0" x2="0" y2="1">
                        <stop offset="0%" stopColor="#72E336" stopOpacity="0.65" />
                        <stop offset="100%" stopColor="#72E336" stopOpacity="0.06" />
                      </linearGradient>
                    </defs>
                    <path d={limeAreaPath} fill="url(#limeFill)" />
                    <path
                      d={limeLinePath}
                      fill="none"
                      stroke="#55C920"
                      strokeWidth="2.5"
                      strokeLinecap="round"
                      strokeLinejoin="round"
                    />
                  </svg>
                </div>

                <p className="mt-1.5 text-[11px] font-medium text-slate-600">
                  {weeklyTracker.sleepHeadline}
                </p>
              </div>

              {/* Horizontal Dot Analytics Rows ("Skill Analytics" style from Design 1) */}
              <div className="mt-4 space-y-2.5 border-t border-slate-100 pt-3">
                <HorizontalDotMatrix
                  label="Sleep Quality (7d)"
                  percent={sleepGoodPct}
                  activeColor="#EC4899"
                />
                <HorizontalDotMatrix
                  label="Medicine Adherence"
                  percent={weeklyTracker.medsAdherencePct}
                  activeColor="#8B5CF6"
                />
                <HorizontalDotMatrix
                  label="Pain-Free Check-ins"
                  percent={weeklyTracker.painFreePct}
                  activeColor="#10B981"
                />
              </div>
            </section>

            {/* Weekly Pain Recovery + Whole Week Strip (Warm Sand Bento) */}
            <section className="flex flex-col justify-between rounded-[24px] border border-[#E7DDD0] bg-[#F5EFE6] p-5 lg:col-span-3">
              <div>
                <div className="flex items-center justify-between gap-2">
                  <h2 className="font-serif text-lg font-medium text-slate-900">
                    Pain &amp; Recovery
                  </h2>
                  <span
                    className={`rounded-full px-2.5 py-0.5 text-[10px] font-semibold ${
                      weeklyTracker.painStatus === "pain_free" ||
                      weeklyTracker.painStatus === "recovering"
                        ? "bg-emerald-50 text-emerald-700"
                        : weeklyTracker.painStatus === "ongoing"
                          ? "bg-amber-50 text-amber-700"
                          : "bg-rose-50 text-rose-700"
                    }`}
                  >
                    {weeklyTracker.painStatus === "pain_free"
                      ? "Pain-free"
                      : weeklyTracker.painStatus === "recovering"
                        ? "Recovering ✓"
                        : weeklyTracker.painStatus === "ongoing"
                          ? "Ongoing"
                          : "New pain"}
                  </span>
                </div>

                <p className="mt-2 text-xs leading-relaxed text-slate-700">
                  {weeklyTracker.painHeadline}
                </p>

                {/* 7-Day Sleep Micro Strip */}
                <div className="mt-3 grid grid-cols-7 gap-1">
                  {weeklyTracker.sleepDays.map((day) => {
                    const s = day.sleep?.toLowerCase() ?? "";
                    const cls =
                      s === "good"
                        ? "bg-emerald-100 text-emerald-800"
                        : s === "disturbed"
                          ? "bg-amber-100 text-amber-800"
                          : s === "poor"
                            ? "bg-rose-100 text-rose-800"
                            : "bg-slate-100 text-slate-400";
                    return (
                      <div
                        key={day.dateKey}
                        title={
                          day.quote
                            ? `${day.weekday}: "${day.quote}"`
                            : `${day.weekday}: ${day.sleep ?? "No log"}`
                        }
                        className={`rounded-lg py-1.5 text-center text-[10px] font-semibold ${cls}`}
                      >
                        <div>{day.weekday[0]}</div>
                        <div className="text-[9px] opacity-75">{day.dayNum}</div>
                      </div>
                    );
                  })}
                </div>
              </div>

              <div className="mt-3 space-y-1.5 border-t border-slate-100 pt-3">
                {weeklyTracker.painEntries.length > 0 ? (
                  weeklyTracker.painEntries.slice(0, 2).map((entry) => (
                    <div
                      key={entry.callId}
                      className="rounded-xl bg-slate-50 p-2 text-[11px]"
                    >
                      <span className="font-semibold text-slate-800">
                        {entry.painSites.join(", ") || "Pain check"}
                      </span>
                      {entry.quote && (
                        <p className="italic text-slate-500">&ldquo;{entry.quote}&rdquo;</p>
                      )}
                    </div>
                  ))
                ) : (
                  <p className="text-[11px] text-slate-400">
                    No pain updates recorded this week.
                  </p>
                )}
              </div>
            </section>
          </div>

          {/* 14-Day Personal Baseline & Trend Watch — Option 2: Watchlist Selector + Sky-Blue Curve */}
          {(data?.baselines?.length ?? 0) > 0 && (
            <section className="rounded-[26px] border border-[#DCD8F2] bg-white p-5 shadow-[0_14px_34px_rgba(30,27,75,0.06)]">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div>
                  <h2 className="font-serif text-lg font-medium text-slate-900">
                    14-Day Personal Baseline &amp; Trend Watch
                  </h2>
                  <p className="text-xs text-slate-500">
                    {steadyBaselinesCount} steady · {watchBaselines.length} watch ·{" "}
                    {buildingBaselinesCount} building baseline — click any signal to inspect
                  </p>
                </div>
                <button
                  type="button"
                  disabled={recomputingTrends}
                  onClick={() => void handleRecomputeTrends()}
                  className="rounded-full border border-slate-200 bg-slate-50 px-3.5 py-1.5 text-xs font-semibold text-slate-800 transition hover:bg-slate-100 disabled:opacity-50"
                >
                  {recomputingTrends ? "Recomputing..." : "Recompute 14d Trends"}
                </button>
              </div>

              {/* Nixtio-Style 3-Segment Baseline Status Bar */}
              <div
                className="mt-3 grid h-2 gap-1 rounded-full"
                style={{
                  gridTemplateColumns: `${Math.max(1, steadyBaselinesCount)}fr ${Math.max(0.4, watchBaselines.length)}fr ${Math.max(0.4, buildingBaselinesCount)}fr`,
                }}
                aria-hidden="true"
              >
                <span className="rounded-full bg-emerald-500" />
                <span className="rounded-full bg-amber-400" />
                <span className="rounded-full bg-indigo-500" />
              </div>

              <div className="mt-4 grid gap-4 lg:grid-cols-12">
                {/* Left 5 Cols: Interactive Watchlist Selector */}
                <div className="space-y-2 lg:col-span-5">
                  {(data?.baselines ?? []).map((b) => {
                    const isSelected = activeBaseline?.signal === b.signal;
                    const meta = BASELINE_META[b.signal] ?? {
                      icon: "📊",
                      category: "routine" as ReminderCategory,
                      prompt: `Check in gently with ${elderName}.`,
                    };
                    const statusLabel =
                      b.status === "watch"
                        ? "Watch"
                        : b.status === "improving"
                          ? "Improving"
                          : b.status === "steady"
                            ? "Steady"
                            : "Building";

                    return (
                      <button
                        key={b.signal}
                        type="button"
                        onClick={() => setSelectedBaselineSignal(b.signal)}
                        className={`flex w-full items-center justify-between gap-2 rounded-2xl border px-3.5 py-2.5 text-left transition ${
                          isSelected
                            ? "border-[#0B0B0D] bg-[#0B0B0D] text-white shadow-xs"
                            : b.status === "watch"
                              ? "border-amber-200 bg-amber-50/70 text-slate-900 hover:bg-amber-50"
                              : "border-slate-200/80 bg-slate-50/70 text-slate-900 hover:bg-slate-100/80"
                        }`}
                      >
                        <div className="min-w-0">
                          <p className="truncate text-xs font-semibold">
                            {meta.icon} {b.label}
                          </p>
                          <p
                            className={`text-[11px] ${
                              isSelected
                                ? "text-neutral-300"
                                : b.status === "watch"
                                  ? "text-amber-800"
                                  : "text-slate-500"
                            }`}
                          >
                            {b.sample_count} call{b.sample_count === 1 ? "" : "s"} · {statusLabel}
                          </p>
                        </div>

                        <span
                          className={`shrink-0 font-mono text-sm font-bold ${
                            isSelected
                              ? b.status === "watch"
                                ? "text-[#FDE047]"
                                : "text-white"
                              : b.status === "watch"
                                ? "text-amber-800"
                                : "text-slate-900"
                          }`}
                        >
                          {formatBaselineVal(b.recent_avg, b.unit)}
                        </span>
                      </button>
                    );
                  })}
                </div>

                {/* Right 7 Cols: Sky-Blue 14-Day Curve Card */}
                {activeBaseline && (
                  <div className="flex flex-col justify-between rounded-[24px] border border-[#BDD6FC] bg-gradient-to-br from-[#D5E6FF] via-[#E5F0FF] to-[#F3F8FF] p-5 lg:col-span-7">
                    <div>
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <span className="text-xs font-bold text-[#1E40AF]">
                          ● {activeBaseline.label} (14-Day View)
                        </span>
                        <span
                          className={`rounded-full px-3 py-0.5 text-[11px] font-bold ${
                            activeBaseline.status === "watch"
                              ? "bg-amber-100 text-amber-900"
                              : activeBaseline.status === "improving"
                                ? "bg-emerald-100 text-emerald-800"
                                : activeBaseline.status === "steady"
                                  ? "bg-white text-slate-700"
                                  : "bg-violet-100 text-violet-800"
                          }`}
                        >
                          {activeBaseline.status === "watch"
                            ? "Watch"
                            : activeBaseline.status === "improving"
                              ? "Improving"
                              : activeBaseline.status === "steady"
                                ? "Steady"
                                : `Building (${activeBaseline.sample_count}/3)`}
                        </span>
                      </div>

                      <div className="mt-2 flex flex-wrap items-baseline gap-2.5">
                        <span className="font-mono text-4xl font-bold tracking-tight text-slate-950">
                          {formatBaselineVal(activeBaseline.recent_avg, activeBaseline.unit)}
                        </span>
                        <span className="text-xs font-medium text-[#1E3A8A]">
                          recent · 14d normal{" "}
                          <strong className="font-mono">
                            {formatBaselineVal(activeBaseline.avg_14d, activeBaseline.unit)}
                          </strong>
                          {activeBaseline.spread !== null && (
                            <>
                              {" "}
                              (±
                              <span className="font-mono">
                                {activeBaseline.unit === "%"
                                  ? Math.round(activeBaseline.spread)
                                  : activeBaseline.spread.toFixed(1)}
                              </span>
                              )
                            </>
                          )}
                        </span>
                      </div>

                      {/* Real 14-Day Trend SVG Chart + Dashed Personal Baseline */}
                      <div className="mt-4 rounded-2xl bg-white/55 p-3">
                        <svg
                          viewBox="0 0 320 92"
                          className="h-28 w-full overflow-visible"
                          preserveAspectRatio="none"
                        >
                          <defs>
                            <linearGradient id="skyTrendFill" x1="0" y1="0" x2="0" y2="1">
                              <stop offset="0%" stopColor="#2563EB" stopOpacity="0.28" />
                              <stop offset="100%" stopColor="#2563EB" stopOpacity="0.02" />
                            </linearGradient>
                          </defs>

                          {baselineChart.avgY !== null && (
                            <>
                              <line
                                x1="8"
                                y1={baselineChart.avgY}
                                x2="312"
                                y2={baselineChart.avgY}
                                stroke="#64748B"
                                strokeDasharray="5 5"
                                strokeWidth="1.5"
                              />
                              <text
                                x="10"
                                y={Math.max(12, baselineChart.avgY - 5)}
                                fill="#475569"
                                fontSize="9"
                                fontWeight="600"
                              >
                                14d normal
                              </text>
                            </>
                          )}

                          <path d={baselineChart.areaPath} fill="url(#skyTrendFill)" />
                          <path
                            d={baselineChart.linePath}
                            fill="none"
                            stroke="#2563EB"
                            strokeWidth="3"
                            strokeLinecap="round"
                            strokeLinejoin="round"
                          />
                          {baselineChart.lastPoint && (
                            <circle
                              cx={baselineChart.lastPoint.x}
                              cy={baselineChart.lastPoint.y}
                              r="5"
                              fill="#0B0B0D"
                              stroke="#FFFFFF"
                              strokeWidth="2"
                            />
                          )}
                        </svg>
                        <div className="mt-1 flex justify-between text-[10px] font-medium text-slate-500">
                          <span>Older check-ins</span>
                          <span>
                            {baselineChart.pointsCount} logged call
                            {baselineChart.pointsCount === 1 ? "" : "s"}
                          </span>
                          <span>Latest</span>
                        </div>
                      </div>
                    </div>

                    {/* Noor Recommendation & 1-Tap Prompt Queue */}
                    <div className="mt-4 flex flex-wrap items-center justify-between gap-3 rounded-2xl bg-white/90 px-4 py-3 text-xs shadow-2xs">
                      <p className="min-w-0 flex-1 font-medium text-slate-800">
                        <span className="font-bold text-indigo-700">Noor:</span>{" "}
                        {activeBaseline.note}
                      </p>
                      <button
                        type="button"
                        onClick={() => {
                          const meta = BASELINE_META[activeBaseline.signal];
                          if (meta) {
                            setRemCategory(meta.category);
                            setRemInstruction(meta.prompt);
                          }
                          document
                            .getElementById("noor-script-studio")
                            ?.scrollIntoView({ behavior: "smooth", block: "center" });
                        }}
                        className="shrink-0 rounded-full bg-[#0B0B0D] px-3.5 py-1.5 text-[11px] font-semibold text-white transition hover:bg-neutral-800"
                      >
                        Queue Prompt →
                      </button>
                    </div>
                  </div>
                )}
              </div>
            </section>
          )}

          {/* Bottom Section: Action Queue (Design 2 Pill Filter & Color Cards) + Reminder Call Scheduler */}
          <div className="grid gap-4 lg:grid-cols-12">
            {/* Left 7 Cols: Weekly Emergencies + Needs/Reminders/Calls/Memories */}
            <div className="min-w-0 space-y-4 lg:col-span-7">
              {/* Red Flags & Weekly Emergencies + Elder Notes */}
              {(openAlerts.length > 0 || weeklyTracker.elderFamilyReminders.length > 0) && (
                <section className="rounded-[24px] border border-slate-200/80 bg-white p-5">
                  <div className="flex items-center justify-between gap-2">
                    <h2 className="text-sm font-bold text-slate-900">
                      Red Flags, Weekly Emergencies &amp; Notes for Family
                    </h2>
                    <span className="rounded-full bg-rose-50 px-2.5 py-0.5 text-[11px] font-semibold text-rose-700">
                      {openAlerts.length} active
                    </span>
                  </div>

                  <div className="mt-3 space-y-2">
                    {openAlerts.map((alert) => (
                      <div
                        key={alert.id}
                        className="flex flex-wrap items-center justify-between gap-2 rounded-2xl bg-rose-50/80 px-4 py-3 text-xs"
                      >
                        <div>
                          <p className="font-semibold text-rose-950">
                            {alert.message}
                          </p>
                          <p className="text-[11px] text-rose-700">
                            Alert • {formatDateTime(alert.created_at)}
                            {(alert.evidence_call_ids?.length ?? 0) > 0 &&
                              ` · ${alert.evidence_call_ids?.length} linked call(s)`}
                          </p>
                        </div>
                        <button
                          type="button"
                          disabled={busyActionId === alert.id}
                          onClick={() => handleResolveAlert(alert.id)}
                          className="rounded-full bg-white px-3 py-1 text-[11px] font-semibold text-slate-800 shadow-2xs hover:bg-slate-50"
                        >
                          {busyActionId === alert.id ? "..." : "Resolve"}
                        </button>
                      </div>
                    ))}

                    {weeklyTracker.elderFamilyReminders.slice(0, 3).map((note) => (
                      <div
                        key={note.id}
                        className="flex items-center justify-between gap-2 rounded-2xl bg-[#EAE6DC]/70 px-4 py-2.5 text-xs"
                      >
                        <div>
                          <p className="font-medium text-slate-900">{note.label}</p>
                          <p className="text-[11px] text-slate-500">
                            {formatDateTime(note.date)}
                          </p>
                        </div>
                        <span className="rounded-full bg-white px-2.5 py-0.5 text-[10px] font-semibold text-slate-700">
                          {note.kind}
                        </span>
                      </div>
                    ))}
                  </div>
                </section>
              )}

              {/* Needs / Reminders / Call History / Memories Card (Design 2 Pill Filter Style) */}
              <section className="rounded-[24px] border border-slate-200/80 bg-white p-5">
                <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 pb-3">
                  <div className="flex flex-wrap gap-1.5">
                    {(
                      [
                        ["needs", `Needs (${openNeedsCount})`],
                        ["reminders", `Reminders (${scheduledRemindersCount})`],
                        ["calls", `Calls (${filteredCalls.length})`],
                        ["memories", `Memories (${filteredMemories.length})`],
                      ] as const
                    ).map(([key, label]) => (
                      <button
                        key={key}
                        type="button"
                        onClick={() => setNavSection(key)}
                        className={`rounded-full px-3.5 py-1.5 text-xs font-semibold transition ${
                          navSection === key ||
                          (navSection === "home" && key === "needs")
                            ? "bg-[#0B0B0D] text-white"
                            : "bg-slate-100 text-slate-600 hover:bg-slate-200"
                        }`}
                      >
                        {label}
                      </button>
                    ))}
                  </div>
                </div>

                {(navSection === "home" || navSection === "needs") && (
                  <div className="mt-3">
                    <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
                      <div className="flex flex-wrap gap-1.5">
                        {(
                          [
                            ["all", "All"],
                            ["urgent", "Urgent"],
                            ["medicine", "💊 Medicines"],
                            ["repair", "🔧 Repairs"],
                            ["food_stock", "🛒 Food Stock"],
                          ] as const
                        ).map(([key, label]) => (
                          <button
                            key={key}
                            type="button"
                            onClick={() => setNeedFilter(key)}
                            className={`rounded-full px-3 py-1 text-[11px] font-medium transition ${
                              needFilter === key
                                ? "bg-slate-900 text-white"
                                : "bg-slate-100 text-slate-600 hover:bg-slate-200"
                            }`}
                          >
                            {label}
                          </button>
                        ))}
                      </div>
                      <button
                        type="button"
                        onClick={() => setShowFulfilledNeeds((v) => !v)}
                        className="text-xs font-medium text-slate-600 hover:text-slate-900"
                      >
                        {showFulfilledNeeds ? "Hide done" : "Show done"}
                      </button>
                    </div>

                    {visibleNeeds.length > 0 ? (
                      <div className="space-y-2.5">
                        {visibleNeeds.map((need) => {
                          const cat =
                            NEED_CATEGORY_META[need.category] ?? NEED_CATEGORY_META.other;
                          const isDone = need.status === "fulfilled";
                          const cardBg = isDone
                            ? "bg-slate-50 opacity-60"
                            : need.urgency === "urgent"
                              ? "bg-[#FA5520] text-white"
                              : cat.cardBg;

                          return (
                            <div
                              key={need.id}
                              className={`flex flex-wrap items-center justify-between gap-3 rounded-2xl p-4 text-xs ${cardBg}`}
                            >
                              <div>
                                <div className="flex items-center gap-2">
                                  <span className="font-bold text-sm">
                                    {cat.icon} {need.item}
                                  </span>
                                  <span
                                    className={`rounded-full px-2 py-0.5 text-[10px] font-semibold ${
                                      need.urgency === "urgent" && !isDone
                                        ? "bg-white/20 text-white"
                                        : "bg-white/80 text-slate-700"
                                    }`}
                                  >
                                    {cat.label}
                                  </span>
                                </div>
                                {need.quote && (
                                  <p
                                    className={`mt-1 italic ${
                                      need.urgency === "urgent" && !isDone
                                        ? "text-orange-100"
                                        : "text-slate-600"
                                    }`}
                                  >
                                    &ldquo;{need.quote}&rdquo;
                                  </p>
                                )}
                              </div>

                              <button
                                type="button"
                                disabled={busyActionId === need.id}
                                onClick={() => handleToggleNeedStatus(need)}
                                className="rounded-full bg-white px-3 py-1.5 text-[11px] font-semibold text-slate-900 shadow-2xs transition hover:bg-slate-50"
                              >
                                {busyActionId === need.id
                                  ? "..."
                                  : isDone
                                    ? "Reopen"
                                    : "Mark Done ↗"}
                              </button>
                            </div>
                          );
                        })}
                      </div>
                    ) : (
                      <p className="py-4 text-xs text-slate-500">
                        No open medicine, repair, or food stock requests right now.
                      </p>
                    )}
                  </div>
                )}

                {navSection === "reminders" && (
                  <div className="mt-3">
                    <div className="mb-2 flex items-center justify-between">
                      <span className="text-xs text-slate-500">
                        Scheduled instructions Saathi weaves into calls
                      </span>
                      <button
                        type="button"
                        onClick={() => setShowPastReminders((v) => !v)}
                        className="text-xs font-medium text-slate-600 hover:text-slate-900"
                      >
                        {showPastReminders ? "Hide completed" : "Show completed"}
                      </button>
                    </div>
                    {visibleReminders.length > 0 ? (
                      <div className="space-y-2">
                        {visibleReminders.map((rem) => {
                          const meta =
                            REMINDER_CATEGORY_META[rem.category] ??
                            REMINDER_CATEGORY_META.routine;
                          const isScheduled = rem.status === "scheduled";
                          return (
                            <div
                              key={rem.id}
                              className={`flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-slate-100 bg-slate-50/70 p-3.5 text-xs ${
                                !isScheduled ? "opacity-60" : ""
                              }`}
                            >
                              <div>
                                <div className="flex items-center gap-1.5">
                                  <span
                                    className={`rounded-full border px-2 py-0.5 text-[10px] font-semibold ${meta.chipClass}`}
                                  >
                                    {meta.icon} {meta.label}
                                  </span>
                                  <span className="text-[10px] text-slate-400">
                                    {rem.recurrence === "daily" ? "Daily" : "One-time"}
                                    {rem.remind_at
                                      ? ` • ⏰ ${formatDateTime(rem.remind_at)}`
                                      : ""}
                                  </span>
                                </div>
                                <p
                                  className={`mt-1 font-medium ${
                                    !isScheduled
                                      ? "line-through text-slate-400"
                                      : "text-slate-900"
                                  }`}
                                >
                                  {rem.instruction}
                                </p>
                              </div>
                              <div className="flex items-center gap-1.5">
                                {isScheduled ? (
                                  <>
                                    <Link
                                      href={`/elder?elder=${encodeURIComponent(elderName)}`}
                                      className="rounded-full bg-[#0B0B0D] px-3 py-1 text-[11px] font-semibold text-white"
                                    >
                                      Call Now
                                    </Link>
                                    <button
                                      type="button"
                                      disabled={busyActionId === rem.id}
                                      onClick={() =>
                                        handleUpdateReminderStatus(rem.id, "completed")
                                      }
                                      className="rounded-full border border-slate-200 bg-white px-3 py-1 text-[11px] font-medium text-slate-700"
                                    >
                                      Done
                                    </button>
                                  </>
                                ) : (
                                  <button
                                    type="button"
                                    disabled={busyActionId === rem.id}
                                    onClick={() =>
                                      handleUpdateReminderStatus(rem.id, "scheduled")
                                    }
                                    className="rounded-full border border-slate-200 bg-white px-3 py-1 text-[11px] text-slate-600"
                                  >
                                    Re-enable
                                  </button>
                                )}
                              </div>
                            </div>
                          );
                        })}
                      </div>
                    ) : (
                      <p className="py-4 text-xs text-slate-500">
                        No active reminders scheduled. Add one on the right panel!
                      </p>
                    )}
                  </div>
                )}

                {navSection === "calls" && (
                  <div className="mt-3 space-y-2.5">
                    {filteredCalls.length > 0 ? (
                      filteredCalls.map((call) => {
                        const quotes = Object.entries(call.evidence_quotes).filter(
                          ([, qVal]) => Boolean(qVal),
                        );
                        const moodInfo =
                          call.mood !== null && MOOD_META[call.mood]
                            ? MOOD_META[call.mood]
                            : null;
                        return (
                          <article
                            key={call.id}
                            className="rounded-2xl border border-slate-100 bg-slate-50/70 p-3.5 text-xs"
                          >
                            <div className="flex flex-wrap items-center justify-between gap-2">
                              <span className="font-medium text-slate-500">
                                {formatDateTime(call.started_at)}
                              </span>
                              <button
                                type="button"
                                onClick={() => toggleMoodDetails(call.id)}
                                className="inline-flex items-center gap-1.5 rounded-full border border-slate-200 bg-white py-0.5 pl-1 pr-2.5 font-semibold text-slate-800"
                              >
                                <NoorMoodEmoji mood={call.mood} sizeClass="h-5 w-5" />
                                <span>
                                  {moodInfo ? `${call.mood}/5` : "Mood —"} ▼
                                </span>
                              </button>
                            </div>
                            {expandedMoodIds[call.id] && (
                              <p className="mt-2 rounded-xl bg-white p-2.5 text-[11px] text-slate-600">
                                {call.mood_reason ||
                                  moodInfo?.fallbackReason ||
                                  "No mood details recorded."}
                              </p>
                            )}
                            <p className="mt-2 text-slate-800">
                              {call.summary || "No summary recorded."}
                            </p>
                            <div className="mt-2 flex flex-wrap gap-1.5 text-[11px] text-slate-600">
                              <span className="rounded-md bg-white px-2 py-0.5">
                                💊 Meds: <strong>{call.meds_taken ?? "—"}</strong>
                              </span>
                              <span className="rounded-md bg-white px-2 py-0.5">
                                😴 Sleep: <strong>{call.sleep ?? "—"}</strong>
                              </span>
                              <span className="rounded-md bg-white px-2 py-0.5">
                                🍽️ Meals: <strong>{call.meals ?? "—"}</strong>
                              </span>
                            </div>
                            {quotes.length > 0 && (
                              <div className="mt-2 border-t border-slate-200/70 pt-2 text-[11px] text-slate-500">
                                {quotes.map(([k, qVal]) => (
                                  <span key={k} className="mr-3">
                                    <strong className="capitalize">{k}:</strong> &ldquo;
                                    {qVal}&rdquo;
                                  </span>
                                ))}
                              </div>
                            )}
                          </article>
                        );
                      })
                    ) : (
                      <p className="py-4 text-xs text-slate-500">
                        No calls recorded yet.
                      </p>
                    )}
                  </div>
                )}

                {navSection === "memories" && (
                  <div className="mt-3 space-y-2">
                    {filteredMemories.length > 0 ? (
                      filteredMemories.map((memory) => (
                        <div
                          key={memory.id}
                          className="flex items-start justify-between gap-3 rounded-2xl border border-slate-100 bg-slate-50/70 p-3 text-xs"
                        >
                          <div>
                            <span className="rounded bg-violet-100 px-1.5 py-0.5 text-[10px] font-semibold uppercase text-violet-900">
                              {memory.type}
                            </span>
                            <p className="mt-1 text-slate-800">{memory.fact}</p>
                          </div>
                          <span className="shrink-0 text-[10px] text-slate-400">
                            {formatDateTime(memory.last_confirmed)}
                          </span>
                        </div>
                      ))
                    ) : (
                      <p className="py-4 text-xs text-slate-500">
                        No active memories yet.
                      </p>
                    )}
                  </div>
                )}
              </section>
            </div>

            {/* Right 5 Cols: Option A — Noor Live Script Studio */}
            <div id="noor-script-studio" className="min-w-0 space-y-4 lg:col-span-5">
              <section className="overflow-hidden rounded-[24px] border border-[#DCD8F2] bg-white p-4 shadow-[0_12px_30px_rgba(30,27,75,0.06)] sm:p-5">
                <div className="flex items-start justify-between gap-2">
                  <div className="min-w-0">
                    <h2 className="font-serif text-base font-medium text-slate-900 sm:text-lg">
                      Noor Script &amp; Reminder Studio
                    </h2>
                    <p className="mt-0.5 text-xs text-slate-500">
                      Queue gentle instructions for {elderName}&apos;s next call
                    </p>
                  </div>
                  <span className="shrink-0 rounded-full bg-[#DCFCE7] px-2.5 py-0.5 text-[11px] font-bold text-[#166534]">
                    {scheduledRemindersCount} queued
                  </span>
                </div>

                {/* Live Noor Speech Preview */}
                <div className="mt-3 flex items-start gap-2.5 rounded-2xl bg-gradient-to-br from-[#4338CA] via-[#5B4EF5] to-[#7C6FFF] p-3 text-white shadow-xs sm:gap-3 sm:p-3.5">
                  <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full border-2 border-white bg-[#FEF08A] text-xs font-extrabold text-indigo-950">
                    N
                  </div>
                  <div className="min-w-0">
                    <p className="text-[10px] font-bold uppercase tracking-wider text-indigo-100">
                      How Noor will say it aloud
                    </p>
                    <p className="mt-0.5 text-xs font-medium leading-relaxed text-white">
                      {remInstruction.trim()
                        ? `"${elderName}, pyaar se yaad dila rahi hoon — ${remInstruction.trim()}"`
                        : remCategory === "medicine"
                          ? `"${elderName}, aapki dawai aur paani samay se ho gaya na?"`
                          : remCategory === "walk"
                            ? `"${elderName}, agar tabiyat theek lage toh thodi der walk zaroor kijiyega!"`
                            : remCategory === "meal"
                              ? `"${elderName}, aaj khana aur paani achhe se liya aapne?"`
                              : remCategory === "appointment"
                                ? `"${elderName}, doctor visit ke baare mein yaad dilana tha!"`
                                : `"Type or tap a preset below — main ${elderName} se pyaar se pooch lungi."`}
                    </p>
                  </div>
                </div>

                <form onSubmit={handleCreateReminder} className="mt-4 space-y-3.5">
                  {/* Step 1: Visual Topic Pills (single horizontal rail on mobile, wrap on desktop) */}
                  <div>
                    <p className="mb-1.5 text-[11px] font-bold text-slate-600">
                      1. Choose Topic
                    </p>
                    <div className="flex w-full max-w-full gap-1.5 overflow-x-auto pb-1 sm:flex-wrap sm:overflow-visible sm:pb-0">
                      {(
                        [
                          "medicine",
                          "walk",
                          "meal",
                          "appointment",
                          "routine",
                        ] as ReminderCategory[]
                      ).map((cat) => {
                        const meta = REMINDER_CATEGORY_META[cat];
                        const active = remCategory === cat;
                        return (
                          <button
                            key={cat}
                            type="button"
                            onClick={() => setRemCategory(cat)}
                            className={`shrink-0 rounded-full px-3 py-2 text-xs font-semibold transition sm:py-1.5 sm:text-[11px] ${
                              active
                                ? "bg-[#5B4EF5] text-white shadow-2xs"
                                : "border border-slate-200 bg-slate-50 text-slate-700 hover:bg-slate-100"
                            }`}
                          >
                            {meta.icon} {meta.label}
                          </button>
                        );
                      })}
                    </div>
                  </div>

                  {/* Quick 1-Tap Presets + Instruction Input */}
                  <div>
                    <div className="mb-2 flex w-full max-w-full gap-1.5 overflow-x-auto pb-1 sm:flex-wrap sm:overflow-visible sm:pb-0">
                      {QUICK_REMINDER_PRESETS.map((preset) => (
                        <button
                          key={preset.label}
                          type="button"
                          onClick={() => {
                            setRemCategory(preset.category);
                            setRemInstruction(preset.text);
                          }}
                          className="shrink-0 rounded-full border border-indigo-200/80 bg-indigo-50/70 px-3 py-1.5 text-[11px] font-medium text-indigo-900 transition hover:bg-indigo-100 sm:px-2.5 sm:py-0.5"
                        >
                          + {preset.label}
                        </button>
                      ))}
                    </div>

                    <textarea
                      rows={2}
                      value={remInstruction}
                      onChange={(e) => setRemInstruction(e.target.value)}
                      placeholder={`Tell Noor what to remind ${elderName} (e.g. evening Vitamin D after meals)...`}
                      className="w-full rounded-2xl border border-slate-200 bg-slate-50/70 px-3.5 py-2.5 text-base text-slate-800 focus:border-[#5B4EF5] focus:bg-white focus:outline-none sm:text-xs"
                      required
                    />
                  </div>

                  {/* Step 2: 2x2 Touch Timing Grid on Mobile + Recurrence Segment */}
                  <div className="space-y-2.5">
                    <p className="text-[11px] font-bold text-slate-600">
                      2. When should Noor remind?
                    </p>
                    <div className="grid grid-cols-2 gap-1.5 sm:flex sm:flex-wrap">
                      {(
                        [
                          ["next", "Next Call"],
                          ["today_6pm", "Today 6 PM"],
                          ["tomorrow_10am", "Tomorrow 10 AM"],
                          ["custom", "Custom Date"],
                        ] as const
                      ).map(([slot, label]) => (
                        <button
                          key={slot}
                          type="button"
                          onClick={() => {
                            setRemTimeSlot(slot);
                            if (slot === "next") {
                              setRemAt("");
                            } else if (slot === "today_6pm") {
                              const dt = new Date();
                              const y = dt.getFullYear();
                              const m = String(dt.getMonth() + 1).padStart(2, "0");
                              const d = String(dt.getDate()).padStart(2, "0");
                              setRemAt(`${y}-${m}-${d}T18:00`);
                            } else if (slot === "tomorrow_10am") {
                              const dt = new Date();
                              dt.setDate(dt.getDate() + 1);
                              const y = dt.getFullYear();
                              const m = String(dt.getMonth() + 1).padStart(2, "0");
                              const d = String(dt.getDate()).padStart(2, "0");
                              setRemAt(`${y}-${m}-${d}T10:00`);
                            }
                          }}
                          className={`rounded-xl px-3 py-2 text-xs font-semibold transition sm:rounded-full sm:py-1 sm:text-[11px] ${
                            remTimeSlot === slot
                              ? "bg-[#0B0B0D] text-white"
                              : "border border-slate-200 bg-white text-slate-700 hover:bg-slate-50"
                          }`}
                        >
                          {label}
                        </button>
                      ))}
                    </div>

                    {remTimeSlot === "custom" && (
                      <input
                        type="datetime-local"
                        aria-label="Reminder call date and time"
                        value={remAt}
                        onChange={(e) => setRemAt(e.target.value)}
                        className="w-full rounded-xl border border-slate-200 bg-white px-3 py-2.5 text-base text-slate-800 focus:border-[#5B4EF5] focus:outline-none sm:py-2 sm:text-xs"
                      />
                    )}

                    <div className="grid grid-cols-2 rounded-full bg-slate-100 p-1 text-xs font-semibold">
                      {(
                        [
                          ["once", "One-time"],
                          ["daily", "Daily Repeat"],
                        ] as const
                      ).map(([mode, label]) => (
                        <button
                          key={mode}
                          type="button"
                          onClick={() => setRemRecurrence(mode)}
                          className={`rounded-full py-2 transition sm:py-1.5 ${
                            remRecurrence === mode
                              ? "bg-white text-slate-950 shadow-2xs"
                              : "text-slate-500 hover:text-slate-800"
                          }`}
                        >
                          {label}
                        </button>
                      ))}
                    </div>
                  </div>

                  <button
                    type="submit"
                    disabled={savingReminder || !remInstruction.trim()}
                    className="w-full rounded-full bg-[#0B0B0D] py-3 text-sm font-semibold text-white transition hover:bg-neutral-800 disabled:opacity-50 sm:py-2.5 sm:text-xs"
                  >
                    {savingReminder
                      ? "Queueing..."
                      : "Queue Instruction for Noor →"}
                  </button>
                </form>

                {/* Queued Reminder Cards */}
                {visibleReminders.length > 0 && (
                  <div className="mt-4 space-y-2 border-t border-slate-100 pt-3">
                    <p className="text-[11px] font-bold uppercase tracking-wide text-slate-400">
                      Queued for {elderName}&apos;s Calls
                    </p>
                    {visibleReminders.slice(0, 3).map((rem) => (
                      <div
                        key={`preview-${rem.id}`}
                        className="flex items-start justify-between gap-2.5 rounded-2xl border border-slate-100 bg-slate-50/90 px-3 py-2.5 text-xs"
                      >
                        <div className="min-w-0 flex-1">
                          <p className="line-clamp-2 font-semibold leading-snug text-slate-900">
                            {REMINDER_CATEGORY_META[rem.category]?.icon}{" "}
                            {rem.instruction}
                          </p>
                          <p className="mt-1 text-[10px] text-slate-500">
                            {rem.recurrence === "daily" ? "Daily" : "One-time"} ·{" "}
                            {rem.remind_at
                              ? formatDateTime(rem.remind_at)
                              : "Next check-in"}
                          </p>
                        </div>
                        <button
                          type="button"
                          onClick={() =>
                            handleUpdateReminderStatus(rem.id, "completed")
                          }
                          className="shrink-0 rounded-full border border-slate-200 bg-white px-3 py-1.5 text-[11px] font-semibold text-slate-700 shadow-2xs hover:bg-emerald-50 hover:text-emerald-800 sm:px-2.5 sm:py-1 sm:text-[10px]"
                        >
                          ✓ Done
                        </button>
                      </div>
                    ))}
                  </div>
                )}

                {/* Automated Outbound Call Scheduler Status & Controls */}
                <div className="mt-4 rounded-2xl border border-indigo-100 bg-indigo-50/50 p-3.5">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div>
                      <p className="text-[11px] font-bold uppercase tracking-wide text-indigo-700">
                        Automated Daily Scheduler
                      </p>
                      <p className="text-xs font-medium text-slate-800">
                        Daily slot: <span className="font-bold">{data?.elder?.call_time ?? "10:00"} IST</span>{" "}
                        · {schedulerState?.channel_mode === "twilio" ? "Phone (Twilio)" : "App Ring (+ Twilio ready)"}
                      </p>
                    </div>
                    {schedulerState?.jobs?.[0] && (
                      <span
                        className={`rounded-full px-2.5 py-0.5 text-[10px] font-bold uppercase ${
                          schedulerState.jobs[0].status === "ringing"
                            ? "bg-emerald-100 text-emerald-800"
                            : schedulerState.jobs[0].status === "answered"
                              ? "bg-sky-100 text-sky-800"
                              : schedulerState.jobs[0].status === "missed"
                                ? "bg-rose-100 text-rose-800"
                                : "bg-amber-100 text-amber-800"
                        }`}
                      >
                        {schedulerState.jobs[0].status.replace(/_/g, " ")}
                      </span>
                    )}
                  </div>

                  {schedulerNotice && (
                    <p className="mt-2 rounded-xl bg-white/90 px-2.5 py-1.5 text-[11px] font-medium text-indigo-900">
                      {schedulerNotice}
                    </p>
                  )}

                  <div className="mt-3 flex flex-wrap gap-2">
                    <button
                      type="button"
                      disabled={triggeringRing}
                      onClick={handleTriggerRingNow}
                      className="flex-1 rounded-full bg-indigo-600 px-3 py-2 text-xs font-semibold text-white transition hover:bg-indigo-700 disabled:opacity-50"
                    >
                      {triggeringRing ? "Ringing..." : `Ring ${elderName} Now`}
                    </button>
                    <button
                      type="button"
                      disabled={runningTick}
                      onClick={handleRunSchedulerTick}
                      className="rounded-full border border-indigo-200 bg-white px-3 py-2 text-xs font-semibold text-indigo-900 transition hover:bg-indigo-50 disabled:opacity-50"
                    >
                      {runningTick ? "Checking..." : "Run Tick"}
                    </button>
                  </div>

                  {/* Two-Device Pairing Sync Card */}
                  <div className="mt-3 rounded-xl border border-indigo-100 bg-white/90 p-3">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div>
                        <p className="text-[11px] font-bold uppercase tracking-wide text-slate-700">
                          Pair {elderName}&apos;s Phone
                        </p>
                        <p className="text-[11px] text-slate-500">
                          {pairingStatus?.linked_elder_devices?.length
                            ? `${pairingStatus.linked_elder_devices.length} elder device linked · calls ring only on their phone`
                            : "Generate a 6-digit code so assigned calls ring only on their phone."}
                        </p>
                      </div>
                      <button
                        type="button"
                        disabled={generatingCode}
                        onClick={handleGeneratePairingCode}
                        className="rounded-full bg-[#0B0B0D] px-3 py-1.5 text-[11px] font-semibold text-white transition hover:bg-neutral-800 disabled:opacity-50"
                      >
                        {generatingCode ? "Generating..." : "Get 6-Digit Code"}
                      </button>
                    </div>

                    {pairingStatus?.active_code && (
                      <div className="mt-2.5 flex items-center justify-between gap-2 rounded-xl border border-amber-200 bg-[#FFF9EC] px-3 py-2">
                        <div>
                          <p className="text-[10px] font-semibold uppercase text-amber-900">
                            Active Pairing Code (15 min)
                          </p>
                          <p className="font-mono text-lg font-extrabold tracking-[0.22em] text-zinc-950">
                            {pairingStatus.active_code.code.slice(0, 3)}{" "}
                            {pairingStatus.active_code.code.slice(3)}
                          </p>
                        </div>
                        <button
                          type="button"
                          onClick={() =>
                            handleCopyPairingCode(pairingStatus.active_code!.code)
                          }
                          className="rounded-full border border-amber-300 bg-white px-3 py-1 text-[11px] font-semibold text-amber-950 hover:bg-amber-50"
                        >
                          {copiedCode ? "Copied ✓" : "Copy"}
                        </button>
                      </div>
                    )}

                    {pairingStatus?.linked_elder_devices &&
                      pairingStatus.linked_elder_devices.length > 0 && (
                        <div className="mt-2 space-y-1.5">
                          {pairingStatus.linked_elder_devices.map((dev) => (
                            <div
                              key={dev.id}
                              className="flex items-center justify-between rounded-lg bg-emerald-50/80 px-2.5 py-1.5 text-[11px]"
                            >
                              <span className="font-semibold text-emerald-900">
                                ● {dev.device_label} connected
                              </span>
                              <button
                                type="button"
                                onClick={() => void handleRevokePairedDevice(dev.id)}
                                className="font-semibold text-rose-700 hover:underline"
                              >
                                Unpair
                              </button>
                            </div>
                          ))}
                        </div>
                      )}

                    {pairingNotice && (
                      <p className="mt-2 text-[11px] font-medium text-indigo-900">
                        {pairingNotice}
                      </p>
                    )}

                    {/* Family Access PIN Setup (protects switching from Elder -> Family) */}
                    <form
                      onSubmit={handleSaveFamilyPin}
                      className="mt-3 border-t border-slate-100 pt-3"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div>
                          <p className="text-[11px] font-bold uppercase tracking-wide text-slate-700">
                            🔒 Family Access PIN
                          </p>
                          <p className="text-[11px] text-slate-500">
                            {data?.elder?.has_family_pin
                              ? `PIN active — required to open ${elderName}'s Family Dashboard from Elder Mode.`
                              : `Set a 4–6 digit PIN to lock Family insights away from ${elderName}'s phone.`}
                          </p>
                        </div>
                        <span
                          className={`rounded-full px-2 py-0.5 text-[10px] font-bold ${
                            data?.elder?.has_family_pin
                              ? "bg-emerald-100 text-emerald-800"
                              : "bg-amber-100 text-amber-900"
                          }`}
                        >
                          {data?.elder?.has_family_pin ? "PIN Set ✓" : "Not Set"}
                        </span>
                      </div>

                      <div className="mt-2 flex gap-2">
                        <input
                          type="password"
                          inputMode="numeric"
                          maxLength={6}
                          value={familyPinInput}
                          onChange={(e) => {
                            setFamilyPinInput(
                              e.target.value.replace(/\D/g, "").slice(0, 6),
                            );
                            if (familyPinNotice) setFamilyPinNotice(null);
                          }}
                          placeholder={
                            data?.elder?.has_family_pin
                              ? "New PIN (4–6 digits)"
                              : "Set 4–6 digit PIN"
                          }
                          className="flex-1 rounded-xl border border-slate-200 bg-slate-50 px-3 py-1.5 font-mono text-xs font-bold tracking-widest text-slate-900 placeholder:font-sans placeholder:font-normal placeholder:tracking-normal focus:border-[#473DE0] focus:bg-white focus:outline-none"
                        />
                        <button
                          type="submit"
                          disabled={savingFamilyPin || familyPinInput.length < 4}
                          className="rounded-full bg-[#473DE0] px-3.5 py-1.5 text-[11px] font-semibold text-white transition hover:bg-[#3B32C4] disabled:opacity-50"
                        >
                          {savingFamilyPin
                            ? "Saving..."
                            : data?.elder?.has_family_pin
                              ? "Update PIN"
                              : "Save PIN"}
                        </button>
                      </div>
                      {familyPinNotice && (
                        <p className="mt-1.5 text-[11px] font-medium text-indigo-900">
                          {familyPinNotice}
                        </p>
                      )}
                    </form>
                  </div>
                </div>
              </section>
            </div>
          </div>

          {/* Sunshine-Yellow Direct Family Contact & Email Alert Strip */}
          {data?.elder && (
            <section className="flex flex-wrap items-center justify-between gap-4 rounded-[24px] border border-[#F5DA83] bg-gradient-to-r from-[#FFE99D] to-[#FFF4CA] p-4 sm:p-5">
              <div className="flex items-center gap-3">
                <ElderAvatar
                  name={data.elder.name}
                  avatarUrl={data.elder.avatar_url}
                  sizeClass="h-11 w-11 text-sm"
                />
                <div>
                  <p className="text-sm font-bold text-slate-900">
                    {data.elder.name} · Direct Family Contact &amp; Alert Channel
                  </p>
                  <p className="text-xs text-amber-950/80">
                    {data.elder.phone ? `Phone ${data.elder.phone}` : "Add phone for 1-tap calling"} ·{" "}
                    {primaryContactEmail ? `Email alerts -> ${primaryContactEmail}` : "Add Resend alert email"} ·{" "}
                    {data.elder.consent_date ? "Consent ✓" : "Consent paused"}
                  </p>
                </div>
              </div>

              <div className="flex flex-wrap items-center gap-2">
                {data.elder.phone && (
                  <a
                    href={`https://wa.me/${data.elder.phone.replace(/\D/g, "")}`}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="rounded-full bg-white px-3.5 py-1.5 text-xs font-semibold text-slate-900 shadow-2xs transition hover:bg-slate-50"
                  >
                    WhatsApp
                  </a>
                )}
                <button
                  type="button"
                  onClick={openDirectCallModal}
                  className="rounded-full bg-[#0B0B0D] px-4 py-1.5 text-xs font-semibold text-white transition hover:bg-neutral-800"
                >
                  Call / Edit Contact
                </button>
              </div>
            </section>
          )}
              </>
            )}
          </div>
        </div>
      </div>

      {/* Care Sections Quick Drawer above Mobile Taskbar */}
      {showCareDockSheet && (
        <>
          <div
            onClick={() => setShowCareDockSheet(false)}
            className="fixed inset-0 z-30 bg-slate-950/25 backdrop-blur-[1px] md:hidden"
          />
          <div className="fixed inset-x-4 bottom-24 z-40 rounded-[24px] border border-[#E4DCCD] bg-white p-4 shadow-2xl md:hidden">
            <div className="flex items-center justify-between">
              <span className="text-[11px] font-bold tracking-wider text-[#473DE0] uppercase">
                Care Sections &amp; Tools
              </span>
              <button
                type="button"
                onClick={() => setShowCareDockSheet(false)}
                aria-label="Close care menu"
                className="flex h-6 w-6 items-center justify-center rounded-full bg-slate-100 text-xs font-bold text-slate-600"
              >
                ✕
              </button>
            </div>
            <div className="mt-3 grid grid-cols-2 gap-2">
              {(
                [
                  {
                    key: "needs",
                    title: "Needs",
                    count: openNeedsCount,
                    sub: "Open items",
                    badgeClass: "text-amber-700",
                  },
                  {
                    key: "reminders",
                    title: "Reminders",
                    count: scheduledRemindersCount,
                    sub: "Noor script",
                    badgeClass: "text-[#473DE0]",
                  },
                  {
                    key: "calls",
                    title: "Call History",
                    count: filteredCalls.length,
                    sub: "Past talks",
                    badgeClass: "text-slate-600",
                  },
                  {
                    key: "memories",
                    title: "Memories",
                    count: filteredMemories.length,
                    sub: "Bio & alerts",
                    badgeClass: "text-emerald-700",
                  },
                ] as const
              ).map((item) => {
                const active = navSection === item.key;
                return (
                  <button
                    key={item.key}
                    type="button"
                    onClick={() => {
                      setNavSection(item.key);
                      setShowCareDockSheet(false);
                      window.scrollTo({ top: 0, behavior: "smooth" });
                    }}
                    className={`rounded-2xl border p-3 text-left transition ${
                      active
                        ? "border-[#473DE0] bg-[#F5F3FF]"
                        : "border-[#ECE7DF] bg-[#FAF8F4] hover:border-indigo-200"
                    }`}
                  >
                    <div className="text-xs font-bold text-slate-900">
                      {item.title}{" "}
                      <span className={item.badgeClass}>({item.count})</span>
                    </div>
                    <div className="mt-0.5 text-[11px] text-slate-500">
                      {item.sub}
                    </div>
                  </button>
                );
              })}
            </div>
            <button
              type="button"
              onClick={() => {
                setShowCareDockSheet(false);
                setShowAddElder(true);
              }}
              className="mt-2.5 w-full rounded-xl border border-dashed border-indigo-200 bg-indigo-50/60 py-2 text-xs font-semibold text-[#473DE0] transition hover:bg-indigo-100/70"
            >
              + Add New Elder Profile
            </button>
          </div>
        </>
      )}

      {/* Mobile Floating Dock (5 labeled actions + Care drawer + Switch Role) */}
      <nav className="fixed inset-x-3 bottom-3 z-40 grid grid-cols-5 items-end rounded-[26px] border border-slate-200/90 bg-white/95 px-2 py-2 shadow-xl backdrop-blur-md md:hidden">
        <button
          type="button"
          onClick={() => {
            setNavSection("home");
            setShowCareDockSheet(false);
            window.scrollTo({ top: 0, behavior: "smooth" });
          }}
          aria-label="Home"
          className={`flex flex-col items-center justify-center gap-1 rounded-2xl py-1.5 transition ${
            navSection === "home" && !showCareDockSheet
              ? "bg-violet-50 text-[#473DE0]"
              : "text-slate-600"
          }`}
        >
          <svg className="h-4 w-4" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
            <path d="M3 10.5 12 3l9 7.5V20a1 1 0 0 1-1 1h-5v-6h-6v6H4a1 1 0 0 1-1-1v-9.5Z" strokeLinecap="round" strokeLinejoin="round" />
          </svg>
          <span className="text-[10px] font-semibold leading-none">Home</span>
        </button>

        <button
          type="button"
          onClick={() => setShowCareDockSheet((prev) => !prev)}
          aria-label="Care Sections"
          className={`relative flex flex-col items-center justify-center gap-1 rounded-2xl py-1.5 transition ${
            showCareDockSheet || navSection !== "home"
              ? "bg-violet-50 text-[#473DE0]"
              : "text-slate-600"
          }`}
        >
          {openNeedsCount + scheduledRemindersCount > 0 && (
            <span className="absolute right-2.5 top-0.5 flex h-4 min-w-4 items-center justify-center rounded-full border border-white bg-rose-500 px-1 text-[9px] font-bold text-white">
              {openNeedsCount + scheduledRemindersCount}
            </span>
          )}
          <svg className="h-4 w-4" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
            <path d="M9 5H7a2 2 0 0 0-2 2v12a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V7a2 2 0 0 0-2-2h-2" strokeLinecap="round" />
            <rect x="9" y="3" width="6" height="4" rx="1" />
          </svg>
          <span className="text-[10px] font-semibold leading-none">Care</span>
        </button>

        <Link
          href={`/elder?elder=${encodeURIComponent(elderName)}`}
          aria-label="Start AI Check-in"
          className="flex flex-col items-center justify-center gap-1"
        >
          <span className="-mt-5 flex h-11 w-11 items-center justify-center rounded-full bg-gradient-to-br from-[#FF6B4A] to-[#FA5520] text-white shadow-lg ring-4 ring-white">
            <svg className="h-5 w-5" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
              <path d="M12 1a3 3 0 0 0-3 3v8a3 3 0 0 0 6 0V4a3 3 0 0 0-3-3z" />
              <path d="M19 10v2a7 7 0 0 1-14 0v-2" strokeLinecap="round" />
            </svg>
          </span>
          <span className="text-[10px] font-bold leading-none text-[#FA5520]">
            AI Check-in
          </span>
        </Link>

        <button
          type="button"
          onClick={() => {
            setShowCareDockSheet(false);
            openDirectCallModal();
          }}
          aria-label="Direct Call"
          className={`flex flex-col items-center justify-center gap-1 rounded-2xl py-1.5 transition ${
            showCallModal
              ? "bg-violet-50 text-[#473DE0]"
              : "text-slate-600"
          }`}
        >
          <svg className="h-4 w-4" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
            <path d="M22 16.92v3a2 2 0 0 1-2.18 2 19.79 19.79 0 0 1-8.63-3.07 19.5 19.5 0 0 1-6-6 19.79 19.79 0 0 1-3.07-8.67A2 2 0 0 1 4.11 2h3a2 2 0 0 1 2 1.72 12.84 12.84 0 0 0 .7 2.81 2 2 0 0 1-.45 2.11L8.09 9.91a16 16 0 0 0 6 6l1.27-1.27a2 2 0 0 1 2.11-.45 12.84 12.84 0 0 0 2.81.7A2 2 0 0 1 22 16.92z" strokeLinecap="round" strokeLinejoin="round" />
          </svg>
          <span className="text-[10px] font-semibold leading-none">Call</span>
        </button>

        <Link
          href="/?switch=1"
          aria-label="Switch Role"
          className="flex flex-col items-center justify-center gap-1 rounded-2xl py-1.5 text-slate-600 transition hover:bg-amber-50 hover:text-amber-800"
        >
          <svg className="h-4 w-4" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
            <path d="M16 3l4 4-4 4M20 7H4M8 21l-4-4 4-4M4 17h16" strokeLinecap="round" strokeLinejoin="round" />
          </svg>
          <span className="text-[10px] font-semibold leading-none">Role</span>
        </Link>
      </nav>

      {/* Add New Elder Profile Modal */}
      {showAddElder && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/40 p-4 backdrop-blur-xs">
          <div className="max-h-[90vh] w-full max-w-lg overflow-y-auto rounded-3xl border border-slate-200 bg-white p-6 shadow-xl">
            <div className="flex items-center justify-between border-b border-slate-100 pb-3">
              <h2 className="text-lg font-bold text-slate-900">
                Add Loved One&apos;s Profile
              </h2>
              <button
                type="button"
                onClick={() => setShowAddElder(false)}
                className="rounded-lg px-2 py-1 text-sm text-slate-500 hover:bg-slate-100"
              >
                ✕
              </button>
            </div>

            <form onSubmit={handleCreateElder} className="mt-4 space-y-4">
              <div className="flex items-center gap-4">
                <ElderAvatar
                  name={newName || "New"}
                  avatarUrl={newAvatarUrl}
                  sizeClass="h-16 w-16 text-lg"
                />
                <div>
                  <label className="block text-xs font-medium text-slate-600">
                    Profile Photo (optional)
                  </label>
                  <input
                    type="file"
                    accept="image/*"
                    onChange={handleNewModalPhotoChange}
                    className="mt-1 text-xs text-slate-600 file:mr-2 file:rounded-lg file:border-0 file:bg-slate-100 file:px-3 file:py-1.5 file:text-xs file:font-semibold file:text-slate-800 hover:file:bg-slate-200"
                  />
                </div>
              </div>

              <div className="grid gap-3 sm:grid-cols-2">
                <div>
                  <label className="block text-xs font-medium text-slate-600">
                    Name / How Saathi addresses them *
                  </label>
                  <input
                    type="text"
                    value={newName}
                    onChange={(e) => setNewName(e.target.value)}
                    placeholder="e.g. Papa, Dadi, Nani"
                    className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm focus:border-slate-500 focus:outline-none"
                    required
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium text-slate-600">
                    Preferred Language
                  </label>
                  <select
                    value={newLanguage}
                    onChange={(e) => setNewLanguage(e.target.value)}
                    className="mt-1 w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm"
                  >
                    <option value="Hinglish">Hinglish</option>
                    <option value="Hindi">Hindi</option>
                    <option value="English">English</option>
                  </select>
                </div>
              </div>

              <div className="grid gap-3 sm:grid-cols-3">
                <div>
                  <label className="block text-xs font-medium text-slate-600">
                    Daily Call Time
                  </label>
                  <input
                    type="time"
                    value={newCallTime}
                    onChange={(e) => setNewCallTime(e.target.value)}
                    className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium text-slate-600">
                    Your Name
                  </label>
                  <input
                    type="text"
                    value={newContactName}
                    onChange={(e) => setNewContactName(e.target.value)}
                    className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium text-slate-600">
                    Relation
                  </label>
                  <input
                    type="text"
                    value={newContactRelation}
                    onChange={(e) => setNewContactRelation(e.target.value)}
                    placeholder="son, daughter"
                    className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
                  />
                </div>
              </div>

              <div>
                <label className="block text-xs font-medium text-slate-600">
                  Family Alert Email (optional — receives urgent &amp; trend emails)
                </label>
                <input
                  type="email"
                  value={newContactEmail}
                  onChange={(e) => setNewContactEmail(e.target.value)}
                  placeholder="e.g. swarit@example.com"
                  className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
                />
              </div>

              <div>
                <label className="block text-xs font-medium text-slate-600">
                  Elder&apos;s Phone / WhatsApp Number (optional)
                </label>
                <input
                  type="tel"
                  value={newPhone}
                  onChange={(e) => setNewPhone(e.target.value)}
                  placeholder="e.g. +91 9876543210"
                  className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
                />
              </div>

              <div>
                <label className="block text-xs font-medium text-slate-600">
                  Daily Medicines (comma separated)
                </label>
                <input
                  type="text"
                  value={newMedicines}
                  onChange={(e) => setNewMedicines(e.target.value)}
                  placeholder="e.g. BP tablet (morning), Thyroid pill"
                  className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
                />
              </div>

              <div>
                <label className="block text-xs font-medium text-slate-600">
                  Interests &amp; Conversation Topics (comma separated)
                </label>
                <input
                  type="text"
                  value={newInterests}
                  onChange={(e) => setNewInterests(e.target.value)}
                  placeholder="e.g. Old Hindi songs, Gardening, Cricket"
                  className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
                />
              </div>

              <div>
                <label className="block text-xs font-medium text-slate-600">
                  Family Access PIN * (4–6 digits — required to switch from Elder Mode to Dashboard)
                </label>
                <input
                  type="password"
                  inputMode="numeric"
                  maxLength={6}
                  minLength={4}
                  value={newFamilyPin}
                  onChange={(e) =>
                    setNewFamilyPin(e.target.value.replace(/\D/g, "").slice(0, 6))
                  }
                  placeholder="e.g. 2468"
                  className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 font-mono text-sm font-bold tracking-widest"
                  required
                />
              </div>

              <label className="flex items-start gap-2.5 rounded-2xl border border-slate-200 bg-slate-50/70 p-3 text-xs text-slate-700">
                <input
                  type="checkbox"
                  checked={newConsentGranted}
                  onChange={(e) => setNewConsentGranted(e.target.checked)}
                  className="mt-0.5 h-4 w-4 rounded border-slate-300 accent-[#0B0B0D]"
                />
                <span>
                  <strong className="font-semibold text-slate-900">
                    Elder consent granted
                  </strong>{" "}
                  — confirms {newName.trim() || "the elder"} agreed to daily AI
                  check-ins with Noor, summary notes, and family safety alerts.
                </span>
              </label>

              {createElderError && (
                <p className="rounded-xl bg-rose-50 px-3 py-2 text-xs font-medium text-rose-700">
                  {createElderError}
                </p>
              )}

              <div className="flex justify-end gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => {
                    setShowAddElder(false);
                    setCreateElderError(null);
                  }}
                  className="rounded-xl border border-slate-300 px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={savingElder || !newName.trim() || newFamilyPin.length < 4}
                  className="rounded-xl bg-[#0B0B0D] px-4 py-2 text-sm font-semibold text-white hover:bg-neutral-800 disabled:opacity-50"
                >
                  {savingElder ? "Saving..." : "Create Profile"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Direct Family Call Modal */}
      {showCallModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/40 p-4 backdrop-blur-xs">
          <div className="w-full max-w-md rounded-3xl border border-slate-200 bg-white p-6 shadow-xl">
            <div className="flex items-center justify-between border-b border-slate-100 pb-3">
              <div className="flex items-center gap-3">
                <ElderAvatar
                  name={data?.elder?.name ?? elderName}
                  avatarUrl={data?.elder?.avatar_url}
                  sizeClass="h-11 w-11 text-sm"
                />
                <div>
                  <h2 className="font-serif text-lg font-medium text-slate-900">
                    Call {data?.elder?.name ?? elderName} Directly
                  </h2>
                  <p className="text-xs text-slate-500">
                    Place a personal phone, FaceTime, or WhatsApp call
                  </p>
                </div>
              </div>
              <button
                type="button"
                onClick={() => setShowCallModal(false)}
                className="rounded-lg px-2 py-1 text-sm text-slate-500 hover:bg-slate-100"
              >
                ✕
              </button>
            </div>

            {data?.elder && (
              <div className="mt-4 space-y-3">
                <form onSubmit={handleSaveElderPhone} className="space-y-1.5">
                  <label className="block text-xs font-medium text-slate-600">
                    Elder&apos;s Phone Number (include country code for WhatsApp, e.g. +91...)
                  </label>
                  <div className="flex gap-2">
                    <input
                      type="tel"
                      value={phoneInput}
                      onChange={(e) => setPhoneInput(e.target.value)}
                      placeholder="+91 9876543210"
                      className="flex-1 rounded-xl border border-slate-300 px-3 py-2 text-sm focus:border-slate-500 focus:outline-none"
                    />
                    <button
                      type="submit"
                      disabled={savingPhone}
                      className="rounded-xl bg-[#0B0B0D] px-4 py-2 text-xs font-semibold text-white hover:bg-neutral-800 disabled:opacity-50"
                    >
                      {savingPhone ? "Saving..." : "Save"}
                    </button>
                  </div>
                </form>

                <form onSubmit={handleSaveAlertEmail} className="space-y-1.5 border-t border-slate-100 pt-3">
                  <div className="flex items-center justify-between gap-2">
                    <label className="block text-xs font-medium text-slate-600">
                      Family Alert Email (Resend)
                    </label>
                    <button
                      type="button"
                      disabled={savingAlertEmail}
                      onClick={() => void handleSendTestEmail()}
                      className="text-[11px] font-semibold text-[#FF5722] hover:underline disabled:opacity-50"
                    >
                      Send Test Alert
                    </button>
                  </div>
                  <div className="flex gap-2">
                    <input
                      type="email"
                      value={alertEmailInput}
                      onChange={(e) => setAlertEmailInput(e.target.value)}
                      placeholder="family@example.com"
                      className="flex-1 rounded-xl border border-slate-300 px-3 py-2 text-sm focus:border-slate-500 focus:outline-none"
                    />
                    <button
                      type="submit"
                      disabled={savingAlertEmail}
                      className="rounded-xl border border-slate-300 bg-white px-4 py-2 text-xs font-semibold text-slate-800 hover:bg-slate-50 disabled:opacity-50"
                    >
                      {savingAlertEmail ? "..." : "Save"}
                    </button>
                  </div>
                  {emailTestNotice && (
                    <p className="text-[11px] text-slate-600">{emailTestNotice}</p>
                  )}
                </form>
              </div>
            )}

            {(() => {
              const rawPhone = (phoneInput || data?.elder?.phone || "").trim();
              const cleanTel = rawPhone.replace(/[^\d+]/g, "");
              const waDigits = rawPhone.replace(/\D/g, "");
              const hasPhone = cleanTel.length >= 6;

              return (
                <div className="mt-5 space-y-2.5">
                  {hasPhone ? (
                    <>
                      <a
                        href={`tel:${cleanTel}`}
                        className="flex w-full items-center justify-between rounded-2xl bg-emerald-600 px-4 py-3 text-sm font-semibold text-white transition hover:bg-emerald-700"
                      >
                        <span>Phone / Cellular Call</span>
                        <span className="text-xs opacity-90">{rawPhone} ↗</span>
                      </a>

                      <a
                        href={`https://wa.me/${waDigits}`}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="flex w-full items-center justify-between rounded-2xl bg-[#25D366]/15 px-4 py-3 text-sm font-semibold text-emerald-950 transition hover:bg-[#25D366]/25"
                      >
                        <span>WhatsApp Call / Message</span>
                        <span className="text-xs text-emerald-800">Open WhatsApp ↗</span>
                      </a>

                      <a
                        href={`facetime-audio:${cleanTel}`}
                        className="flex w-full items-center justify-between rounded-2xl bg-slate-100 px-4 py-3 text-sm font-semibold text-slate-800 transition hover:bg-slate-200"
                      >
                        <span>FaceTime Audio (Apple)</span>
                        <span className="text-xs text-slate-500">Launch ↗</span>
                      </a>
                    </>
                  ) : (
                    <p className="rounded-2xl border border-dashed border-slate-200 bg-slate-50 p-3.5 text-xs text-slate-600">
                      Enter and save {elderName}&apos;s phone number above to unlock 1-tap Phone, WhatsApp, and FaceTime calling.
                    </p>
                  )}

                  <div className="border-t border-slate-100 pt-3">
                    <Link
                      href={`/elder?elder=${encodeURIComponent(elderName)}`}
                      className="flex w-full items-center justify-between rounded-2xl border border-slate-200 bg-[#FAF9F5] px-4 py-2.5 text-xs font-semibold text-slate-800 hover:bg-slate-50"
                    >
                      <span>Start Automated AI Check-in (Noor)</span>
                      <span>→</span>
                    </Link>
                  </div>
                </div>
              );
            })()}
          </div>
        </div>
      )}

    </div>
  );
}
