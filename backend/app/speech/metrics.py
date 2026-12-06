import re

from app.speech.transliterate import devanagari_to_hinglish

PUNCT_RE = re.compile(r"[^\w\s]", re.UNICODE)


def normalize_text(text: str) -> list[str]:
    """Transliterate Devanagari, lowercase, strip punctuation, and tokenize."""
    hinglish = devanagari_to_hinglish(text)
    cleaned = PUNCT_RE.sub(" ", hinglish.lower())
    return [tok for tok in cleaned.split() if tok]


def compute_wer(reference: str, hypothesis: str) -> float:
    """Compute Word Error Rate (edit distance / reference word count)."""
    ref = normalize_text(reference)
    hyp = normalize_text(hypothesis)

    if not ref:
        return 0.0 if not hyp else 1.0

    rows = len(ref) + 1
    cols = len(hyp) + 1
    dp = [[0] * cols for _ in range(rows)]

    for i in range(rows):
        dp[i][0] = i
    for j in range(cols):
        dp[0][j] = j

    for i in range(1, rows):
        for j in range(1, cols):
            cost = 0 if ref[i - 1] == hyp[j - 1] else 1
            dp[i][j] = min(
                dp[i - 1][j] + 1,      # deletion
                dp[i][j - 1] + 1,      # insertion
                dp[i - 1][j - 1] + cost,  # substitution
            )

    return dp[-1][-1] / len(ref)


def keyword_recall(keywords: list[str], hypothesis: str) -> float:
    """Return fraction of critical keywords present in the normalized hypothesis."""
    if not keywords:
        return 1.0
    hyp_tokens = set(normalize_text(hypothesis))
    hits = sum(1 for kw in keywords if kw.lower() in hyp_tokens)
    return hits / len(keywords)
