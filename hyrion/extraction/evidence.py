"""Drop extracted items that cannot be found in the source text (hallucination check)."""
import re


def _normalize(text: str) -> str:
    """Lowercase and keep only letters and digits, so spacing and punctuation differences don't matter."""
    return re.sub(r"[^a-z0-9]", "", str(text).lower())


def _name_in_text(name: str, source_lower: str) -> bool:
    """True if the item's name appears in the text as a whole word (so 'C' does not match 'cloud')."""
    name = re.sub(r"\s+", " ", str(name).strip().lower())
    if not _normalize(name):
        return False
    pattern = r"(?<![a-z0-9+#])" + re.escape(name) + r"(?![a-z0-9+#])"  # keeps C, C++ and C# apart
    return re.search(pattern, source_lower) is not None


def check_evidence(profile, source_text: str) -> tuple:
    """Keep an item if its quote is in the text, or else its name is. Drop it otherwise."""
    source_norm = _normalize(source_text)
    source_lower = re.sub(r"\s+", " ", str(source_text).lower())
    report = {"kept": 0, "kept_by_quote": 0, "kept_by_name": 0, "dropped": []}

    for field_name, value in profile:
        if not isinstance(value, list) or not value or not all(hasattr(item, "evidence") for item in value):
            continue
        kept = []
        for item in value:
            label = getattr(item, "name", None) or getattr(item, "title", None)
            quote = _normalize(item.evidence)
            if quote and quote in source_norm:
                kept.append(item)
                report["kept_by_quote"] += 1
            elif label and _name_in_text(label, source_lower):
                kept.append(item)
                report["kept_by_name"] += 1
            else:
                report["dropped"].append({"field": field_name, "item": item.model_dump()})
        setattr(profile, field_name, kept)
        report["kept"] += len(kept)
    return profile, report