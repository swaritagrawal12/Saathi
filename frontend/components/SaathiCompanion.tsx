"use client";

import { useEffect, useState } from "react";

export type CompanionState = "idle" | "listening" | "thinking" | "speaking";

export type EmotionTag =
  | "joyful"
  | "content"
  | "calm"
  | "tired"
  | "lonely"
  | "pain"
  | "worried";

export function inferLiveMoodFromMessage(
  text: string,
  previousMood: number | null = 4,
): { mood: number; emotion: EmotionTag; note: string } {
  const clean = text.toLowerCase();
  if (!clean.trim()) {
    return {
      mood: previousMood ?? 4,
      emotion: "content",
      note: "Warmly listening with you.",
    };
  }

  // Mood 1: Pain, injury, fall, emergency, or strong distress
  if (
    /\b(chest pain|breathless|saans|dizzy|chakkar|fell|gir|giri|gira|chot|hurt|bleed|khoon|hospital|emergency|cry|crying|ro rahi|takleef|bahut dard|kaafi dard|jal|burn)\b/i.test(
      clean,
    ) ||
    /दर्द|चोट|गिर|सांस|चक्कर|तकलीफ|रो/.test(clean)
  ) {
    return {
      mood: 1,
      emotion: "pain",
      note: "Take it gently — I am right here.",
    };
  }

  // Mood 2: Lonely, sad, tired, poor sleep, or mild discomfort
  if (
    /\b(akele|lonely|akela|sad|udaas)\b/i.test(clean) ||
    /अकेला|अकेलेपन|उदास/.test(clean)
  ) {
    return {
      mood: 2,
      emotion: "lonely",
      note: "You are not alone, let's talk.",
    };
  }

  if (
    /\b(thak|tired|weak|kamzor|neend nahi|so nahi|poor|fever|bukhar|dard|pain|ghutne|knee|sir dard|headache|mann nahi|bore)\b/i.test(
      clean,
    ) ||
    /थक|कमजोर|बुखार|घुटने/.test(clean)
  ) {
    return {
      mood: 2,
      emotion: "tired",
      note: "Sending gentle rest and warmth.",
    };
  }

  // Mood 5: Very happy, cheerful, enthusiastic
  if (
    /\b(bahut accha|bahut achha|bahut badiya|khush|happy|maza|great|wonderful|shandar|bilkul theek|first class|won|prize|love|pyar|hasi)\b/i.test(
      clean,
    ) ||
    /खुश|बहुत अच्छा|बढ़िया|मज़ा|बिल्कुल ठीक/.test(clean)
  ) {
    return {
      mood: 5,
      emotion: "joyful",
      note: "So glad to hear you're smiling!",
    };
  }

  // Mood 4: Doing fine, meds taken, walked, ate well
  if (
    /\b(theek|accha|achha|good|fine|okay|ok|le li|kha liya|poha|chai|walk|namaste|shukriya|dhanyawad|thank)\b/i.test(
      clean,
    ) ||
    /ठीक|अच्छा|नमस्ते|धन्यवाद|चाय|गोली/.test(clean)
  ) {
    return {
      mood: 4,
      emotion: "content",
      note: "Glad to hear things are steady.",
    };
  }

  return {
    mood: previousMood ?? 3,
    emotion: "calm",
    note: "Listening calmly to every word.",
  };
}

const MOOD_VISUALS: Record<
  number,
  {
    label: string;
    aura: string;
    bgStage: string;
    kurta: string;
    stole: string;
    mat: string;
    reaction: string;
  }
