from dataclasses import dataclass
import re


@dataclass(frozen=True)
class SafetyTriggerRule:
    category: str
    severity: str
    label: str
    patterns: tuple[re.Pattern[str], ...]


@dataclass(frozen=True)
class LiveSafetyResult:
    triggered: bool
    severity: str
    category: str
    matched_phrase: str
    message: str


_SAFETY_RULES: tuple[SafetyTriggerRule, ...] = (
    SafetyTriggerRule(
        category="chest_pain",
        severity="critical",
        label="Chest pain or cardiac tightness",
        patterns=(
            re.compile(r"\bchest\s*(pain|tight|heavy|pressure|ache)\b", re.IGNORECASE),
            re.compile(r"\bheart\s*(pain|attack|racing|pounding)\b", re.IGNORECASE),
            re.compile(r"\bseene\s*me(?:in)?\s*(dard|jalan|bhaari|jakdan)\b", re.IGNORECASE),
            re.compile(r"\bchhati\s*me(?:in)?\s*(dard|bhaari)\b", re.IGNORECASE),
            re.compile(r"सीने\s*में\s*(दर्द|जलन|भारीपन)", re.IGNORECASE),
        ),
    ),
    SafetyTriggerRule(
        category="breathing",
        severity="critical",
        label="Trouble breathing",
        patterns=(
            re.compile(r"\b(can'?t|cannot|unable\s+to|trouble|hard\s+to|difficulty)\s*breath(?:e|ing)\b", re.IGNORECASE),
            re.compile(r"\bshort(?:ness)?\s+of\s+breath\b", re.IGNORECASE),
            re.compile(r"\bsaans\s*(nahi\s*aa\s*rah|phool|atak|lene\s*me(?:in)?\s*(?:dikkat|takleef|mushkil))\b", re.IGNORECASE),
            re.compile(r"\bdam\s*ghut\b", re.IGNORECASE),
            re.compile(r"सांस\s*(नहीं|फूल|लेने\s*में\s*(दिक्कत|तकलीफ))", re.IGNORECASE),
        ),
    ),
    SafetyTriggerRule(
        category="fall",
        severity="critical",
        label="Fall or sudden collapse",
        patterns=(
            re.compile(r"\b(?:i\s+)?(?:just\s+)?fell\s*(down|over)?\b", re.IGNORECASE),
            re.compile(r"\bslipped\s*(and\s*fell|in\s*(?:bathroom|kitchen|stairs|floor))?\b", re.IGNORECASE),
            re.compile(r"\b(?:gir\s*gay[ia]|gir\s*pad[ia]|fisal\s*gay[ia]|farsh\s*par\s*gir)\b", re.IGNORECASE),
            re.compile(r"(गिर\s*गई|गिर\s*गया|फिसल\s*गई)", re.IGNORECASE),
        ),
    ),
    SafetyTriggerRule(
        category="fainting_dizziness",
        severity="critical",
        label="Fainting or severe dizziness",
        patterns=(
            re.compile(r"\b(?:faint(?:ed|ing)?|passed\s+out|blacked\s+out|unconscious|everything\s+spinning)\b", re.IGNORECASE),
            re.compile(r"\b(?:behosh|bahut\s*(?:tez\s*)?chakkar|aankhon\s*ke\s*aage\s*andhera)\b", re.IGNORECASE),
            re.compile(r"(बेहोश|तेज\s*चक्कर|आंखों\s*के\s*आगे\s*अंधेरा)", re.IGNORECASE),
        ),
    ),
    SafetyTriggerRule(
        category="severe_bleeding_emergency",
        severity="critical",
        label="Severe bleeding or acute emergency",
        patterns=(
            re.compile(r"\b(?:heavy\s+bleeding|bleeding\s+(?:a\s+lot|badly)|call\s*(?:an\s*)?(?:ambulance|doctor\s*now|112|108))\b", re.IGNORECASE),
            re.compile(r"\b(?:bahut\s*khoon|khoon\s*(?:nikal|beh)\s*rah|turant\s*(?:doctor|madad|112|108))\b", re.IGNORECASE),
            re.compile(r"(बहुत\s*खून|तुरंत\s*मदद|एम्बुलेंस)", re.IGNORECASE),
        ),
    ),
)

_NEGATED_RE = re.compile(
    r"\b(?:no|not|never|didn'?t|nahi|nahin|koi)\s+(?:chest\s*pain|fall|faint|trouble\s*breathing)\b",
    re.IGNORECASE,
)


_GOODBYE_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(
        r"\b(?:good\s*bye|bye(?:\s*bye)?|see\s*you(?:\s*tomorrow)?|good\s*night|"
        r"talk\s*(?:to\s*you\s*)?(?:later|tomorrow)|end\s*(?:this|the)?\s*call|"
        r"hang\s*up|have\s+to\s+go|gotta\s+go)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(?:tata|chalt[ia]\s*hoon|rakht[ia]\s*hoon|phone\s*rakh\s*rah[ia]|"
        r"ab\s*rakht[ia]|shubh\s*ratri|baad\s*me(?:in)?\s*baat|"
        r"kal\s*baat\s*(?:kar(?:te|enge)|hog[ia])|ok\s*bye|achha\s*bye)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"(?:बाय|टाटा|अलविदा|शुभ\s*रात्रि|रखती\s*हूं|रखता\s*हूं|चलती\s*हूं|चलता\s*हूं|कल\s*बात\s*करेंगे|बाद\s*में\s*बात)",
        re.IGNORECASE,
    ),
)


def evaluate_call_ending(text: str) -> bool:
    """Return True when the elder's utterance clearly signals saying goodbye / ending the call."""
    cleaned = text.strip()
    if not cleaned:
        return False
    return any(pattern.search(cleaned) for pattern in _GOODBYE_PATTERNS)


def evaluate_live_safety(text: str) -> LiveSafetyResult | None:
    """Inspect the latest elder utterance synchronously for urgent red-flag phrases.

    Deterministic and <1ms so critical alerts trigger immediately during /chat turns
    even before post-call extraction runs.
    """
    cleaned = text.strip()
    if not cleaned:
        return None
    if _NEGATED_RE.search(cleaned):
        # Skip clear negative statements like "no chest pain today" unless another positive match exists.
        cleaned_without_neg = _NEGATED_RE.sub("", cleaned).strip()
        if not cleaned_without_neg:
            return None
        cleaned = cleaned_without_neg

    for rule in _SAFETY_RULES:
        for pattern in rule.patterns:
            match = pattern.search(cleaned)
            if match:
                phrase = match.group(0).strip()
                return LiveSafetyResult(
                    triggered=True,
                    severity=rule.severity,
                    category=rule.category,
                    matched_phrase=phrase,
                    message=f"Live call safety trigger ({rule.label}): \"{phrase}\"",
                )
    return None
