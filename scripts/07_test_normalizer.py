"""Step 6b: test skill normalization, then measure it on the job descriptions extracted so far."""
import json
import sys
import time
from collections import Counter
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from hyrion.extraction.rag.bm25_retriever import SkillRetriever
from hyrion.extraction.rag.kb_builder import KB_OUT, PROJECT_ROOT
from hyrion.extraction.rag.normalizer import SkillNormalizer

JOB_DIR = PROJECT_ROOT / "data" / "interim" / "extractions" / "job"


def main() -> None:
    kb = pd.read_parquet(KB_OUT)
    start = time.time()
    normalizer = SkillNormalizer(kb, SkillRetriever(kb))
    print(f"Index built in {time.time() - start:.1f}s\n")

    print("Demo queries:")
    for query in ["teamwork", "React Native development", "REST APIs", "machine-learning",
                  "Microsoft Office Suite", "communication skills", "PySpark"]:
        result = normalizer.normalize(query)
        top = [f"{c['canonical_name']} ({c['similarity']})" for c in result["candidates"][:3]]
        print(f"  {query:<26} -> {result['method']:<9} {result['canonical_name'] or ''}  | top: {top}")

    counts, ambiguous = Counter(), []
    files = sorted(JOB_DIR.glob("*.json"))
    for path in files:
        profile = json.loads(path.read_text(encoding="utf-8"))["profile"]
        for skill in profile["required_skills"] + profile["preferred_skills"]:
            result = normalizer.normalize(skill["name"])
            counts[result["method"]] += 1
            if result["method"] == "ambiguous" and len(ambiguous) < 15:
                best = result["candidates"][0]
                ambiguous.append(f"{skill['name']!r} -> best guess {best['canonical_name']!r} ({best['similarity']})")

    total = sum(counts.values())
    print(f"\nSkill mentions in {len(files)} job descriptions: {total}")
    for method in ["exact", "fuzzy", "ambiguous", "unmapped"]:
        print(f"  {method:<10} {counts[method]:>6}  ({counts[method] / max(total, 1):.0%})")
    print("\nSome ambiguous examples:")
    for line in ambiguous:
        print("  ", line)


if __name__ == "__main__":
    main()