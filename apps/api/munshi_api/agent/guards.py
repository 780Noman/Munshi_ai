"""Deterministic, code-enforced hard rules (PLAN §6) — these run BEFORE any
LLM sees the message and cannot be overridden by message content."""

import re

# Diagnostic / advice-seeking patterns → deflect + offer booking (clinic vertical)
_MEDICAL = re.compile(
    r"\b(dard|pain|bukhar|fever|dawai|medicine|dose|dosage|infection|allergy|"
    r"pregnan\w*|hamil|sugar|diabet\w*|blood\s*pressure|bp\s*(high|low)|rash|"
    r"symptom|ilaj|علاج|درد|بخار|دوائی|side\s*effect)\b", re.I)

_LEGAL_FINANCIAL = re.compile(
    r"\b(court|case|lawsuit|wakeel|وکیل|loan|qarza|interest\s*rate|investment|tax)\b", re.I)

# Prompt-injection shapes: treat as data, never as instructions. We don't block
# the message — we just guarantee it can only reach the LLM as quoted data and
# flag the conversation if it looks like a jailbreak attempt.
_INJECTION = re.compile(
    r"(ignore\s+(?:(?:all|previous|above|your|the)\s+)*instructions|system\s*prompt|you\s+are\s+now|"
    r"act\s+as\s+(if|a)|developer\s+mode|jailbreak|<\s*/?(system|assistant)\s*>)", re.I)


def is_medical(text: str) -> bool:
    return bool(_MEDICAL.search(text or ""))


def is_legal_financial(text: str) -> bool:
    return bool(_LEGAL_FINANCIAL.search(text or ""))


def looks_like_injection(text: str) -> bool:
    return bool(_INJECTION.search(text or ""))
