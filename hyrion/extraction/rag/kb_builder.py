"""Build the skills knowledge base for RAG: one row per (alias -> canonical skill).

Sources: ESCO skills (this publication uses the ESCO classification of the European Commission)
plus our own hand-written alias list for tech nicknames.
Each alias has a label_type; lookups prefer custom > preferred > alt > hidden.
"""
import re
from pathlib import Path

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[3]
KB_DIR = PROJECT_ROOT / "data" / "knowledge_base"
ESCO_FILE = KB_DIR / "skills_en.csv"
ALIASES_FILE = PROJECT_ROOT / "configs" / "skill_aliases.csv"
KB_OUT = KB_DIR / "skills_kb.parquet"

LABEL_PRIORITY = {"custom": 0, "preferred": 1, "alt": 2, "hidden": 3}
_TRAILING_BRACKETS = re.compile(r"\s*\([^)]*\)\s*$")  # "Python (computer programming)" -> "Python"


def normalize(text: str) -> str:
    """Lowercase, trim, and collapse spaces: the form used for matching."""
    return re.sub(r"\s+", " ", str(text).lower().strip())


def _variants(label: str) -> set:
    """A label plus its version without a trailing bracket."""
    label = str(label).strip()
    variants = {label}
    short = _TRAILING_BRACKETS.sub("", label).strip()
    if short:
        variants.add(short)
    return variants


def load_esco(path: Path = ESCO_FILE) -> pd.DataFrame:
    """Read ESCO skills and expand preferred, alternative and hidden labels into alias rows."""
    df = pd.read_csv(path, dtype=str).fillna("")
    required = {"conceptUri", "preferredLabel", "altLabels", "status", "skillType"}
    missing = required - set(df.columns)
    if missing:
        raise ValueError(f"ESCO file is missing columns: {sorted(missing)}")
    df = df[df["status"].str.lower() == "released"]

    rows = []
    for record in df.to_dict("records"):
        canonical_id = "esco:" + record["conceptUri"].rstrip("/").split("/")[-1]
        canonical_name = _TRAILING_BRACKETS.sub("", record["preferredLabel"]).strip() or record["preferredLabel"]
        labels = [(record["preferredLabel"], "preferred")]
        labels += [(line, "alt") for line in record.get("altLabels", "").split("\n") if line.strip()]
        labels += [(line, "hidden") for line in record.get("hiddenLabels", "").split("\n") if line.strip()]
        for label, label_type in labels:
            for alias in _variants(label):
                rows.append({
                    "canonical_id": canonical_id,
                    "canonical_name": canonical_name,
                    "alias": alias,
                    "label_type": label_type,
                    "skill_type": record["skillType"],
                    "source": "esco",
                })
    return pd.DataFrame(rows)


def load_custom_aliases(esco_kb: pd.DataFrame, path: Path = ALIASES_FILE) -> pd.DataFrame:
    """Add our tech nicknames. Link to ESCO only when an ESCO PREFERRED name matches exactly,
    so a specific tool (React) is never merged into a broad concept (JavaScript Framework)."""
    aliases = pd.read_csv(path, dtype=str, encoding="utf-8-sig").fillna("")
    aliases.columns = [column.strip() for column in aliases.columns]
    preferred = esco_kb[esco_kb["label_type"] == "preferred"]
    lookup = (preferred.assign(key=preferred["canonical_name"].map(normalize))
              .drop_duplicates("key").set_index("key"))
    rows = []
    for alias, canonical in aliases[["alias", "canonical_name"]].itertuples(index=False):
        key = normalize(canonical)
        if key in lookup.index:
            hit = lookup.loc[key]
            canonical_id, canonical_name = hit["canonical_id"], hit["canonical_name"]
            skill_type, source = hit["skill_type"], "custom->esco"
        else:
            canonical_id = "custom:" + re.sub(r"[^a-z0-9#+.]+", "-", key).strip("-")
            canonical_name, skill_type, source = canonical, "custom", "custom"
        for name in {alias, canonical}:
            rows.append({
                "canonical_id": canonical_id,
                "canonical_name": canonical_name,
                "alias": name,
                "label_type": "custom",
                "skill_type": skill_type,
                "source": source,
            })
    return pd.DataFrame(rows)


def build_kb() -> pd.DataFrame:
    esco = load_esco()
    custom = load_custom_aliases(esco)
    kb = pd.concat([custom, esco], ignore_index=True)
    kb["alias_norm"] = kb["alias"].map(normalize)
    kb["priority"] = kb["label_type"].map(LABEL_PRIORITY)
    kb = kb[kb["alias_norm"] != ""]
    kb = kb.sort_values("priority", kind="stable")
    return kb.drop_duplicates(["canonical_id", "alias_norm"]).reset_index(drop=True)


def exact_lookup(kb: pd.DataFrame, text: str) -> pd.DataFrame:
    """All skills whose alias equals the text, best label type first."""
    hits = kb[kb["alias_norm"] == normalize(text)]
    return hits.sort_values("priority", kind="stable").drop_duplicates("canonical_id")