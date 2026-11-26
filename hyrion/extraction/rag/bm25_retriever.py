"""BM25 keyword retrieval over the skills knowledge base (no embeddings, no SBERT)."""
import re

import numpy as np
import pandas as pd
from rank_bm25 import BM25Okapi


def tokenize(text: str) -> list:
    """Split into lowercase words, keeping symbols that matter in tech names (C++, C#, .NET)."""
    tokens = re.findall(r"[a-z0-9+#.]+", str(text).lower())
    return [token.strip(".") for token in tokens if token.strip(".")]


class SkillRetriever:
    """Finds the knowledge-base skills whose names are most similar to a query."""

    def __init__(self, kb: pd.DataFrame, pool: int = 50):
        self.kb = kb.reset_index(drop=True)
        self.pool = pool
        self.bm25 = BM25Okapi([tokenize(alias) or ["_"] for alias in self.kb["alias_norm"]])

    def search(self, text: str, k: int = 5) -> list:
        """Top-k distinct skills for the query, best BM25 score first."""
        tokens = tokenize(text)
        if not tokens:
            return []
        scores = self.bm25.get_scores(tokens)
        n = min(self.pool, len(scores))
        top = np.argpartition(scores, -n)[-n:]
        top = top[np.argsort(-scores[top])]

        results, seen = [], set()
        for index in top:
            if scores[index] <= 0:
                break
            row = self.kb.iloc[index]
            if row["canonical_id"] in seen:
                continue
            seen.add(row["canonical_id"])
            results.append({
                "canonical_id": row["canonical_id"],
                "canonical_name": row["canonical_name"],
                "alias": row["alias"],
                "label_type": row["label_type"],
                "score": round(float(scores[index]), 3),
            })
            if len(results) == k:
                break
        return results