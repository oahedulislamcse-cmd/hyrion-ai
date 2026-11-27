"""Map raw skill names to canonical skills.

Order: clean -> exact match -> BM25 + spelling check -> skills found INSIDE the phrase -> keep as raw.
A wrong match is worse than no match, so unrecognized skills keep their own cleaned name.
"""
import re

from rapidfuzz import fuzz

from hyrion.extraction.rag.bm25_retriever import SkillRetriever, tokenize
from hyrion.extraction.rag.kb_builder import normalize

FUZZY_ACCEPT = 90
MAX_NGRAM = 4
_PREFIXES = ("working knowledge of", "hands on experience with", "hands on experience in",
             "experience with", "experience in", "knowledge of", "proficiency in", "proficiency with",
             "proficient in", "proficient with", "familiarity with", "familiar with", "understanding of",
             "expertise in", "strong", "excellent", "good", "basic", "advanced", "solid")
_SUFFIXES = ("skills", "skill", "experience", "knowledge", "proficiency", "abilities", "ability")
# single words that are product names but also everyday words: never matched inside a phrase
_AMBIGUOUS_WORDS = {"box", "go", "access", "mail", "maps", "notes", "calendar", "drive", "photos",
                    "flow", "edge", "bridge", "shell", "lens", "dynamics", "excel", "chrome", "visual"}


def clean_skill_name(raw: str) -> str:
    """'Strong communication skills' -> 'communication'; 'machine-learning' -> 'machine learning'."""
    text = normalize(raw).replace("-", " ").replace("_", " ")
    text = re.sub(r"\s+", " ", text).strip(" .,;:")
    changed = True
    while changed:
        changed = False
        for prefix in _PREFIXES:
            if text.startswith(prefix + " "):
                text, changed = text[len(prefix) + 1:].strip(), True
        for suffix in _SUFFIXES:
            if text.endswith(" " + suffix):
                text, changed = text[: -len(suffix) - 1].strip(), True
    return text


def split_skill_name(raw: str) -> list:
    """'Linux/Unix Administration' -> two parts; 'CI/CD' and 'TCP/IP' stay whole."""
    parts = [part.strip() for part in str(raw).split("/")]
    if len(parts) > 1 and all(len(part) >= 3 for part in parts):
        return parts
    return [str(raw)]


class SkillNormalizer:
    def __init__(self, kb, retriever: SkillRetriever = None):
        ordered = kb.sort_values(["priority", "source_rank"], kind="stable").drop_duplicates("alias_norm")
        self.exact = ordered.set_index("alias_norm")[["canonical_id", "canonical_name", "source"]].to_dict("index")
        self.phrase_index = self._build_phrase_index(ordered)
        self.retriever = retriever or SkillRetriever(kb)
        self._cache = {}

    @staticmethod
    def _build_phrase_index(ordered) -> dict:
        """Names that are safe to look for inside longer phrases."""
        index = {}
        for record in ordered.to_dict("records"):
            tokens = tokenize(record["alias_norm"])
            if not tokens or len(tokens) > MAX_NGRAM:
                continue
            key = " ".join(tokens)
            if len(tokens) == 1:
                is_tech = record["source"] in ("onet", "custom")
                if not is_tech or len(key) < 2 or key in _AMBIGUOUS_WORDS:
                    continue
            index.setdefault(key, {"canonical_id": record["canonical_id"],
                                   "canonical_name": record["canonical_name"], "source": record["source"]})
        return index

    def normalize(self, raw: str) -> list:
        """Returns a list: one raw phrase can contain several skills."""
        results = []
        for part in split_skill_name(raw):
            key = clean_skill_name(part)
            if key not in self._cache:
                self._cache[key] = self._resolve(part, key)
            results.extend(self._cache[key])
        unique, seen = [], set()
        for result in results:
            if result["canonical_id"] not in seen:
                seen.add(result["canonical_id"])
                unique.append(result)
        return unique

    def _resolve(self, raw: str, key: str) -> list:
        if not key:
            return []
        for lookup_key in (normalize(raw), key):
            if lookup_key in self.exact:
                return [{**self.exact[lookup_key], "method": "exact"}]

        candidates = self.retriever.search(key, k=5)
        query_tokens = " ".join(tokenize(key))
        for candidate in candidates:
            candidate["similarity"] = round(fuzz.token_sort_ratio(query_tokens, " ".join(tokenize(candidate["alias"]))), 1)
        candidates.sort(key=lambda c: -c["similarity"])
        if candidates and candidates[0]["similarity"] >= FUZZY_ACCEPT:
            best = candidates[0]
            return [{"canonical_id": best["canonical_id"], "canonical_name": best["canonical_name"],
                     "source": best["source"], "method": "fuzzy"}]

        contained = self._find_contained(key)
        if contained:
            return contained
        return [{"canonical_id": "raw:" + key, "canonical_name": key, "source": "raw", "method": "raw"}]

    def _find_contained(self, key: str) -> list:
        """Find dictionary names inside a longer phrase, longest names first, without overlaps."""
        tokens = tokenize(key)
        covered = [False] * len(tokens)
        found = []
        for size in range(min(MAX_NGRAM, len(tokens)), 0, -1):
            for start in range(len(tokens) - size + 1):
                if any(covered[start:start + size]):
                    continue
                hit = self.phrase_index.get(" ".join(tokens[start:start + size]))
                if hit:
                    found.append({**hit, "method": "contained"})
                    covered[start:start + size] = [True] * size
        return found