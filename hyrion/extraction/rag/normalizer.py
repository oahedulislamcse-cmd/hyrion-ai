"""Map a raw skill name to a canonical skill: exact match first, then BM25 + spelling check."""
from rapidfuzz import fuzz

from hyrion.extraction.rag.bm25_retriever import SkillRetriever
from hyrion.extraction.rag.kb_builder import normalize

FUZZY_ACCEPT = 90  # accept a BM25 candidate only if spelling similarity is at least this (0-100)


class SkillNormalizer:
    def __init__(self, kb, retriever: SkillRetriever):
        best_first = kb.sort_values("priority", kind="stable").drop_duplicates("alias_norm")
        self.exact = best_first.set_index("alias_norm")[["canonical_id", "canonical_name", "label_type"]].to_dict("index")
        self.retriever = retriever
        self._cache = {}

    def normalize(self, raw: str) -> dict:
        key = normalize(raw)
        if key not in self._cache:
            self._cache[key] = self._resolve(raw, key)
        return self._cache[key]

    def _resolve(self, raw: str, key: str) -> dict:
        if key in self.exact:
            hit = self.exact[key]
            return {"raw": raw, "canonical_id": hit["canonical_id"], "canonical_name": hit["canonical_name"],
                    "method": "exact", "candidates": []}

        candidates = self.retriever.search(raw, k=5)
        for candidate in candidates:
            candidate["similarity"] = fuzz.token_sort_ratio(key, normalize(candidate["alias"]))
        candidates.sort(key=lambda c: -c["similarity"])

        if candidates and candidates[0]["similarity"] >= FUZZY_ACCEPT:
            best = candidates[0]
            return {"raw": raw, "canonical_id": best["canonical_id"], "canonical_name": best["canonical_name"],
                    "method": "fuzzy", "candidates": candidates}
        return {"raw": raw, "canonical_id": None, "canonical_name": None,
                "method": "ambiguous" if candidates else "unmapped", "candidates": candidates}