> = {
  5: {
    label: "Cheerful",
    aura: "#34D399",
    bgStage: "from-[#DCFCE7] via-[#F0FDF4] to-[#E0F2FE]",
    kurta: "#FEF08A",
    stole: "#A78BFA",
    mat: "#A7F3D0",
    reaction: "Smiling brightly with you!",
  },
  4: {
    label: "Doing Well",
    aura: "#60A5FA",
    bgStage: "from-[#EADCFD] via-[#F5F0FF] to-[#E2F0FF]",
    kurta: "#FDE68A",
    stole: "#A78BFA",
    mat: "#DDD6FE",
    reaction: "Warm and attentive",
  },
  3: {
    label: "Calm & Steady",
    aura: "#FBBF24",
    bgStage: "from-[#F3EFE6] via-[#FAF8F4] to-[#E8ECF4]",
    kurta: "#FDE68A",
    stole: "#C4B5FD",
    mat: "#E2E8F0",
    reaction: "Calmly here with you",
  },
  2: {
    label: "Gentle Comfort",
    aura: "#A78BFA",
    bgStage: "from-[#EDE4FF] via-[#F6F0FF] to-[#FFE7DD]",
    kurta: "#E9D5FF",
    stole: "#F472B6",
    mat: "#FBCFE8",
    reaction: "Sending gentle warmth",
  },
  1: {
    label: "Care & Support",
    aura: "#FB7185",
    bgStage: "from-[#FFE4E6] via-[#FFF1F2] to-[#EFE7FF]",
    kurta: "#E9D5FF",
    stole: "#FB7185",
    mat: "#FECDD3",
    reaction: "Right beside you, breathe easy",
  },
};

