"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { FormEvent, useEffect, useRef, useState } from "react";
import {
  IncomingCallPayload,
  IncomingCallScreen,
} from "../../components/IncomingCallScreen";
import {
  CompanionState,
  EmotionTag,
  NoorMoodEmoji,
  SaathiCompanion,
  inferLiveMoodFromMessage,
} from "../../components/SaathiCompanion";
import { SaathiBrandMark } from "../../components/SaathiBrandMark";

type ChatMessage = {
  role: "user" | "assistant";
  content: string;
};

type ElderSummary = {
  id?: string;
  name: string;
  preferred_language?: string;
  call_time?: string;
  medicines?: string[];
  avatar_url?: string | null;
  phone?: string | null;
  consent_date?: string | null;
};

type CallExtraction = {
  summary: string;
  mood: number | null;
  mood_reason?: string | null;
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

type LiveSafetyAlert = {
  triggered: boolean;
  severity: "warning" | "critical";
  category: string;
  matched_phrase: string;
  message: string;
  family_notified: boolean;
};

type IncomingCallJob = IncomingCallPayload;

const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";
const STORAGE_DEVICE_TOKEN_KEY = "saathi_device_token";
const STORAGE_ROLE_KEY = "saathi_device_role";
const STORAGE_ELDER_KEY = "saathi_device_elder";
const STORAGE_PAIRED_LABEL_KEY = "saathi_paired_label";
const SILENT_WAV_DATA_URI =
  "data:audio/wav;base64,UklGRigAAABXQVZFZm10IBIAAAABAAEARKwAAIhYAQACABAAAABkYXRhAgAAAAEA";

type QueuedAudioClip = {
  objectUrl: string;
  text: string;
  gen: number;
};

function base64ToObjectUrl(base64: string, mimeType: string): string {
  const binary = window.atob(base64);
  const bytes = new Uint8Array(binary.length);
  for (let i = 0; i < binary.length; i += 1) {
    bytes[i] = binary.charCodeAt(i);
  }
  const blob = new Blob([bytes], { type: mimeType || "audio/mpeg" });
  return URL.createObjectURL(blob);
}

function pickRecorderMimeType(): string | undefined {
  if (typeof MediaRecorder === "undefined") return undefined;
  const candidates = ["audio/webm;codecs=opus", "audio/webm", "audio/mp4"];
  return candidates.find((type) => MediaRecorder.isTypeSupported(type));
}

function PortraitCircle({
  name,
  avatarUrl,
  sizeClass = "h-10 w-10 text-xs",
}: {
  name: string;
  avatarUrl?: string | null;
  sizeClass?: string;
}) {
  const initials = name
    .trim()
    .split(/\s+/)
    .slice(0, 2)
    .map((p) => p[0]?.toUpperCase() ?? "")
    .join("");

  if (avatarUrl) {
    return (
      // eslint-disable-next-line @next/next/no-img-element
      <img
        src={avatarUrl}
        alt={`${name} portrait`}
        className={`${sizeClass} shrink-0 rounded-full object-cover ring-2 ring-white shadow-xs`}
      />
    );
  }

  return (
    <div
      className={`${sizeClass} flex shrink-0 items-center justify-center rounded-full bg-gradient-to-br from-[#DEC7FE] via-amber-100 to-rose-100 font-semibold text-slate-900 ring-2 ring-white shadow-xs`}
    >
      {initials || "E"}
    </div>
  );
}

export default function Home() {
  const router = useRouter();
  const [elderProfiles, setElderProfiles] = useState<ElderSummary[]>([
    { name: "Mummy", preferred_language: "Hinglish", call_time: "10:00" },
    { name: "Dadi", preferred_language: "Hindi", call_time: "10:30" },
  ]);
  const [elderName, setElderName] = useState<string>("Mummy");
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const [recording, setRecording] = useState(false);
  const [transcribing, setTranscribing] = useState(false);
  const [voiceEnabled, setVoiceEnabled] = useState(true);
  const [speaking, setSpeaking] = useState(false);
  const [completing, setCompleting] = useState(false);
  const [liveMood, setLiveMood] = useState<number>(4);
  const [liveEmotion, setLiveEmotion] = useState<EmotionTag>("content");
  const [liveNote, setLiveNote] = useState<string>("Ready when you are.");
  const [liveSafetyAlert, setLiveSafetyAlert] = useState<LiveSafetyAlert | null>(null);
  const [callResult, setCallResult] = useState<CompleteCallResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [grantingConsent, setGrantingConsent] = useState(false);
  const [clientHour, setClientHour] = useState<number | null>(null);
  const [incomingCall, setIncomingCall] = useState<IncomingCallJob | null>(null);
  const [deviceToken, setDeviceToken] = useState<string | null>(null);
  const [pairedLocked, setPairedLocked] = useState<boolean>(false);
  const [confirmUnpair, setConfirmUnpair] = useState<boolean>(false);

  useEffect(() => {
    const rafId = window.requestAnimationFrame(() => {
      setClientHour(new Date().getHours());
    });
    return () => window.cancelAnimationFrame(rafId);
  }, []);

  useEffect(() => {
    if (typeof window === "undefined") return;
    const storedToken = window.localStorage.getItem(STORAGE_DEVICE_TOKEN_KEY);
    if (!storedToken) return;

    let cancelled = false;
    async function verifyToken(token: string) {
      try {
        const res = await fetch(`${API_URL}/pairing/me`, {
          headers: { "X-Saathi-Device-Token": token },
        });
        if (!res.ok) return;
        const body = (await res.json()) as {
          paired: boolean;
          device_role?: string | null;
          elder_name?: string | null;
        };
        if (cancelled) return;
        if (body.paired && body.device_role === "elder" && body.elder_name) {
          setDeviceToken(token);
          setPairedLocked(true);
          setElderName(body.elder_name);
          window.localStorage.setItem(STORAGE_ROLE_KEY, "elder");
          window.localStorage.setItem(STORAGE_ELDER_KEY, body.elder_name);
        } else if (!body.paired) {
          window.localStorage.removeItem(STORAGE_DEVICE_TOKEN_KEY);
          window.localStorage.removeItem(STORAGE_PAIRED_LABEL_KEY);
          setDeviceToken(null);
          setPairedLocked(false);
        }
      } catch {
        // Keep stored token silently while offline; next poll retries
        if (!cancelled) {
          setDeviceToken(token);
          setPairedLocked(true);
        }
      }
    }

    void verifyToken(storedToken);
    return () => {
      cancelled = true;
    };
  }, []);

  const recorderRef = useRef<MediaRecorder | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const chunksRef = useRef<Blob[]>([]);
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const audioUrlRef = useRef<string | null>(null);
  const audioQueueRef = useRef<QueuedAudioClip[]>([]);
  const audioPlayingRef = useRef<boolean>(false);
  const audioUnlockedRef = useRef<boolean>(false);
  const playbackGenRef = useRef<number>(0);
  const chatAbortRef = useRef<AbortController | null>(null);
  const voiceEnabledRef = useRef<boolean>(true);
  const chatScrollContainerRef = useRef<HTMLElement | null>(null);
  const callResultRef = useRef<HTMLElement | null>(null);
  const callStartedAtRef = useRef<number | null>(null);
  const messagesRef = useRef<ChatMessage[]>([]);
  const elderNameRef = useRef<string>("Mummy");
  const savedMessageCountRef = useRef<number>(0);
  const autoSaveInFlightRef = useRef<boolean>(false);

  useEffect(() => {
    voiceEnabledRef.current = voiceEnabled;
  }, [voiceEnabled]);

  useEffect(() => {
    messagesRef.current = messages;
  }, [messages]);

  useEffect(() => {
    elderNameRef.current = elderName;
  }, [elderName]);

  function flushCallOnLeave() {
    const currentMsgs = messagesRef.current;
    const hasElderSpeech = currentMsgs.some((m) => m.role === "user");
    if (
      !hasElderSpeech ||
      autoSaveInFlightRef.current ||
      savedMessageCountRef.current >= currentMsgs.length
    ) {
      return;
    }
    autoSaveInFlightRef.current = true;
    savedMessageCountRef.current = currentMsgs.length;
    const durationSeconds = callStartedAtRef.current
      ? Math.max(1, Math.round((Date.now() - callStartedAtRef.current) / 1000))
      : null;

    void fetch(`${API_URL}/calls/complete`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      keepalive: true,
      body: JSON.stringify({
        elder_name: elderNameRef.current,
        family_contact_name: "Swarit",
        duration_seconds: durationSeconds,
        messages: currentMsgs,
      }),
    })
      .then((res) => {
        if (!res.ok) {
          savedMessageCountRef.current = 0;
        }
      })
      .catch(() => {
        savedMessageCountRef.current = 0;
      })
      .finally(() => {
        autoSaveInFlightRef.current = false;
      });
  }

  useEffect(() => {
    const handlePageHide = () => {
      flushCallOnLeave();
    };
    window.addEventListener("pagehide", handlePageHide);
    return () => {
      window.removeEventListener("pagehide", handlePageHide);
      flushCallOnLeave();
    };
  }, []);

  function primeAudioElement() {
    if (typeof window === "undefined") return;
    let audio = audioRef.current;
    if (!audio) {
      audio = new Audio();
      audio.preload = "auto";
      audioRef.current = audio;
    }
    if (!audioUnlockedRef.current) {
      audioUnlockedRef.current = true;
      audio.muted = true;
      audio.src = SILENT_WAV_DATA_URI;
      void audio
        .play()
        .then(() => {
          audio.pause();
          audio.currentTime = 0;
          audio.muted = false;
        })
        .catch(() => {
          audio.muted = false;
          audioUnlockedRef.current = false;
        });
    }
  }

  function stopAudio(options?: { abortStream?: boolean }) {
    playbackGenRef.current += 1;
    if (options?.abortStream && chatAbortRef.current) {
      chatAbortRef.current.abort();
      chatAbortRef.current = null;
    }
    if (audioRef.current) {
      audioRef.current.onended = null;
      audioRef.current.onerror = null;
      audioRef.current.pause();
      audioRef.current.removeAttribute("src");
      audioRef.current.load();
    }
    if (audioUrlRef.current) {
      URL.revokeObjectURL(audioUrlRef.current);
      audioUrlRef.current = null;
    }
    while (audioQueueRef.current.length > 0) {
      const queued = audioQueueRef.current.shift();
      if (queued) {
        URL.revokeObjectURL(queued.objectUrl);
      }
    }
    audioPlayingRef.current = false;
    if (typeof window !== "undefined" && "speechSynthesis" in window) {
      window.speechSynthesis.cancel();
    }
    setSpeaking(false);
  }

  useEffect(() => {
    const queuedClips = audioQueueRef.current;
    return () => {
      if (recorderRef.current && recorderRef.current.state === "recording") {
        recorderRef.current.stop();
      }
      streamRef.current?.getTracks().forEach((t) => t.stop());
      if (chatAbortRef.current) {
        chatAbortRef.current.abort();
        chatAbortRef.current = null;
      }
      if (audioRef.current) {
        audioRef.current.onended = null;
        audioRef.current.onerror = null;
        audioRef.current.pause();
        audioRef.current = null;
      }
      if (audioUrlRef.current) {
        URL.revokeObjectURL(audioUrlRef.current);
        audioUrlRef.current = null;
      }
      while (queuedClips.length > 0) {
        const queued = queuedClips.shift();
        if (queued) {
          URL.revokeObjectURL(queued.objectUrl);
        }
      }
      if (typeof window !== "undefined" && "speechSynthesis" in window) {
        window.speechSynthesis.cancel();
      }
    };
  }, []);

  useEffect(() => {
    const el = chatScrollContainerRef.current;
    if (el) {
      el.scrollTo({ top: el.scrollHeight, behavior: "smooth" });
    }
  }, [messages, loading, transcribing, speaking]);

  useEffect(() => {
    let cancelled = false;
    const paramElder =
      typeof window !== "undefined"
        ? new URLSearchParams(window.location.search).get("elder")?.trim()
        : null;

    async function loadElders() {
      let loaded: ElderSummary[] = [
        { name: "Mummy", preferred_language: "Hinglish", call_time: "10:00" },
        { name: "Dadi", preferred_language: "Hindi", call_time: "10:30" },
      ];
      try {
        const res = await fetch(`${API_URL}/dashboard/elders`);
        if (res.ok) {
          const rows = (await res.json()) as ElderSummary[];
          if (rows.length > 0) {
            loaded = rows;
          }
        }
      } catch {
        // Keep default elder list when backend/DB is offline
      }
      if (
        paramElder &&
        !loaded.some((p) => p.name.toLowerCase() === paramElder.toLowerCase())
      ) {
        loaded = [...loaded, { name: paramElder }];
      }
      if (!cancelled) {
        setElderProfiles(loaded);
        if (paramElder) {
          const match = loaded.find(
            (p) => p.name.toLowerCase() === paramElder.toLowerCase(),
          );
          setElderName(match?.name ?? paramElder);
        } else if (loaded.length > 0) {
          setElderName((prev) =>
            loaded.some((p) => p.name.toLowerCase() === prev.toLowerCase())
              ? prev
              : loaded[0].name,
          );
        }
      }
    }

    void loadElders();
    return () => {
      cancelled = true;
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

  function playNextQueuedClip(gen: number) {
    if (gen !== playbackGenRef.current || !voiceEnabledRef.current) {
      while (audioQueueRef.current.length > 0) {
        const dropped = audioQueueRef.current.shift();
        if (dropped) URL.revokeObjectURL(dropped.objectUrl);
      }
      audioPlayingRef.current = false;
      setSpeaking(false);
      return;
    }

    const nextClip = audioQueueRef.current.shift();
    if (!nextClip) {
      audioPlayingRef.current = false;
      setSpeaking(false);
      return;
    }

    if (audioUrlRef.current) {
      URL.revokeObjectURL(audioUrlRef.current);
      audioUrlRef.current = null;
    }

    let audio = audioRef.current;
    if (!audio) {
      audio = new Audio();
      audio.preload = "auto";
      audioRef.current = audio;
    }
    audio.muted = false;
    audioUrlRef.current = nextClip.objectUrl;
    audioPlayingRef.current = true;
    setSpeaking(true);

    const advance = () => {
      if (audioUrlRef.current === nextClip.objectUrl) {
        URL.revokeObjectURL(nextClip.objectUrl);
        audioUrlRef.current = null;
      }
      if (gen !== playbackGenRef.current) {
        audioPlayingRef.current = false;
        setSpeaking(false);
        return;
      }
      playNextQueuedClip(gen);
    };

    audio.onended = advance;
    audio.onerror = advance;
    audio.src = nextClip.objectUrl;
    void audio.play().catch((err) => {
      if (gen !== playbackGenRef.current) return;
      setError(
        err instanceof Error
          ? `Voice playback fallback (${err.message})`
          : "Voice playback fallback",
      );
      fallbackBrowserSpeak(nextClip.text);
      advance();
    });
  }

  function enqueueAudioClip(objectUrl: string, text: string, gen: number) {
    if (gen !== playbackGenRef.current || !voiceEnabledRef.current) {
      URL.revokeObjectURL(objectUrl);
      return;
    }
    audioQueueRef.current.push({ objectUrl, text, gen });
    if (!audioPlayingRef.current) {
      playNextQueuedClip(gen);
    }
  }

  async function speakReply(text: string) {
    if (!voiceEnabledRef.current) return;
    stopAudio();
    const gen = playbackGenRef.current;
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

      const audioBlob = await response.blob();
      const url = URL.createObjectURL(audioBlob);
      enqueueAudioClip(url, text, gen);
    } catch (err) {
      if (gen !== playbackGenRef.current) return;
      setSpeaking(false);
      setError(
        err instanceof Error
          ? `Voice playback fallback (${err.message})`
          : "Voice playback fallback",
      );
      fallbackBrowserSpeak(text);
    }
  }

  async function syncAiEmotion(conversation: ChatMessage[]) {
    if (conversation.length === 0) return;
    try {
      const res = await fetch(`${API_URL}/calls/emotion`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          elder_name: elderName,
          messages: conversation,
        }),
      });
      if (!res.ok) return;
      const data = (await res.json()) as {
        mood: number;
        emotion: EmotionTag;
        note: string;
      };
      setLiveMood(data.mood);
      setLiveEmotion(data.emotion);
      if (data.note) setLiveNote(data.note);
    } catch {
      // Keep client heuristic reaction seamlessly if emotion call fails
    }
  }

  async function sendToSaathiLegacy(nextMessages: ChatMessage[], localHour: number, localTimeLabel: string) {
    const response = await fetch(`${API_URL}/chat`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        elder_name: elderName,
        family_contact_name: "Swarit",
        messages: nextMessages,
        local_hour: localHour,
        local_time_label: localTimeLabel,
      }),
    });

    const data = await response.json();
    if (!response.ok) {
      throw new Error(data.detail || `Request failed (${response.status})`);
    }

    const withReply: ChatMessage[] = [
      ...nextMessages,
      { role: "assistant", content: data.reply },
    ];
    setMessages(withReply);
    if (data.safety_alert?.triggered) {
      setLiveSafetyAlert(data.safety_alert as LiveSafetyAlert);
      setLiveMood(1);
      setLiveEmotion("pain");
      setLiveNote("Urgent care alert triggered.");
    }
    if (data.should_end_call) {
      setLiveNote("Saying goodbye & saving call notes...");
      void saveCallData(withReply, { stopPlayback: false });
    }
    setLoading(false);
    await speakReply(data.reply);
  }

  async function sendToSaathi(nextMessages: ChatMessage[]) {
    stopAudio({ abortStream: true });
    const streamGen = playbackGenRef.current;
    const controller = new AbortController();
    chatAbortRef.current = controller;

    setLoading(true);
    setError(null);

    if (nextMessages.length > 0) {
      void syncAiEmotion(nextMessages);
    }
    if (callStartedAtRef.current === null) {
      callStartedAtRef.current = Date.now();
    }

    const now = new Date();
    const localHour = now.getHours();
    const localTimeLabel = now.toLocaleTimeString([], {
      hour: "numeric",
      minute: "2-digit",
    });

    let streamedText = "";
    let receivedAnyDelta = false;
    let queuedAudioClips = 0;

    try {
      const response = await fetch(`${API_URL}/chat/stream`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        signal: controller.signal,
        body: JSON.stringify({
          elder_name: elderName,
          family_contact_name: "Swarit",
          messages: nextMessages,
          local_hour: localHour,
          local_time_label: localTimeLabel,
          include_audio: voiceEnabledRef.current,
        }),
      });

      if (!response.ok) {
        let detail = `Request failed (${response.status})`;
        try {
          const errBody = await response.json();
          if (errBody?.detail) detail = String(errBody.detail);
        } catch {
          // ignore non-JSON error body
        }
        throw new Error(detail);
      }

      if (!response.body) {
        await sendToSaathiLegacy(nextMessages, localHour, localTimeLabel);
        return;
      }

      const reader = response.body.getReader();
      const decoder = new TextDecoder();
      let sseBuffer = "";
      let shouldEndAfterDone = false;
      let doneReply: string | null = null;

      while (true) {
        const { value, done } = await reader.read();
        if (done) break;
        if (streamGen !== playbackGenRef.current) return;

        sseBuffer += decoder.decode(value, { stream: true });
        let sepIndex = sseBuffer.indexOf("\n\n");
        while (sepIndex !== -1) {
          const rawBlock = sseBuffer.slice(0, sepIndex);
          sseBuffer = sseBuffer.slice(sepIndex + 2);
          sepIndex = sseBuffer.indexOf("\n\n");

          let eventName = "message";
          const dataLines: string[] = [];
          for (const line of rawBlock.split("\n")) {
            if (line.startsWith("event:")) {
              eventName = line.slice(6).trim();
            } else if (line.startsWith("data:")) {
              dataLines.push(line.slice(5).trim());
            }
          }
          if (dataLines.length === 0) continue;

          const evt = JSON.parse(dataLines.join("\n")) as Record<string, unknown>;
          if (eventName === "meta") {
            const safetyAlert = evt.safety_alert as LiveSafetyAlert | null | undefined;
            if (safetyAlert?.triggered) {
              setLiveSafetyAlert(safetyAlert);
              setLiveMood(1);
              setLiveEmotion("pain");
              setLiveNote("Urgent care alert triggered.");
            }
            if (evt.should_end_call) {
              shouldEndAfterDone = true;
            }
          } else if (eventName === "delta") {
            const token = typeof evt.text === "string" ? evt.text : "";
            if (token) {
              if (!receivedAnyDelta) {
                receivedAnyDelta = true;
                setLoading(false);
              }
              streamedText += token;
              setMessages([
                ...nextMessages,
                { role: "assistant", content: streamedText },
              ]);
            }
          } else if (eventName === "audio") {
            const b64 = typeof evt.audio_b64 === "string" ? evt.audio_b64 : "";
            const mime = typeof evt.mime_type === "string" ? evt.mime_type : "audio/mpeg";
            const sentenceText = typeof evt.text === "string" ? evt.text : "";
            if (b64 && voiceEnabledRef.current && streamGen === playbackGenRef.current) {
              const url = base64ToObjectUrl(b64, mime);
              queuedAudioClips += 1;
              enqueueAudioClip(url, sentenceText, streamGen);
            }
          } else if (eventName === "tts_error") {
            const fallbackText = typeof evt.text === "string" ? evt.text : "";
            if (fallbackText && voiceEnabledRef.current && streamGen === playbackGenRef.current) {
              try {
                const ttsRes = await fetch(`${API_URL}/tts`, {
                  method: "POST",
                  headers: { "Content-Type": "application/json" },
                  body: JSON.stringify({ text: fallbackText, language_code: "hi-IN" }),
                });
                if (ttsRes.ok) {
                  const blob = await ttsRes.blob();
                  queuedAudioClips += 1;
                  enqueueAudioClip(URL.createObjectURL(blob), fallbackText, streamGen);
                } else {
                  fallbackBrowserSpeak(fallbackText);
                }
              } catch {
                fallbackBrowserSpeak(fallbackText);
              }
            }
          } else if (eventName === "done") {
            doneReply = typeof evt.reply === "string" ? evt.reply : streamedText;
            if (evt.should_end_call) {
              shouldEndAfterDone = true;
            }
          } else if (eventName === "error") {
            throw new Error(String(evt.detail || "Streaming error"));
          }
        }
      }

      if (streamGen !== playbackGenRef.current) return;

      const finalReply = (doneReply ?? streamedText).trim();
      const finalMessages: ChatMessage[] = finalReply
        ? [...nextMessages, { role: "assistant", content: finalReply }]
        : nextMessages;
      if (finalReply) {
        setMessages(finalMessages);
      }
      if (shouldEndAfterDone && finalReply) {
        setLiveNote("Saying goodbye & saving call notes...");
        void saveCallData(finalMessages, { stopPlayback: false });
      }
      if (finalReply && voiceEnabledRef.current && queuedAudioClips === 0) {
        await speakReply(finalReply);
      }
    } catch (err) {
      if (err instanceof DOMException && err.name === "AbortError") {
        return;
      }
      if (!receivedAnyDelta && err instanceof TypeError) {
        try {
          await sendToSaathiLegacy(nextMessages, localHour, localTimeLabel);
          return;
        } catch (fallbackErr) {
          setError(
            fallbackErr instanceof Error
              ? fallbackErr.message
              : "Failed to reach backend",
          );
          return;
        }
      }
      setError(err instanceof Error ? err.message : "Failed to reach backend");
    } finally {
      if (chatAbortRef.current === controller) {
        chatAbortRef.current = null;
      }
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
          data.detail || `Transcription failed (${response.status})`,
        );
      }

      const transcript = (data.transcript || "").trim();
      if (!transcript) {
        setError("Could not hear clearly. Please try speaking again.");
        return;
      }

      const instant = inferLiveMoodFromMessage(transcript, liveMood);
      setLiveMood(instant.mood);
      setLiveEmotion(instant.emotion);
      setLiveNote(instant.note);

      const updated: ChatMessage[] = [
        ...messages,
        { role: "user", content: transcript },
      ];
      setMessages(updated);
      await sendToSaathi(updated);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to transcribe audio",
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

    stopAudio({ abortStream: true });
    primeAudioElement();
    setError(null);
    setLiveNote(`Listening closely to ${elderName}...`);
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
          ? `Microphone error: ${err.message}`
          : "Could not access microphone",
      );
    }
  }

  async function saveCallData(
    targetMessages: ChatMessage[],
    options?: { stopPlayback?: boolean; targetElderName?: string },
  ) {
    if (
      targetMessages.length === 0 ||
      autoSaveInFlightRef.current ||
      savedMessageCountRef.current >= targetMessages.length
    ) {
      return;
    }
    if (options?.stopPlayback !== false) {
      stopAudio();
    }
    autoSaveInFlightRef.current = true;
    setCompleting(true);
    setError(null);
    const durationSeconds = callStartedAtRef.current
      ? Math.max(1, Math.round((Date.now() - callStartedAtRef.current) / 1000))
      : null;

    try {
      const response = await fetch(`${API_URL}/calls/complete`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          elder_name: options?.targetElderName ?? elderName,
          family_contact_name: "Swarit",
          duration_seconds: durationSeconds,
          messages: targetMessages,
        }),
      });
      const data = await response.json();
      if (!response.ok) {
        throw new Error(data.detail || `Failed to save call (${response.status})`);
      }
      savedMessageCountRef.current = targetMessages.length;
      setCallResult(data);
      if (typeof data?.extraction?.mood === "number") {
        setLiveMood(data.extraction.mood);
      }
      if (data?.extraction?.mood_reason) {
        setLiveNote(data.extraction.mood_reason);
      }
      window.requestAnimationFrame(() => {
        callResultRef.current?.scrollIntoView({
          behavior: "smooth",
          block: "nearest",
        });
      });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save call");
    } finally {
      autoSaveInFlightRef.current = false;
      setCompleting(false);
    }
  }

  function handleStartCall() {
    primeAudioElement();
    if (
      messages.some((m) => m.role === "user") &&
      savedMessageCountRef.current < messages.length &&
      !autoSaveInFlightRef.current
    ) {
      void saveCallData(messages, { stopPlayback: true, targetElderName: elderName });
    }
    callStartedAtRef.current = Date.now();
    savedMessageCountRef.current = 0;
    setMessages([]);
    setCallResult(null);
    setLiveSafetyAlert(null);
    setLiveMood(4);
    setLiveEmotion("content");
    setLiveNote(`Saying hello to ${elderName}...`);
    void sendToSaathi([]);
  }

  async function handleAnswerIncomingCall() {
    if (!incomingCall) return;
    const targetJob = incomingCall;
    primeAudioElement();
    setIncomingCall(null);
    void fetch(`${API_URL}/scheduler/jobs/${encodeURIComponent(targetJob.id)}/answer`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({}),
    }).catch(() => undefined);
    if (targetJob.reminder_instruction) {
      setLiveNote(`Reminder check: ${targetJob.reminder_instruction}`);
    }
    handleStartCall();
  }

  async function handleDismissIncomingCall() {
    if (!incomingCall) return;
    const targetJob = incomingCall;
    setIncomingCall(null);
    await fetch(`${API_URL}/scheduler/jobs/${encodeURIComponent(targetJob.id)}/dismiss`, {
      method: "POST",
    }).catch(() => undefined);
  }

  async function handleCompleteCall() {
    await saveCallData(messages, { stopPlayback: true });
  }

  async function handleGrantConsent() {
    if (!activeProfile?.id) return;
    setGrantingConsent(true);
    setError(null);
    try {
      const res = await fetch(`${API_URL}/dashboard/elders/${activeProfile.id}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ consent_granted: true }),
      });
      const body = await res.json();
      if (!res.ok) {
        throw new Error(body.detail || "Could not record consent");
      }
      setElderProfiles((prev) =>
        prev.map((p) =>
          p.id === activeProfile.id
            ? { ...p, consent_date: body.consent_date ?? new Date().toISOString() }
            : p,
        ),
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not record consent");
    } finally {
      setGrantingConsent(false);
    }
  }

  function handleInputChange(val: string) {
    setInput(val);
    if (val.trim().length >= 5) {
      const preview = inferLiveMoodFromMessage(val, liveMood);
      if (preview.emotion !== "calm") {
        setLiveMood(preview.mood);
        setLiveEmotion(preview.emotion);
      }
    }
  }

  function handleSubmit(e: FormEvent) {
    e.preventDefault();
    primeAudioElement();
    const trimmed = input.trim();
    if (!trimmed || loading || transcribing) return;

    const instant = inferLiveMoodFromMessage(trimmed, liveMood);
    setLiveMood(instant.mood);
    setLiveEmotion(instant.emotion);
    setLiveNote(instant.note);

    const updated: ChatMessage[] = [
      ...messages,
      { role: "user", content: trimmed },
    ];
    setMessages(updated);
    setInput("");
    void sendToSaathi(updated);
  }

  const busy = loading || transcribing || completing;
  const companionState: CompanionState = recording
    ? "listening"
    : transcribing || loading
      ? "thinking"
      : speaking
        ? "speaking"
        : "idle";
  const activeProfile = elderProfiles.find(
    (p) => p.name.toLowerCase() === elderName.toLowerCase(),
  );
  const consentMissing = Boolean(
    activeProfile?.id && activeProfile.consent_date === null,
  );
  const activeIncomingCall =
    incomingCall && incomingCall.elder_name.toLowerCase() === elderName.toLowerCase()
      ? incomingCall
      : null;

  useEffect(() => {
    if (!elderName || messages.length > 0 || loading || completing || consentMissing) {
      return;
    }
    let cancelled = false;

    async function pollIncomingRing() {
      try {
        const headers: Record<string, string> = {};
        if (deviceToken) {
          headers["X-Saathi-Device-Token"] = deviceToken;
        }
        const res = await fetch(
          `${API_URL}/scheduler/ringing?elder_name=${encodeURIComponent(elderName)}`,
          { headers },
        );
        if (!res.ok) return;
        const payload = (await res.json()) as {
          ringing: boolean;
          job?: IncomingCallJob | null;
        };
        if (cancelled) return;
        if (payload.ringing && payload.job) {
          setIncomingCall(payload.job);
        } else {
          setIncomingCall(null);
        }
      } catch {
        // Ignore transient offline polls
      }
    }

    void pollIncomingRing();
    const timerId = window.setInterval(() => {
      void pollIncomingRing();
    }, 2500);
    return () => {
      cancelled = true;
      window.clearInterval(timerId);
    };
  }, [elderName, deviceToken, messages.length, loading, completing, consentMissing]);

  const liveStatusText = recording
    ? `Listening to ${elderName}...`
    : transcribing
      ? "Transcribing voice note..."
      : loading
        ? "Composing warm reply..."
        : speaking
          ? "Speaking aloud..."
          : messages.length > 0
            ? "Check-in active"
            : "Ready for check-in";

  const timeFocusMeta =
    clientHour === null
      ? { title: "Daily Check-in", subtitle: "Sleep, meals & routine" }
      : clientHour < 12
        ? { title: "Morning Focus", subtitle: "Nashta & morning walk" }
        : clientHour < 16
          ? { title: "Afternoon Focus", subtitle: "Lunch & daytime rest" }
          : clientHour < 19
            ? { title: "Evening Focus", subtitle: "Chai & afternoon check" }
            : { title: "Night Focus", subtitle: "Dinner & whole-day chat" };

  return (
    <div className="min-h-screen bg-[#EAECF2] px-3 py-4 text-slate-900 sm:px-6 sm:py-6">
      <main className="mx-auto flex max-w-6xl flex-col rounded-[32px] bg-gradient-to-br from-[#4338CA] via-[#5B4EF5] to-[#D8D0FF] p-4 shadow-[0_28px_70px_rgba(30,27,75,0.22)] sm:p-6">
        {/* Top Sanctuary Navigation */}
        <header className="mb-5 flex flex-wrap items-center justify-between gap-4 text-white">
          <div className="min-w-0 max-w-full">
            <SaathiBrandMark
              surface="violet"
              asHeading
              titleSuffix="Voice Companion"
              subtitle="AI Companion · प्यार से बात · Summarized privately for family care"
            />
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <a
              href="tel:112"
              className="inline-flex items-center gap-1.5 rounded-full bg-rose-100 px-3.5 py-1.5 text-xs font-bold text-rose-900 shadow-2xs transition hover:bg-rose-200"
            >
              Emergency · 112
            </a>
          </div>
        </header>

        {error && (
          <div className="mb-4 rounded-2xl border border-rose-300/60 bg-rose-950/70 px-4 py-3 text-xs text-rose-100">
            {error}
          </div>
        )}

        {activeIncomingCall && messages.length === 0 && (
          <IncomingCallScreen
            call={activeIncomingCall}
            elderName={elderName}
            onAnswer={handleAnswerIncomingCall}
            onDecline={handleDismissIncomingCall}
          />
        )}

        {/* Two-Column Split Sanctuary: Vivid Noor Stage Left + Overlapping Floating Dialogue Sheet Right */}
        <div className="grid gap-5 lg:grid-cols-12 lg:items-stretch">
          {/* Character Stage (Static on mobile so it never covers dialogue buttons; sticky on desktop) */}
          <aside className="flex flex-col items-center justify-between rounded-[28px] border border-white/25 bg-white/15 p-4 text-white backdrop-blur-md lg:sticky lg:top-6 lg:col-span-5 lg:self-start lg:p-5">
            <div className="flex w-full items-center justify-between gap-2">
              <div className="flex items-center gap-2.5">
                <PortraitCircle
                  name={elderName}
                  avatarUrl={activeProfile?.avatar_url}
                  sizeClass="h-10 w-10 text-xs"
                />
                <div>
                  <p className="text-xs font-semibold text-white">
                    With {elderName}
                  </p>
                  <p className="text-[11px] text-indigo-100">{liveStatusText}</p>
                </div>
              </div>

              <span className="inline-flex items-center gap-1.5 rounded-full bg-white/95 py-0.5 pl-1 pr-2.5 text-[11px] font-semibold capitalize text-slate-900 shadow-xs">
                <NoorMoodEmoji mood={liveMood} sizeClass="h-5 w-5" />
                {liveEmotion} · {liveMood}/5
              </span>
            </div>

            {/* Large Interactive Noor Companion (exact character untouched) */}
            <div className="my-1.5 flex flex-col items-center py-1 lg:my-2 lg:py-2">
              <SaathiCompanion
                mood={liveMood}
                emotion={liveEmotion}
                emotionNote={liveNote}
                state={companionState}
                elderName={elderName}
                sizeClass="h-36 w-36 sm:h-48 sm:w-48 lg:h-60 lg:w-60"
                showBadge
              />
            </div>

            {/* Time-of-Day & Routine Tiles */}
            <div className="mb-3 grid w-full grid-cols-2 gap-2.5">
              <div className="rounded-2xl border border-white/20 bg-white/15 px-3 py-2.5 text-left backdrop-blur-xs">
                <p className="text-[10px] font-semibold uppercase tracking-wide text-indigo-100">
                  {timeFocusMeta.title}
                </p>
                <p className="mt-0.5 text-xs font-semibold text-white">
                  {timeFocusMeta.subtitle}
                </p>
              </div>
              <div className="rounded-2xl border border-white/20 bg-white/15 px-3 py-2.5 text-left backdrop-blur-xs">
                <p className="text-[10px] font-semibold uppercase tracking-wide text-indigo-100">
                  Daily Medicines
                </p>
                <p className="mt-0.5 truncate text-xs font-semibold text-white">
                  {activeProfile?.medicines?.length
                    ? activeProfile.medicines.join(", ")
                    : "Gentle med check"}
                </p>
              </div>
            </div>

            {/* Emotion Meter Bar */}
            <div className="w-full rounded-2xl bg-white/90 px-4 py-2.5 text-slate-700 shadow-xs">
              <div className="flex items-center justify-between text-[11px] font-medium text-slate-600">
                <span>Emotional resonance</span>
                <div className="flex items-center gap-1.5">
                  {[
                    { m: 1, title: "Care & Support" },
                    { m: 2, title: "Gentle Comfort" },
                    { m: 3, title: "Steady" },
                    { m: 4, title: "Doing Well" },
                    { m: 5, title: "Cheerful" },
                  ].map((dot) => (
                    <button
                      key={dot.m}
                      type="button"
                      title={dot.title}
                      onClick={() => {
                        setLiveMood(dot.m);
                        setLiveEmotion(
                          dot.m === 5
                            ? "joyful"
                            : dot.m === 4
                              ? "content"
                              : dot.m === 3
                                ? "calm"
                                : dot.m === 2
                                  ? "lonely"
                                  : "pain",
                        );
                      }}
                      className={`h-2.5 rounded-full transition-all ${
                        liveMood === dot.m
                          ? "w-6 bg-[#0B0B0D]"
                          : "w-2.5 bg-slate-300 hover:bg-slate-400"
                      }`}
                    />
                  ))}
                </div>
              </div>
            </div>
          </aside>

          {/* Right Column: Floating Crisp White Dialogue Sheet */}
          <div className="flex h-[560px] flex-col overflow-hidden rounded-[28px] border border-white/90 bg-white shadow-[0_24px_60px_rgba(15,23,42,0.16)] lg:col-span-7 lg:h-[620px]">
            {/* Chat Header Controls */}
            <div className="flex flex-wrap items-center justify-between gap-3 border-b border-stone-100 bg-[#FAF9F5] px-5 py-3.5">
              <div className="flex items-center gap-2.5">
                {pairedLocked ? (
                  <div className="flex items-center gap-2">
                    <span className="font-serif text-lg font-medium text-slate-900">
                      {elderName}
                    </span>
                    <span className="rounded-full bg-emerald-100 px-2.5 py-0.5 text-[10px] font-bold text-emerald-800">
                      ● Paired
                    </span>
                  </div>
                ) : (
                  <select
                    aria-label="Elder profile"
                    value={elderName}
                    onChange={(e) => {
                      const nextElder = e.target.value;
                      if (
                        messages.some((m) => m.role === "user") &&
                        savedMessageCountRef.current < messages.length &&
                        !autoSaveInFlightRef.current
                      ) {
                        void saveCallData(messages, {
                          stopPlayback: true,
                          targetElderName: elderName,
                        });
                      }
                      callStartedAtRef.current = null;
                      savedMessageCountRef.current = 0;
                      setMessages([]);
                      setCallResult(null);
                      setLiveSafetyAlert(null);
                      setElderName(nextElder);
                    }}
                    disabled={busy || recording}
                    className="bg-transparent font-serif text-lg font-medium text-slate-900 focus:outline-none disabled:opacity-60"
                  >
                    {elderProfiles.map((p) => (
                      <option key={p.name} value={p.name}>
                        {p.name}
                      </option>
                    ))}
                  </select>
                )}
                <span
                  className={`inline-block h-2 w-2 rounded-full ${
                    recording
                      ? "animate-ping bg-[#FA5520]"
                      : speaking || loading
                        ? "animate-pulse bg-emerald-500"
                        : messages.length > 0
                          ? "bg-emerald-500"
                          : "bg-stone-300"
                  }`}
                />
              </div>

              <div className="flex flex-wrap items-center gap-2">
                <button
                  type="button"
                  onClick={() => {
                    const next = !voiceEnabled;
                    setVoiceEnabled(next);
                    if (!next) stopAudio();
                  }}
                  className="inline-flex items-center gap-1.5 rounded-full border border-stone-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 transition hover:bg-stone-50"
                >
                  <svg className="h-3.5 w-3.5" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8">
                    {voiceEnabled ? (
                      <>
                        <polygon points="11 5 6 9 2 9 2 15 6 15 11 19 11 5" strokeLinejoin="round" />
                        <path d="M15.54 8.46a5 5 0 0 1 0 7.07" strokeLinecap="round" />
                      </>
                    ) : (
                      <>
                        <polygon points="11 5 6 9 2 9 2 15 6 15 11 19 11 5" strokeLinejoin="round" />
                        <line x1="23" y1="9" x2="17" y2="15" strokeLinecap="round" />
                        <line x1="17" y1="9" x2="23" y2="15" strokeLinecap="round" />
                      </>
                    )}
                  </svg>
                  {voiceEnabled ? "Voice On" : "Muted"}
                </button>

                <button
                  type="button"
                  onClick={handleStartCall}
                  disabled={busy || recording || consentMissing}
                  className="rounded-full border border-stone-200 bg-white px-3.5 py-1.5 text-xs font-semibold text-slate-800 transition hover:bg-stone-50 disabled:opacity-50"
                >
                  {messages.length === 0 ? "Start Check-in" : "Restart"}
                </button>

                {messages.length > 0 &&
                  (callResult && savedMessageCountRef.current >= messages.length ? (
                    <span className="inline-flex items-center gap-1 rounded-full bg-emerald-50 px-3.5 py-1.5 text-xs font-semibold text-emerald-700 ring-1 ring-emerald-200">
                      Call Saved ✓
                    </span>
                  ) : (
                    <button
                      type="button"
                      onClick={handleCompleteCall}
                      disabled={busy || recording}
                      className="rounded-full bg-[#0B0B0D] px-4 py-1.5 text-xs font-semibold text-white transition hover:bg-neutral-800 disabled:opacity-50"
                    >
                      {completing ? "Saving notes..." : "End & Save Call"}
                    </button>
                  ))}
              </div>
            </div>

            {/* Live Safety Emergency Banner */}
            {liveSafetyAlert?.triggered && (
              <div
                role="alert"
                className="flex flex-wrap items-center justify-between gap-2 border-b border-rose-200 bg-rose-50 px-5 py-3 text-xs text-rose-950"
              >
                <div className="min-w-0 flex-1">
                  <p className="font-semibold text-rose-900">
                    {liveSafetyAlert.family_notified
                      ? "Urgent safety alert sent to family dashboard"
                      : "Urgent safety trigger detected"}
                  </p>
                  <p className="truncate text-[11px] text-rose-700">
                    {liveSafetyAlert.message}
                  </p>
                </div>
                <div className="flex items-center gap-2">
                  <a
                    href="tel:112"
                    className="rounded-full bg-rose-600 px-3 py-1 text-[11px] font-semibold text-white hover:bg-rose-700"
                  >
                    Call 112
                  </a>
                  <button
                    type="button"
                    onClick={() => setLiveSafetyAlert(null)}
                    className="rounded-full border border-rose-200 bg-white px-2.5 py-1 text-[11px] font-medium text-rose-800 hover:bg-rose-100"
                  >
                    Dismiss
                  </button>
                </div>
              </div>
            )}

            {/* Independent Scrollable Dialogue Stream */}
            <section
              ref={chatScrollContainerRef}
              className="flex-1 space-y-4 overflow-y-auto px-5 py-6 sm:px-6"
            >
              {messages.length === 0 ? (
                <div className="mx-auto flex h-full max-w-sm flex-col items-center justify-center text-center">
                  <span className="mb-2 inline-flex items-center gap-1.5 rounded-full border border-violet-200 bg-violet-50 px-3 py-1 text-[11px] font-semibold text-violet-800">
                    AI Companion · Private Family Summary
                  </span>
                  <h2 className="font-serif text-2xl font-medium text-slate-900">
                    Ready to talk with {elderName}
                  </h2>
                  <p className="mt-2 text-xs leading-relaxed text-slate-500">
                    Noor is an AI check-in companion who greets {elderName} openly
                    as an AI, saves a gentle wellness summary for family care, and
                    alerts family immediately if an urgent health issue comes up.
                  </p>

                  {consentMissing ? (
                    <div className="mt-4 w-full rounded-2xl border border-amber-200 bg-amber-50/90 p-3.5 text-left text-xs text-amber-950">
                      <p className="font-semibold">Check-in consent needed</p>
                      <p className="mt-0.5 text-[11px] text-amber-800">
                        Please confirm {elderName} agrees to voice check-ins and
                        family care summaries before starting.
                      </p>
                      <button
                        type="button"
                        disabled={grantingConsent}
                        onClick={() => void handleGrantConsent()}
                        className="mt-2.5 w-full rounded-full bg-[#0B0B0D] px-4 py-2 text-xs font-semibold text-white transition hover:bg-neutral-800 disabled:opacity-50"
                      >
                        {grantingConsent
                          ? "Saving consent..."
                          : "Confirm Consent & Enable Calls"}
                      </button>
                    </div>
                  ) : (
                    <button
                      type="button"
                      onClick={handleStartCall}
                      disabled={busy || recording}
                      className="mt-5 rounded-full bg-[#0B0B0D] px-6 py-2.5 text-xs font-semibold text-white shadow-sm transition hover:bg-neutral-800 disabled:opacity-50"
                    >
                      Start Today&apos;s Check-in
                    </button>
                  )}
                </div>
              ) : (
                messages.map((msg, idx) => {
                  const isElder = msg.role === "user";
                  return (
                    <div
                      key={idx}
                      className={`flex items-end gap-2.5 ${
                        isElder ? "justify-end" : "justify-start"
                      }`}
                    >
                      {!isElder && (
                        <div className="mb-1 flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-[#5B4EF5] font-serif text-xs text-white">
                          N
                        </div>
                      )}

                      <div
                        className={`max-w-[82%] px-4 py-3 text-[15px] leading-relaxed ${
                          isElder
                            ? "rounded-[22px] rounded-br-md bg-[#0B0B0D] text-white shadow-xs"
                            : "rounded-[22px] rounded-bl-md bg-[#F3EFFF] text-slate-900"
                        }`}
                      >
                        <div
                          className={`mb-1 text-[10px] font-semibold uppercase tracking-wider ${
                            isElder ? "text-stone-400" : "text-indigo-700"
                          }`}
                        >
                          {isElder ? elderName : "Noor · Saathi"}
                        </div>
                        {msg.content}
                      </div>

                      {isElder && (
                        <div className="mb-1">
                          <PortraitCircle
                            name={elderName}
                            avatarUrl={activeProfile?.avatar_url}
                            sizeClass="h-7 w-7 text-[10px]"
                          />
                        </div>
                      )}
                    </div>
                  );
                })
              )}

              {(transcribing || loading || speaking) && (
                <div className="flex items-center gap-2.5 pl-1 text-xs font-medium text-slate-500">
                  <span className="flex gap-1">
                    <span className="h-1.5 w-1.5 animate-bounce rounded-full bg-amber-500 [animation-delay:-0.2s]" />
                    <span className="h-1.5 w-1.5 animate-bounce rounded-full bg-amber-500 [animation-delay:-0.1s]" />
                    <span className="h-1.5 w-1.5 animate-bounce rounded-full bg-amber-500" />
                  </span>
                  <span>{liveStatusText}</span>
                </div>
              )}
            </section>

            {/* Bottom Tactile Voice & Text Composer */}
            <div className="border-t border-stone-100 bg-[#FAF9F5] p-4 sm:px-5">
              {error && (
                <div
                  role="alert"
                  className="mb-2.5 rounded-xl border border-rose-200 bg-rose-50 px-3 py-2 text-xs font-medium text-rose-800"
                >
                  {error}
                </div>
              )}
              <div className="flex flex-col gap-2.5">
                <button
                  type="button"
                  onClick={handleToggleRecording}
                  disabled={busy || consentMissing}
                  className={`flex w-full items-center justify-center gap-2.5 rounded-full px-5 py-3.5 text-sm font-semibold text-white shadow-sm transition disabled:opacity-50 ${
                    recording
                      ? "bg-[#FA5520] hover:bg-[#E04615]"
                      : "bg-[#0B0B0D] hover:bg-neutral-800"
                  }`}
                >
                  <svg className="h-4 w-4" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                    {recording ? (
                      <rect x="6" y="6" width="12" height="12" rx="2" fill="currentColor" />
                    ) : (
                      <>
                        <path d="M12 2a3 3 0 0 0-3 3v7a3 3 0 0 0 6 0V5a3 3 0 0 0-3-3Z" />
                        <path d="M19 10v2a7 7 0 0 1-14 0v-2" strokeLinecap="round" />
                        <line x1="12" y1="19" x2="12" y2="22" strokeLinecap="round" />
                      </>
                    )}
                  </svg>
                  {recording
                    ? `Tap to Finish Speaking (${elderName})`
                    : `Speak as ${elderName}`}
                </button>

                <form onSubmit={handleSubmit} className="flex items-center gap-2">
                  <input
                    type="text"
                    value={input}
                    onChange={(e) => handleInputChange(e.target.value)}
                    placeholder={`Or type what ${elderName} says...`}
                    className="flex-1 rounded-full border border-stone-300/90 bg-white px-4 py-2.5 text-sm text-slate-900 placeholder:text-slate-400 focus:border-slate-500 focus:outline-none"
                    disabled={busy || recording}
                  />
                  <button
                    type="submit"
                    disabled={busy || recording || !input.trim()}
                    aria-label="Send message"
                    className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-[#0B0B0D] text-white transition hover:bg-neutral-800 disabled:opacity-40"
                  >
                    <svg className="h-4 w-4" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                      <path d="M5 12h14M13 6l6 6-6 6" strokeLinecap="round" strokeLinejoin="round" />
                    </svg>
                  </button>
                </form>
              </div>
            </div>
          </div>
        </div>

        {/* Warm Editorial Post-Call Summary Card */}
        {callResult && (
          <section
            ref={callResultRef}
            className="mt-4 rounded-[26px] border border-emerald-200/80 bg-white p-5 shadow-sm"
          >
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-stone-100 pb-3">
              <div>
                <h2 className="font-serif text-lg font-medium text-slate-900">
                  Saved Notes for {elderName}&apos;s Family
                </h2>
                <p className="text-xs text-slate-500">
                  {callResult.saved_to_db
                    ? "Synced to Family Dashboard"
                    : "Extracted locally (stateless)"}
                </p>
              </div>
              <Link
                href="/dashboard"
                className="rounded-full bg-[#0B0B0D] px-4 py-1.5 text-xs font-semibold text-white transition hover:bg-neutral-800"
              >
                Open Dashboard →
              </Link>
            </div>

            <p className="mt-3 text-sm leading-relaxed text-slate-800">
              {callResult.extraction.summary}
            </p>

            {callResult.extraction.mood_reason && (
              <p className="mt-2 rounded-xl bg-[#FAF9F5] p-3 text-xs text-slate-700">
                <strong className="text-slate-900">Mood read:</strong>{" "}
                {callResult.extraction.mood_reason}
              </p>
            )}

            <div className="mt-3 grid grid-cols-2 gap-2 text-xs sm:grid-cols-4">
              <div className="flex items-center gap-2 rounded-xl bg-[#F7F8FA] p-2.5">
                <NoorMoodEmoji
                  mood={callResult.extraction.mood}
                  sizeClass="h-8 w-8"
                />
                <div>
                  <span className="text-slate-500">Mood</span>
                  <p className="mt-0.5 font-semibold text-slate-900">
                    {callResult.extraction.mood ?? "—"} / 5
                  </p>
                </div>
              </div>
              <div className="rounded-xl bg-[#F7F8FA] p-2.5">
                <span className="text-slate-500">Medicines</span>
                <p className="mt-0.5 font-semibold capitalize text-slate-900">
                  {callResult.extraction.meds_taken}
                </p>
              </div>
              <div className="rounded-xl bg-[#F7F8FA] p-2.5">
                <span className="text-slate-500">Sleep</span>
                <p className="mt-0.5 font-semibold capitalize text-slate-900">
                  {callResult.extraction.sleep}
                </p>
              </div>
              <div className="rounded-xl bg-[#F7F8FA] p-2.5">
                <span className="text-slate-500">Meals</span>
                <p className="mt-0.5 font-semibold capitalize text-slate-900">
                  {callResult.extraction.meals}
                </p>
              </div>
            </div>

            {Object.entries(callResult.extraction.evidence_quotes).some(
              ([, quote]) => Boolean(quote),
            ) && (
              <div className="mt-3 border-t border-stone-100 pt-2.5 text-xs text-slate-600">
                <strong className="text-slate-800">In {elderName}&apos;s words:</strong>{" "}
                {Object.entries(callResult.extraction.evidence_quotes)
                  .filter(([, quote]) => Boolean(quote))
                  .map(([k, quote]) => `${k}: "${quote}"`)
                  .join(" · ")}
              </div>
            )}
          </section>
        )}

        {/* Quiet Bottom Utility Taskbar for Elder Screen */}
        <nav
          aria-label="Elder utility taskbar"
          className={`mt-5 grid gap-2 rounded-2xl bg-white/95 p-2 shadow-lg backdrop-blur-xs ${
            pairedLocked
              ? messages.length > 0
                ? "grid-cols-3"
                : "grid-cols-2"
              : messages.length > 0
                ? "grid-cols-2 sm:grid-cols-4"
                : "grid-cols-3"
          }`}
        >
          {messages.length > 0 &&
            (callResult && savedMessageCountRef.current >= messages.length ? (
              <span className="flex items-center justify-center gap-1.5 rounded-xl bg-emerald-50 px-3 py-2.5 text-xs font-semibold text-emerald-800 ring-1 ring-emerald-200">
                ✓ Call Saved
              </span>
            ) : (
              <button
                type="button"
                onClick={handleCompleteCall}
                disabled={busy || recording}
                className="flex items-center justify-center gap-1.5 rounded-xl bg-[#0B0B0D] px-3 py-2.5 text-xs font-semibold text-white transition hover:bg-neutral-800 disabled:opacity-50"
              >
                {completing ? "Saving..." : "End & Save Call"}
              </button>
            ))}
          <button
            type="button"
            onClick={handleStartCall}
            disabled={busy || recording || consentMissing}
            className="flex items-center justify-center gap-1.5 rounded-xl bg-amber-50 px-3 py-2.5 text-xs font-semibold text-amber-950 transition hover:bg-amber-100 disabled:opacity-50"
          >
            <span>↺</span>
            <span>Restart</span>
          </button>
          {pairedLocked ? (
            confirmUnpair ? (
              <button
                type="button"
                onClick={() => {
                  if (typeof window !== "undefined") {
                    window.localStorage.removeItem(STORAGE_DEVICE_TOKEN_KEY);
                    window.localStorage.removeItem(STORAGE_PAIRED_LABEL_KEY);
                    window.localStorage.removeItem(STORAGE_ROLE_KEY);
                  }
                  setDeviceToken(null);
                  setPairedLocked(false);
                  setConfirmUnpair(false);
                  router.push("/?switch=1");
                }}
                className="flex items-center justify-center gap-1.5 rounded-xl bg-rose-100 px-3 py-2.5 text-xs font-bold text-rose-800 transition hover:bg-rose-200"
              >
                Tap to Confirm Unpair
              </button>
            ) : (
              <button
                type="button"
                onClick={() => setConfirmUnpair(true)}
                className="flex items-center justify-center gap-1.5 rounded-xl bg-emerald-50 px-3 py-2.5 text-xs font-semibold text-emerald-900 transition hover:bg-emerald-100"
              >
                <span>🔗</span>
                <span>Paired · Switch?</span>
              </button>
            )
          ) : (
            <>
              <Link
                href={`/dashboard?elder=${encodeURIComponent(elderName)}`}
                className="flex items-center justify-center gap-1.5 rounded-xl bg-violet-50 px-3 py-2.5 text-xs font-semibold text-[#473DE0] transition hover:bg-violet-100"
              >
                <span>Dashboard</span>
              </Link>
              <Link
                href="/?switch=1"
                className="flex items-center justify-center gap-1.5 rounded-xl bg-zinc-100 px-3 py-2.5 text-xs font-semibold text-zinc-700 transition hover:bg-zinc-200"
              >
                <span>⇄</span>
                <span>Switch Role</span>
              </Link>
            </>
          )}
        </nav>
      </main>
    </div>
  );
}
