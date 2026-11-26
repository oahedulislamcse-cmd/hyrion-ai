"""Step 6a: build the skills knowledge base and test a few exact lookups."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from hyrion.extraction.rag.kb_builder import KB_OUT, build_kb, exact_lookup


def main() -> None:
    kb = build_kb()
    KB_OUT.parent.mkdir(parents=True, exist_ok=True)
    kb.to_parquet(KB_OUT, index=False)

    print(f"Alias rows:        {len(kb)}")
    print(f"Canonical skills:  {kb['canonical_id'].nunique()}")
    print("Rows by source:")
    print(kb["source"].value_counts().to_string())

    print("\nExact lookups:")
    for query in ["Python", "ReactJS", "React", "Angular", "k8s", "JavaScript",
        "project management", "MS Excel", "teamwork"]:
        hits = exact_lookup(kb, query)
        best = f"{hits.iloc[0]['canonical_name']} ({hits.iloc[0]['label_type']})" if len(hits) else "NOT FOUND"
        print(f"  {query:<20} -> best: {best} | candidates: {len(hits)}")
    print(f"\nSaved -> {KB_OUT}")


if __name__ == "__main__":
    main()