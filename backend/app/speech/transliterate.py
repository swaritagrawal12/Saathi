import re

DEVANAGARI_BLOCK_RE = re.compile(r"[\u0900-\u0963\u0966-\u097F]+")

VOWELS: dict[str, str] = {
    "अ": "a",
    "आ": "aa",
    "इ": "i",
    "ई": "ee",
    "उ": "u",
    "ऊ": "oo",
    "ऋ": "ri",
    "ए": "e",
    "ऐ": "ai",
    "ओ": "o",
    "औ": "au",
    "ऑ": "o",
    "ऍ": "e",
}

MATRAS: dict[str, str] = {
    "ा": "a",
    "ि": "i",
    "ी": "i",
    "ु": "u",
    "ू": "oo",
    "ृ": "ri",
    "े": "e",
    "ै": "ai",
    "ो": "o",
    "ौ": "au",
    "ॉ": "o",
    "ॅ": "e",
}

CONSONANTS: dict[str, str] = {
    "क": "k",
    "ख": "kh",
    "ग": "g",
    "घ": "gh",
    "ङ": "n",
    "च": "ch",
    "छ": "chh",
    "ज": "j",
    "झ": "jh",
    "ञ": "n",
    "ट": "t",
    "ठ": "th",
    "ड": "d",
    "ढ": "dh",
    "ण": "n",
    "त": "t",
    "थ": "th",
    "द": "d",
    "ध": "dh",
    "न": "n",
    "प": "p",
    "फ": "ph",
    "ब": "b",
    "भ": "bh",
    "म": "m",
    "य": "y",
    "र": "r",
    "ल": "l",
    "व": "v",
    "श": "sh",
    "ष": "sh",
    "स": "s",
    "ह": "h",
    "क़": "q",
    "ख़": "kh",
    "ग़": "gh",
    "ज़": "z",
    "ड़": "d",
    "ढ़": "dh",
    "फ़": "f",
    "य़": "y",
    "ळ": "l",
}

NUKTA = "़"
HALANT = "्"
ANUSVARA_CHARS = {"ं", "ँ"}
VISARGA = "ः"
DIGITS: dict[str, str] = {
    "०": "0",
    "१": "1",
    "२": "2",
    "३": "3",
    "४": "4",
    "५": "5",
    "६": "6",
    "७": "7",
    "८": "8",
    "९": "9",
}

COMMON_WORDS: dict[str, str] = {
    "मैं": "main",
    "हूँ": "hoon",
    "हूं": "hoon",
    "हैं": "hain",
    "है": "hai",
    "हाँ": "haan",
    "हां": "haan",
    "नहीं": "nahi",
    "नही": "nahi",
    "क्यों": "kyon",
    "क्या": "kya",
    "चाय": "chai",
    "मम्मी": "Mummy",
    "दादी": "Dadi",
    "साथी": "Saathi",
    "बीपी": "BP",
    "टीवी": "TV",
    "एआई": "AI",
    "डॉक्टर": "doctor",
    "टेबलेट": "tablet",
    "टैबलेट": "tablet",
    "दर्द": "dard",
    "घुटने": "ghutne",
    "ठीक": "theek",
    "नींद": "neend",
    "सुबह": "subah",
    "शाम": "shaam",
    "रात": "raat",
    "आज": "aaj",
    "कल": "kal",
    "अच्छा": "accha",
    "अच्छी": "acchi",
    "अच्छे": "acche",
    "बेटा": "beta",
    "खाया": "khaya",
    "खाई": "khayi",
    "पी": "pi",
    "ली": "li",
    "गई": "gayi",
    "गया": "gaya",
    "रही": "rahi",
    "रहा": "raha",
    "हुआ": "hua",
    "हुई": "hui",
    "और": "aur",
    "मेरे": "mere",
    "मेरा": "mera",
    "मेरी": "meri",
    "आप": "aap",
    "आपका": "aapka",
    "आपकी": "aapki",
    "थोड़ा": "thoda",
    "थोड़ी": "thodi",
}


def _transliterate_word(word: str) -> str:
    if word in COMMON_WORDS:
        return COMMON_WORDS[word]

    out: list[str] = []
    i = 0
    n = len(word)

    while i < n:
        ch = word[i]

        if ch in DIGITS:
            out.append(DIGITS[ch])
            i += 1
            continue

        if ch in VOWELS:
            out.append(VOWELS[ch])
            i += 1
            continue

        if ch in ANUSVARA_CHARS:
            next_ch = word[i + 1] if i + 1 < n else ""
            out.append("m" if next_ch in {"प", "फ", "ब", "भ", "म"} else "n")
            i += 1
            continue

        if ch == VISARGA:
            out.append("h")
            i += 1
            continue

        if ch == "।":
            out.append(".")
            i += 1
            continue

        # Handle consonant + optional nukta
        cons_key = ch
        if i + 1 < n and word[i + 1] == NUKTA and (ch + NUKTA) in CONSONANTS:
            cons_key = ch + NUKTA
            i += 2
        elif ch in CONSONANTS:
            i += 1
        else:
            # Skip stray diacritics or copy unknown char
            if ch not in MATRAS and ch not in (HALANT, NUKTA):
                out.append(ch)
            i += 1
            continue

        out.append(CONSONANTS[cons_key])

        if i < n and word[i] == HALANT:
            i += 1
            continue

        if i < n and word[i] in MATRAS:
            out.append(MATRAS[word[i]])
            i += 1
            continue

        # Inherent schwa 'a': drop at end of word (unless single-consonant word)
        at_word_end = i >= n or (i == n - 1 and word[i] in ANUSVARA_CHARS)
        is_first_and_only = len(out) == 1 and i >= n
        if not at_word_end or is_first_and_only:
            out.append("a")

    return "".join(out)


def devanagari_to_hinglish(text: str) -> str:
    """Convert any Devanagari spans in text into readable Romanized Hinglish."""
    if not DEVANAGARI_BLOCK_RE.search(text):
        return text

    converted = DEVANAGARI_BLOCK_RE.sub(
        lambda m: _transliterate_word(m.group(0)),
        text,
    )
    return converted.replace("।", ".")
