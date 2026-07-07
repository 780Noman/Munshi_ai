"""Per-message language/script detection (D1).

Three registers: 'ur' (Urdu script), 'ur_roman' (Roman Urdu), 'en'.
Heuristics first (cheap, deterministic); the agent may refine with an LLM tag
for ambiguous short messages, but heuristics decide ties so replies are stable.
"""

import re

# Arabic/Urdu unicode block (incl. Urdu-specific letters like ے ٹ ڑ ں)
_URDU_SCRIPT = re.compile(r"[؀-ۿݐ-ݿ]")

# High-signal Roman-Urdu tokens that rarely appear in English chat
_ROMAN_URDU_WORDS = {
    "aap", "ap", "hai", "hain", "hy", "ha", "nahi", "nhi", "han", "haan", "ji",
    "kal", "aj", "aaj", "parso", "bajay", "baje", "bje", "kitna", "kitni", "kitne",
    "karo", "karna", "krna", "kro", "kar", "ker", "chahiye", "chahye", "chaiye",
    "mujhe", "mjhe", "mera", "meri", "apka", "apki", "kya", "kia", "kyu", "kyun",
    "acha", "theek", "thik", "shukriya", "mehrbani", "band", "khula", "khuli",
    "waqt", "time", "din", "raat", "subah", "sham", "dopahar", "jumma", "juma",
    "paisa", "paise", "rupay", "rupee", "qeemat", "rate", "kitnay", "krwana",
    "karwana", "banwana", "katwana", "lagwana", "milega", "milegi", "hoga", "hogi",
    "salam", "assalam", "walaikum", "bhai", "baji", "appointment", "booking",
}

_WORD = re.compile(r"[a-zA-Z']+")


def detect_lang(text: str) -> str:
    """Return 'ur' | 'ur_roman' | 'en' for a customer message."""
    if not text or not text.strip():
        return "en"
    if _URDU_SCRIPT.search(text):
        return "ur"
    words = [w.lower() for w in _WORD.findall(text)]
    if not words:
        return "en"
    hits = sum(1 for w in words if w in _ROMAN_URDU_WORDS)
    # short messages: one strong hit is enough; longer: ≥20% density
    if (len(words) <= 4 and hits >= 1) or (len(words) > 4 and hits / len(words) >= 0.2):
        return "ur_roman"
    return "en"
