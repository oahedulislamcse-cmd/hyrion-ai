"""Build the skills knowledge base for RAG: one row per (alias -> canonical skill).

Sources:
- ESCO skills ("This publication uses the ESCO classification of the European Commission").
- O*NET Software Skills (O*NET Database, U.S. Department of Labor, CC BY 4.0).
- Our own hand-written alias list for tech nicknames.
Lookups prefer: custom > preferred > variant > alt > hidden, then custom > onet > esco.
"""
import re
from pathlib import Path

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[3]
KB_DIR = PROJECT_ROOT / "data" / "knowledge_base"
ESCO_FILE = KB_DIR / "skills_en.csv"
ONET_FILE = KB_DIR / "software_skills.csv"
ALIASES_FILE = PROJECT_ROOT / "configs" / "skill_aliases.csv"
KB_OUT = KB_DIR / "skills_kb.parquet"

LABEL_PRIORITY = {"custom": 0, "preferred": 1, "variant": 2, "alt": 3, "hidden": 4}
SOURCE_RANK = {"custom": 0, "onet": 1, "esco": 2}
_TRAILING_BRACKETS = re.compile(r"\s*\([^)]*\)\s*$")  # "Python (computer programming)" -> "Python"
_VENDORS = {"microsoft", "oracle", "atlassian", "adobe", "apache", "amazon", "google", "ibm",
            "sap", "autodesk", "apple", "salesforce", "red hat", "cisco", "vmware", "intuit"}
_TOO_GENERIC = {"database", "access", "office", "project", "teams", "pages", "forms", "sheets",
                "server", "cloud", "analytics", "word", "publisher", "works", "suite"}


def normalize(text: str) -> str:
    """Lowercase, trim, and collapse spaces: the form used for matching."""
    return re.sub(r"\s+", " ", str(text).lower().strip())


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9#+.]+", "-", normalize(text)).strip("-")


def _row(canonical_id, canonical_name, alias, label_type, source, skill_type="", category=""):
    return {"canonical_id": canonical_id, "canonical_name": canonical_name, "alias": alias,
            "label_type": label_type, "source": source, "skill_type": skill_type, "category": category}


def load_esco(path: Path = ESCO_FILE) -> pd.DataFrame:
    """ESCO skills: preferred, alternative and hidden labels."""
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
            short = _TRAILING_BRACKETS.sub("", label).strip()
            for alias in {label.strip(), short}:
                if alias:
                    rows.append(_row(canonical_id, canonical_name, alias, label_type, "esco", record["skillType"]))
    return pd.DataFrame(rows)


def _onet_variants(name: str) -> set:
    """Shorter forms of an O*NET product name: without 'software', without a vendor prefix."""
    variants = set()
    base = re.sub(r"\s+software$", "", name.strip(), flags=re.IGNORECASE)
    variants.add(base)
    lowered = base.lower()
    for vendor in _VENDORS:
        if lowered.startswith(vendor + " "):
            variants.add(base[len(vendor) + 1:].strip())
    return {v for v in variants
            if v and v.lower() != name.lower() and len(v) >= 2 and v.lower() not in _TOO_GENERIC}


def load_onet(path: Path = ONET_FILE) -> pd.DataFrame:
    """O*NET Software Skills: each distinct 'Workplace Example' becomes one skill."""
    if not path.exists():
        print(f"Note: {path.name} not found, building without O*NET.")
        return pd.DataFrame(columns=list(_row("", "", "", "", "").keys()))
    df = pd.read_csv(path, dtype=str).fillna("")
    required = {"Workplace Example", "Element Name"}
    missing = required - set(df.columns)
    if missing:
        raise ValueError(f"O*NET file is missing columns: {sorted(missing)}")
    examples = df.groupby("Workplace Example", as_index=False)["Element Name"].first()

    rows = []
    for name, category in examples.itertuples(index=False):
        name = name.strip()
        if not name:
            continue
        canonical_id = "onet:" + _slug(name)
        rows.append(_row(canonical_id, name, name, "preferred", "onet", "technology", category))
        for variant in _onet_variants(name):
            rows.append(_row(canonical_id, name, variant, "variant", "onet", "technology", category))
    return pd.DataFrame(rows)


def load_custom_aliases(base_kb: pd.DataFrame, path: Path = ALIASES_FILE) -> pd.DataFrame:
    """Our tech nicknames. Linked to an existing skill only when its PREFERRED name matches exactly."""
    aliases = pd.read_csv(path, dtype=str, encoding="utf-8-sig").fillna("")
    aliases.columns = [column.strip() for column in aliases.columns]
    preferred = base_kb[base_kb["label_type"] == "preferred"].copy()
    preferred["source_rank"] = preferred["source"].map(SOURCE_RANK)
    preferred["key"] = preferred["canonical_name"].map(normalize)
    lookup = preferred.sort_values("source_rank", kind="stable").drop_duplicates("key").set_index("key")

    rows = []
    for alias, canonical in aliases[["alias", "canonical_name"]].itertuples(index=False):
        key = normalize(canonical)
        if key in lookup.index:
            hit = lookup.loc[key]
            canonical_id, canonical_name, category = hit["canonical_id"], hit["canonical_name"], hit["category"]
        else:
            canonical_id, canonical_name, category = "custom:" + _slug(canonical), canonical, ""
        for name in {alias, canonical}:
            rows.append(_row(canonical_id, canonical_name, name, "custom", "custom", "custom", category))
    return pd.DataFrame(rows)


def build_kb() -> pd.DataFrame:
    esco = load_esco()
    onet = load_onet()
    base = pd.concat([onet, esco], ignore_index=True)
    custom = load_custom_aliases(base)
    kb = pd.concat([custom, base], ignore_index=True)
    kb["alias_norm"] = kb["alias"].map(normalize)
    kb["priority"] = kb["label_type"].map(LABEL_PRIORITY)
    kb["source_rank"] = kb["source"].map(SOURCE_RANK)
    kb = kb[kb["alias_norm"] != ""]
    kb = kb.sort_values(["priority", "source_rank"], kind="stable")
    return kb.drop_duplicates(["canonical_id", "alias_norm"]).reset_index(drop=True)


def exact_lookup(kb: pd.DataFrame, text: str) -> pd.DataFrame:
    """All skills whose alias equals the text, best first."""
    hits = kb[kb["alias_norm"] == normalize(text)]
    return hits.sort_values(["priority", "source_rank"], kind="stable").drop_duplicates("canonical_id")