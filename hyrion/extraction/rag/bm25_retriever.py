"""BM25 keyword retrieval over the skills knowledge base (no embeddings, no SBERT).

Uses an inverted index, so each search only scores aliases that share a word with the query.
"""
import math
import re
from collections import Counter, defaultdict

import numpy as np
import pandas as pd


def tokenize(text: str) -> list:
    """Split into lowercase words, keeping symbols that matter in tech names (C++, C#, .NET)."""
    tokens = re.findall(r"[a-z0-9+#.]+", str(text).lower())
    return [token.strip(".") for token in tokens if token.strip(".")]


class SkillRetriever:
    def __init__(self, kb: pd.DataFrame, k1: float = 1.5, b: float = 0.75):
        self.kb = kb.reset_index(drop=True)
        self.k1, self.b = k1, b
        docs = [tokenize(alias) for alias in self.kb["alias_norm"]]
        self.doc_len = np.array([len(doc) for doc in docs], dtype=float)
        self.avg_len = float(self.doc_len.mean()) or 1.0
        self.index = defaultdict(list)  # word -> [(alias row, count)]
        for row_index, doc in enumerate(docs):
            for token, count in Counter(doc).items():
                self.index[token].append((row_index, count))
        n_docs = len(docs)
        self.idf = {token: math.log((n_docs - len(postings) + 0.5) / (len(postings) + 0.5) + 1)
                    for token, postings in self.index.items()}

    def search(self, text: str, k: int = 5) -> list:
        """Top-k distinct skills for the query, best BM25 score first."""
        scores = defaultdict(float)
        for token in set(tokenize(text)):
            for row_index, count in self.index.get(token, []):
                norm = 1 - self.b + self.b * self.doc_len[row_index] / self.avg_len
                scores[row_index] += self.idf[token] * count * (self.k1 + 1) / (count + self.k1 * norm)

        results, seen = [], set()
        for row_index, score in sorted(scores.items(), key=lambda item: -item[1]):
            row = self.kb.iloc[row_index]
            if row["canonical_id"] in seen:
                continue
            seen.add(row["canonical_id"])
            results.append({
                "canonical_id": row["canonical_id"],
                "canonical_name": row["canonical_name"],
                "alias": row["alias"],
                "source": row["source"],
                "score": round(score, 3),
            })
            if len(results) == k:
                break
        return results