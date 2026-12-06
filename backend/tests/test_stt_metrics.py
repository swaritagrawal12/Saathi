import pytest

from app.speech.metrics import compute_wer, keyword_recall, normalize_text


def test_normalize_text_strips_punctuation_and_case() -> None:
    assert normalize_text("Haan, BP ki goli le li!") == ["haan", "bp", "ki", "goli", "le", "li"]
    assert normalize_text("हाँ, बीपी की गोली ले ली!") == ["haan", "bp", "ki", "goli", "le", "li"]


def test_compute_wer_exact_and_partial_matches() -> None:
    assert compute_wer("Namaste beta, main theek hoon.", "namaste beta main theek hoon") == 0.0
    # 1 substitution ("theek" -> "thik") out of 5 reference words = 0.2
    assert compute_wer("Namaste beta main theek hoon", "Namaste beta main thik hoon") == pytest.approx(0.2)
    assert compute_wer("", "") == 0.0
    assert compute_wer("", "extra") == 1.0


def test_keyword_recall_checks_critical_health_terms() -> None:
    assert keyword_recall(["bp", "goli", "subah"], "Haan subah ki BP goli kha li") == pytest.approx(1.0)
    assert keyword_recall(["bp", "goli"], "Haan goli kha li") == pytest.approx(0.5)
