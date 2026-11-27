"""Step 6b: test skill normalization, then measure it on all extracted job descriptions."""
import json
import sys
import time
from collections import Counter
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from hyrion.extraction.rag.kb_builder import KB_OUT, PROJECT_ROOT
from hyrion.extraction.rag.normalizer import SkillNormalizer

JOB_DIR = PROJECT_ROOT / "data" / "interim" / "extractions" / "job"


def main() -> None:
    kb = pd.read_parquet(KB_OUT)
    start = time.time()
    normalizer = SkillNormalizer(kb)
    print(f"Index built in {time.time() - start:.1f}s\n")

    print("Demo queries:")
    for query in ["Strong communication skills", "Linux/Unix Administration", "CI/CD",
                  "Coding and scripting language (PHP, Python, Perl and/or Ruby)",
                  "Automation/configuration management with Chef, Puppet or equivalent",
                  "Frontend development framework, language, ie React, NodeJS",
                  "Experience working under the Agile methodology"]:
        shown = ", ".join(f"{r['canonical_name']} [{r['method']}]" for r in normalizer.normalize(query))
        print(f"  {query[:55]:<57} -> {shown}")

    start = time.time()
    mention_outcome, result_methods, raw_examples = Counter(), Counter(), []
    files = sorted(JOB_DIR.glob("*.json"))
    for path in files:
        profile = json.loads(path.read_text(encoding="utf-8"))["profile"]
        for skill in profile["required_skills"] + profile["preferred_skills"]:
            results = normalizer.normalize(skill["name"])
            result_methods.update(r["method"] for r in results)
            recognised = any(r["method"] != "raw" for r in results)
            mention_outcome["recognised" if recognised else "raw only"] += 1
            if not recognised and len(raw_examples) < 15:
                raw_examples.append(skill["name"])

    total = sum(mention_outcome.values())
    print(f"\nSkill mentions in {len(files)} job descriptions: {total} (took {time.time() - start:.1f}s)")
    print(f"  recognised (at least one known skill): {mention_outcome['recognised'] / total:.0%}")
    print(f"  raw only:                              {mention_outcome['raw only'] / total:.0%}")
    print("  skills produced, by method:", dict(result_methods))
    print("\nSome mentions still raw only:")
    for name in raw_examples:
        print("   ", name)


if __name__ == "__main__":
    main()