export function SaathiCompanion({
  mood,
  emotion,
  emotionNote,
  state = "idle",
  elderName = "you",
  sizeClass = "h-44 w-44",
  onClick,
  showBadge = false,
}: {
  mood: number | null;
  emotion?: EmotionTag;
  emotionNote?: string;
  state?: CompanionState;
  elderName?: string;
  sizeClass?: string;
  onClick?: () => void;
  showBadge?: boolean;
}) {
  const [gesture, setGesture] = useState<"none" | "wave" | "warmth">("none");
  const [tapStep, setTapStep] = useState(0);
  const [breathingMode, setBreathingMode] = useState(false);
  const [breathPhase, setBreathPhase] = useState<"Inhale slowly..." | "Exhale gently...">("Inhale slowly...");

  useEffect(() => {
    if (gesture === "none") return;
    const timer = window.setTimeout(() => setGesture("none"), 1800);
    return () => window.clearTimeout(timer);
  }, [gesture]);

  useEffect(() => {
    if (!breathingMode) return;
    const interval = window.setInterval(() => {
      setBreathPhase((prev) =>
        prev === "Inhale slowly..." ? "Exhale gently..." : "Inhale slowly...",
      );
    }, 3600);
    return () => window.clearInterval(interval);
  }, [breathingMode]);

  const effectiveMood = mood !== null && MOOD_VISUALS[mood] ? mood : 4;
  const vis = MOOD_VISUALS[effectiveMood];
  const bodyAnim = breathingMode
    ? "saathi-breathe"
    : state === "listening"
      ? "saathi-tilt"
      : "saathi-float";

  const activeCaption = breathingMode
    ? breathPhase
    : gesture === "wave"
      ? `Namaste ${elderName}!`
      : gesture === "warmth"
        ? `Sending warmth to ${elderName}`
        : emotionNote || vis.reaction;

  function handleTouchCharacter() {
    const nextStep = (tapStep + 1) % 4;
    setTapStep(nextStep);
    if (nextStep === 1) {
      setBreathingMode(false);
      setGesture("wave");
    } else if (nextStep === 2) {
      setBreathingMode(false);
      setGesture("warmth");
    } else if (nextStep === 3) {
      setGesture("none");
      setBreathingMode(true);
    } else {
      setGesture("none");
      setBreathingMode(false);
    }
    onClick?.();
  }

  return (
    <div className="flex flex-col items-center">
      <button
        type="button"
        onClick={handleTouchCharacter}
        title={`Noor (${vis.label}) — tap to interact`}
        aria-label={`Saathi companion Noor reacting: ${vis.label}`}
        className="group relative inline-flex flex-col items-center focus:outline-none active:scale-95 transition-transform"
      >
        <svg
          viewBox="0 0 190 175"
          className={`${sizeClass} overflow-visible transition-transform duration-300 group-hover:scale-[1.03]`}
        >
          {/* Ambient radial aura behind Noor */}
          <circle
            cx="95"
            cy="88"
            r={breathingMode ? (breathPhase === "Inhale slowly..." ? "68" : "52") : "56"}
            fill={vis.aura}
            opacity={breathingMode ? "0.24" : "0.17"}
            className="transition-all duration-[3500ms] ease-in-out saathi-breathe"
          />

          {/* Floor shadow & lotus mat */}
          <ellipse cx="95" cy="154" rx="50" ry="10" fill="#0F172A" opacity="0.08" />
          <ellipse
            cx="95"
            cy="144"
            rx="52"
            ry="11"
            fill={vis.mat}
            stroke="#1E1B24"
            strokeWidth="1.9"
          />

          {/* Listening pulse ring */}
          {state === "listening" && (
            <circle
              cx="95"
              cy="88"
              r="62"
              fill="none"
              stroke={vis.aura}
              strokeWidth="2.8"
              className="saathi-pulse-ring"
            />
          )}

          {/* Thinking thought bubbles */}
          {state === "thinking" && (
            <g>
              <circle cx="142" cy="40" r="4" fill="#A78BFA" opacity="0.85" />
              <circle cx="152" cy="29" r="5.5" fill="#A78BFA" opacity="0.9" />
              <circle cx="164" cy="20" r="7.5" fill="#C4B5FD" opacity="0.95" />
            </g>
          )}

          {/* Speaking sound waves */}
          {state === "speaking" && (
            <g>
              <path
                d="M 146 60 Q 155 53 153 44"
                stroke={vis.aura}
                strokeWidth="2.6"
                fill="none"
                strokeLinecap="round"
              />
              <path
                d="M 155 66 Q 167 55 162 40"
                stroke={vis.aura}
                strokeWidth="2.3"
                fill="none"
                strokeLinecap="round"
                opacity="0.7"
              />
            </g>
          )}

          {/* Cheerful sparkles when mood is 5 or waving */}
          {(effectiveMood === 5 || gesture === "wave") && (
            <g fill="#F59E0B" opacity="0.85">
              <path d="M 34 46 L 37 52 L 43 55 L 37 58 L 34 64 L 31 58 L 25 55 L 31 52 Z" />
              <path d="M 154 44 L 156 48 L 160 50 L 156 52 L 154 56 L 152 52 L 148 50 L 152 48 Z" />
            </g>
          )}

          {/* Floating hearts when sending warmth or comforting low/pain mood */}
          {(gesture === "warmth" || effectiveMood <= 2) && (
            <g>
              <path
                d="M 42 54 C 37 49, 31 54, 42 63 C 53 54, 47 49, 42 54 Z"
                fill="#FB7185"
                opacity="0.85"
                className="saathi-float"
              />
              <path
                d="M 148 48 C 144 44, 139 48, 148 55 C 157 48, 152 44, 148 48 Z"
                fill="#F472B6"
                opacity="0.75"
                className="saathi-float"
              />
            </g>
          )}

          <g className={bodyAnim}>
            {/* High bun + marigold flower pin */}
            <circle
              cx="95"
              cy="32"
              r="15"
              fill="#3F2E2A"
              stroke="#1E1B24"
              strokeWidth="1.9"
            />
            <circle
              cx="108"
              cy="36"
              r="5.5"
              fill="#F59E0B"
              stroke="#1E1B24"
              strokeWidth="1.5"
            />

            {/* Ears */}
            <circle
              cx="65"
              cy="74"
              r="6.5"
              fill="#FDE2D6"
              stroke="#1E1B24"
              strokeWidth="1.9"
            />
            <circle
              cx="125"
              cy="74"
              r="6.5"
              fill="#FDE2D6"
              stroke="#1E1B24"
              strokeWidth="1.9"
            />

            {/* Face */}
            <rect
              x="67"
              y="47"
              width="56"
              height="48"
              rx="25"
              fill="#FDE2D6"
              stroke="#1E1B24"
              strokeWidth="2.1"
            />

            {/* Hair parting */}
            <path
              d="M 68 62 Q 82 48 95 50 Q 108 48 122 62 L 123 50 Q 95 37 67 50 Z"
              fill="#3F2E2A"
              stroke="#1E1B24"
              strokeWidth="1.9"
              strokeLinejoin="round"
            />

            {/* Soft cheek blush */}
            <ellipse cx="78" cy="78" rx="4.8" ry="2.7" fill="#FB7185" opacity="0.45" />
            <ellipse cx="112" cy="78" rx="4.8" ry="2.7" fill="#FB7185" opacity="0.45" />

            {/* Expressive eyes based on mood, breathing & state */}
            {breathingMode ? (
              <g>
                <path
                  d="M 79 71 Q 84 75 89 71"
                  stroke="#1E1B24"
                  strokeWidth="2.3"
                  fill="none"
                  strokeLinecap="round"
                />
                <path
                  d="M 101 71 Q 106 75 111 71"
                  stroke="#1E1B24"
                  strokeWidth="2.3"
                  fill="none"
                  strokeLinecap="round"
                />
              </g>
            ) : state === "thinking" ? (
              <g>
                <circle cx="84" cy="69" r="3.2" fill="#1E1B24" />
                <circle cx="106" cy="69" r="3.2" fill="#1E1B24" />
                <path
                  d="M 79 61 Q 84 58 88 61"
                  stroke="#1E1B24"
                  strokeWidth="2"
                  fill="none"
                  strokeLinecap="round"
                />
                <path
                  d="M 102 59 Q 106 56 111 60"
                  stroke="#1E1B24"
                  strokeWidth="2"
                  fill="none"
                  strokeLinecap="round"
                />
              </g>
            ) : effectiveMood === 5 || gesture === "wave" ? (
              <g>
                <path
                  d="M 79 72 Q 84 64 89 72"
                  stroke="#1E1B24"
                  strokeWidth="2.6"
                  fill="none"
                  strokeLinecap="round"
                />
                <path
                  d="M 101 72 Q 106 64 111 72"
                  stroke="#1E1B24"
                  strokeWidth="2.6"
                  fill="none"
                  strokeLinecap="round"
                />
              </g>
            ) : effectiveMood <= 2 || emotion === "pain" || emotion === "lonely" ? (
              <g>
                <path
                  d="M 79 69 Q 84 74 89 69"
                  stroke="#1E1B24"
                  strokeWidth="2.4"
                  fill="none"
                  strokeLinecap="round"
                />
                <path
                  d="M 101 69 Q 106 74 111 69"
                  stroke="#1E1B24"
                  strokeWidth="2.4"
                  fill="none"
                  strokeLinecap="round"
                />
                <path
                  d="M 79 62 L 87 59"
                  stroke="#1E1B24"
                  strokeWidth="1.9"
                  strokeLinecap="round"
                />
                <path
                  d="M 103 59 L 111 62"
                  stroke="#1E1B24"
                  strokeWidth="1.9"
                  strokeLinecap="round"
                />
              </g>
            ) : effectiveMood === 3 ? (
              <g>
                <path
                  d="M 79.5 71 Q 84 74 88.5 71"
                  stroke="#1E1B24"
                  strokeWidth="2.3"
                  fill="none"
                  strokeLinecap="round"
                />
                <path
                  d="M 101.5 71 Q 106 74 110.5 71"
                  stroke="#1E1B24"
                  strokeWidth="2.3"
                  fill="none"
                  strokeLinecap="round"
                />
              </g>
            ) : (
              <g>
                <circle cx="84" cy="70" r="3.5" fill="#1E1B24" />
                <circle cx="106" cy="70" r="3.5" fill="#1E1B24" />
                <circle cx="82.8" cy="68.8" r="1.2" fill="#FFFFFF" />
                <circle cx="104.8" cy="68.8" r="1.2" fill="#FFFFFF" />
              </g>
            )}

            {/* Expressive mouth */}
            {state === "speaking" ? (
              <ellipse
                cx="95"
                cy="83"
                rx="5.5"
                ry="4.5"
                fill="#1E1B24"
                className="saathi-speak"
              />
            ) : state === "listening" ? (
              <circle cx="95" cy="83" r="3" fill="#1E1B24" />
            ) : effectiveMood >= 4 || gesture !== "none" ? (
              <path
                d="M 88 81 Q 95 89 102 81"
                stroke="#1E1B24"
                strokeWidth="2.4"
                fill="none"
                strokeLinecap="round"
              />
            ) : effectiveMood === 3 ? (
              <path
                d="M 90 83 Q 95 85.5 100 83"
                stroke="#1E1B24"
                strokeWidth="2.2"
                fill="none"
                strokeLinecap="round"
              />
            ) : (
              <path
                d="M 90 85 Q 95 80.5 100 85"
                stroke="#1E1B24"
                strokeWidth="2.2"
                fill="none"
                strokeLinecap="round"
              />
            )}

            {/* Kurta & diagonal stole */}
            <path
              d="M 70 97 L 120 97 L 126 138 L 64 138 Z"
              fill={vis.kurta}
              stroke="#1E1B24"
              strokeWidth="2.1"
              strokeLinejoin="round"
            />
            <path
              d="M 72 97 L 118 138 L 101 138 L 68 107 Z"
              fill={vis.stole}
              stroke="#1E1B24"
              strokeWidth="1.7"
              strokeLinejoin="round"
            />

            {/* Heart glow on chest when comforting or sending warmth */}
            {(effectiveMood <= 2 || gesture === "warmth") && (
              <path
                d="M 95 117 C 89 111, 83 117, 95 126 C 107 117, 101 111, 95 117 Z"
                fill="#FB7185"
              />
            )}

            {/* Expressive arms */}
            {effectiveMood === 5 || gesture === "wave" ? (
              <g>
                <path
                  d="M 70 104 Q 48 88 48 72"
                  stroke="#1E1B24"
                  strokeWidth="2.3"
                  fill="none"
                  strokeLinecap="round"
                />
                <path
                  d="M 120 104 Q 142 88 142 72"
                  stroke="#1E1B24"
                  strokeWidth="2.3"
                  fill="none"
                  strokeLinecap="round"
                />
              </g>
            ) : effectiveMood <= 2 || gesture === "warmth" ? (
              <g>
                <path
                  d="M 70 105 Q 60 120 92 121"
                  stroke="#1E1B24"
                  strokeWidth="2.3"
                  fill="none"
                  strokeLinecap="round"
                />
                <path
                  d="M 120 105 Q 130 120 98 121"
                  stroke="#1E1B24"
                  strokeWidth="2.3"
                  fill="none"
                  strokeLinecap="round"
                />
              </g>
            ) : (
              <g>
                <path
                  d="M 70 105 Q 64 122 92 124"
                  stroke="#1E1B24"
                  strokeWidth="2.3"
                  fill="none"
                  strokeLinecap="round"
                />
                <path
                  d="M 120 105 Q 126 122 98 124"
                  stroke="#1E1B24"
                  strokeWidth="2.3"
                  fill="none"
                  strokeLinecap="round"
                />
              </g>
            )}
          </g>
        </svg>
      </button>

      {showBadge && (
        <div className="mt-1.5 flex flex-col items-center">
          <span className="rounded-full border border-white/80 bg-white/95 px-3 py-1 text-xs font-semibold text-slate-800 shadow-2xs">
            {activeCaption}
          </span>
        </div>
      )}
    </div>
  );
}

