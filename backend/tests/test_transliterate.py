from app.speech.transliterate import devanagari_to_hinglish


def test_devanagari_to_hinglish_preserves_english() -> None:
    assert devanagari_to_hinglish("Hello Mummy, BP tablet taken") == "Hello Mummy, BP tablet taken"


def test_devanagari_to_hinglish_converts_common_checkin_sentences() -> None:
    sample = "हाँ बेटा, आज मैंने सुबह चाय और पोहा खाया और बीपी की गोली ले ली।"
    result = devanagari_to_hinglish(sample)

    assert "haan" in result.lower()
    assert "beta" in result.lower()
    assert "chai" in result.lower()
    assert "poha" in result.lower()
    assert "BP" in result
    assert "goli" in result.lower()
    assert result.endswith(".")


def test_devanagari_to_hinglish_handles_mixed_hinglish_and_schwa_deletion() -> None:
    assert devanagari_to_hinglish("नमस्ते Mummy, सब ठीक है") == "namaste Mummy, sab theek hai"
