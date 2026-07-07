"""Pure shared-package tests: phone, money, language detection, i18n."""

import pytest

from munshi_shared.i18n import t
from munshi_shared.lang import detect_lang
from munshi_shared.money import paisa_from_rupees, rupees
from munshi_shared.phone import is_pk_phone, normalize_pk_phone


@pytest.mark.parametrize("raw,expected", [
    ("03001234567", "+923001234567"),
    ("923001234567", "+923001234567"),
    ("+92 300 1234567", "+923001234567"),
    ("0092-300-1234567", "+923001234567"),
    ("+923001234567", "+923001234567"),
    ("3001234567", "+923001234567"),
])
def test_phone_normalization(raw: str, expected: str) -> None:
    assert normalize_pk_phone(raw) == expected


@pytest.mark.parametrize("bad", ["", "12345", "abc", "+14155550100000"])
def test_phone_rejects_garbage(bad: str) -> None:
    assert not is_pk_phone(bad)


def test_money_formatting() -> None:
    assert rupees(150000) == "Rs 1,500"
    assert rupees(150050) == "Rs 1,500.50"
    assert paisa_from_rupees(1500) == 150000


@pytest.mark.parametrize("text,lang", [
    ("kal 3 bajay slot hai?", "ur_roman"),
    ("aj appointment chahiye", "ur_roman"),
    ("کل تین بجے وقت ملے گا؟", "ur"),
    ("Do you have a slot tomorrow at 3pm?", "en"),
    ("haircut price kitna hai", "ur_roman"),
    ("What are your timings?", "en"),
    ("salam", "ur_roman"),
])
def test_language_detection(text: str, lang: str) -> None:
    assert detect_lang(text) == lang


def test_i18n_all_langs_cover_english_keys() -> None:
    from munshi_shared.i18n import en, ur, ur_roman

    for catalog in (ur.STRINGS, ur_roman.STRINGS):
        missing = set(en.STRINGS) - set(catalog)
        assert not missing, f"missing i18n keys: {missing}"


def test_i18n_formatting() -> None:
    out = t("greeting", "ur_roman", business="Glow Salon")
    assert "Glow Salon" in out
    out = t("greeting", "nope-lang", business="X")  # falls back to en
    assert "X" in out