const NOOR_EMOJI_THEME: Record<
  number,
  { bg: string; ring: string; label: string }
> = {
  5: { bg: "#D1FAE5", ring: "#34D399", label: "Cheerful" },
  4: { bg: "#EDE9FE", ring: "#8B5CF6", label: "Doing Well" },
  3: { bg: "#FEF3C7", ring: "#F59E0B", label: "Steady" },
  2: { bg: "#FCE7F3", ring: "#F472B6", label: "Gentle Comfort" },
  1: { bg: "#FFE4E6", ring: "#FB7185", label: "Care & Support" },
};

/** Bespoke Noor-styled close-up mood emoji matching Saathi's companion character. */
export function NoorMoodEmoji({
  mood,
  sizeClass = "h-12 w-12",
}: {
  mood: number | null | undefined;
  sizeClass?: string;
}) {
  const numericMood = typeof mood === "number" && NOOR_EMOJI_THEME[mood] ? mood : null;
  const theme = numericMood
    ? NOOR_EMOJI_THEME[numericMood]
    : { bg: "#F1F5F9", ring: "#94A3B8", label: "Unclear" };

  return (
    <svg
      viewBox="0 0 96 96"
      role="img"
      aria-label={`Noor mood icon: ${theme.label}`}
      className={`${sizeClass} shrink-0 overflow-visible`}
    >
      {/* Pastel circular backdrop & ring */}
      <circle
        cx="48"
        cy="50"
        r="40"
        fill={theme.bg}
        stroke={theme.ring}
        strokeWidth="2.4"
      />

      {/* Sparkles for Cheerful (5) */}
      {numericMood === 5 && (
        <g fill="#F59E0B">
          <path d="M 14 26 L 16 30 L 20 32 L 16 34 L 14 38 L 12 34 L 8 32 L 12 30 Z" />
          <path d="M 82 28 L 83.5 31 L 87 32.5 L 83.5 34 L 82 37 L 80.5 34 L 77 32.5 L 80.5 31 Z" />
        </g>
      )}

      {/* Tiny heart for Comfort / Care (1–2) */}
      {numericMood !== null && numericMood <= 2 && (
        <path
          d="M 80 28 C 77 24, 72 28, 80 35 C 88 28, 83 24, 80 28 Z"
          fill="#FB7185"
          stroke="#1E1B24"
          strokeWidth="1.2"
        />
      )}

      {/* Question dot for Unclear (null) */}
      {numericMood === null && (
        <g>
          <circle cx="80" cy="24" r="9" fill="#FFFFFF" stroke="#94A3B8" strokeWidth="1.5" />
          <text
            x="80"
            y="28"
            textAnchor="middle"
            fontSize="12"
            fontWeight="700"
            fill="#475569"
          >
            ?
          </text>
        </g>
      )}

      {/* Noor high bun + marigold flower pin */}
      <circle
        cx="48"
        cy="18"
        r="11.5"
        fill="#3F2E2A"
        stroke="#1E1B24"
        strokeWidth="2"
      />
      <circle
        cx="58"
        cy="21"
        r="4.5"
        fill="#F59E0B"
        stroke="#1E1B24"
        strokeWidth="1.5"
      />

      {/* Ears */}
      <circle cx="22" cy="52" r="5.5" fill="#FDE2D6" stroke="#1E1B24" strokeWidth="1.9" />
      <circle cx="74" cy="52" r="5.5" fill="#FDE2D6" stroke="#1E1B24" strokeWidth="1.9" />

      {/* Face */}
      <rect
        x="24"
        y="29"
        width="48"
        height="44"
        rx="22"
        fill="#FDE2D6"
        stroke="#1E1B24"
        strokeWidth="2.1"
      />

      {/* Hair parting */}
      <path
        d="M 25 43 Q 36 30 48 32 Q 60 30 71 43 L 72 32 Q 48 21 24 32 Z"
        fill="#3F2E2A"
        stroke="#1E1B24"
        strokeWidth="1.9"
        strokeLinejoin="round"
      />

      {/* Cheek blush */}
      <ellipse cx="33" cy="57" rx="4.2" ry="2.4" fill="#FB7185" opacity="0.48" />
      <ellipse cx="63" cy="57" rx="4.2" ry="2.4" fill="#FB7185" opacity="0.48" />

      {/* Eyes per mood */}
      {numericMood === 5 ? (
        <g>
          <path d="M 33 51 Q 38 44 43 51" stroke="#1E1B24" strokeWidth="2.5" fill="none" strokeLinecap="round" />
          <path d="M 53 51 Q 58 44 63 51" stroke="#1E1B24" strokeWidth="2.5" fill="none" strokeLinecap="round" />
        </g>
      ) : numericMood === 4 ? (
        <g>
          <circle cx="38" cy="50" r="3.4" fill="#1E1B24" />
          <circle cx="58" cy="50" r="3.4" fill="#1E1B24" />
          <circle cx="36.8" cy="48.8" r="1.2" fill="#FFFFFF" />
          <circle cx="56.8" cy="48.8" r="1.2" fill="#FFFFFF" />
        </g>
      ) : numericMood === 3 ? (
        <g>
          <path d="M 33.5 50 Q 38 53 42.5 50" stroke="#1E1B24" strokeWidth="2.3" fill="none" strokeLinecap="round" />
          <path d="M 53.5 50 Q 58 53 62.5 50" stroke="#1E1B24" strokeWidth="2.3" fill="none" strokeLinecap="round" />
        </g>
      ) : numericMood !== null && numericMood <= 2 ? (
        <g>
          <path d="M 33.5 50 Q 38 54.5 42.5 50" stroke="#1E1B24" strokeWidth="2.3" fill="none" strokeLinecap="round" />
          <path d="M 53.5 50 Q 58 54.5 62.5 50" stroke="#1E1B24" strokeWidth="2.3" fill="none" strokeLinecap="round" />
          <path d="M 33 43 L 41 40.5" stroke="#1E1B24" strokeWidth="1.9" strokeLinecap="round" />
          <path d="M 55 40.5 L 63 43" stroke="#1E1B24" strokeWidth="1.9" strokeLinecap="round" />
        </g>
      ) : (
        <g>
          <circle cx="38" cy="51" r="3" fill="#1E1B24" />
          <circle cx="58" cy="51" r="3" fill="#1E1B24" />
          <path d="M 34 44 Q 38 42 42 44" stroke="#1E1B24" strokeWidth="1.8" fill="none" strokeLinecap="round" />
          <path d="M 54 42 Q 58 39 62 42" stroke="#1E1B24" strokeWidth="1.8" fill="none" strokeLinecap="round" />
        </g>
      )}

      {/* Mouth per mood */}
      {numericMood === 5 ? (
        <path
          d="M 40 59 Q 48 68.5 56 59 Z"
          fill="#FB7185"
          stroke="#1E1B24"
          strokeWidth="2"
          strokeLinejoin="round"
        />
      ) : numericMood === 4 ? (
        <path
          d="M 41 60 Q 48 67 55 60"
          stroke="#1E1B24"
          strokeWidth="2.4"
          fill="none"
          strokeLinecap="round"
        />
      ) : numericMood === 3 ? (
        <path
          d="M 43 62 Q 48 64.5 53 62"
          stroke="#1E1B24"
          strokeWidth="2.2"
          fill="none"
          strokeLinecap="round"
        />
      ) : numericMood === 2 ? (
        <path
          d="M 43 63.5 Q 48 60.5 53 63.5"
          stroke="#1E1B24"
          strokeWidth="2.2"
          fill="none"
          strokeLinecap="round"
        />
      ) : numericMood === 1 ? (
        <path
          d="M 42 64.5 Q 48 59.5 54 64.5"
          stroke="#1E1B24"
          strokeWidth="2.3"
          fill="none"
          strokeLinecap="round"
        />
      ) : (
        <circle cx="48" cy="62" r="2.2" fill="#1E1B24" />
      )}
    </svg>
  );
}
