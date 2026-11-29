"""Remove contact details before text is sent to the LLM (privacy).

Removes emails, phone numbers and web links. Person names are NOT reliably detectable
with simple rules; this is documented as a limitation.
"""
import re

EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
URL = re.compile(r"(?:https?://|www\.)\S+|\b(?:linkedin|github)\.com/\S+", re.IGNORECASE)
PHONE_CANDIDATE = re.compile(r"(?<![\w])\+?\d[\d\s().-]{7,}\d(?![\w])")


def _phone(match: re.Match) -> str:
    digits = re.sub(r"\D", "", match.group())
    return "[PHONE]" if 9 <= len(digits) <= 15 else match.group()  # years like '2019 - 2022' are kept


def redact_contacts(text: str) -> tuple:
    """Returns (redacted text, counts of what was removed)."""
    counts = {"emails": len(EMAIL.findall(text)), "links": len(URL.findall(text))}
    text = EMAIL.sub("[EMAIL]", text)
    text = URL.sub("[LINK]", text)
    before = text.count("[PHONE]")
    text = PHONE_CANDIDATE.sub(_phone, text)
    counts["phones"] = text.count("[PHONE]") - before
    return text, counts