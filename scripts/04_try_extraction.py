"""Step 5a: extract ONE resume and ONE job description, and measure token usage."""
import json
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from hyrion.data.splits import PROCESSED_DIR
from hyrion.extraction.evidence import check_evidence
from hyrion.extraction.llm_client import LLMClient
from hyrion.extraction.prompts import JOB_PROMPT, RESUME_PROMPT
from hyrion.extraction.schemas import CandidateProfile, JobProfile


def main() -> None:
    pairs = pd.read_parquet(PROCESSED_DIR / "pairs.parquet")
    row = pairs[pairs["split"] == "train"].iloc[0]
    client = LLMClient(provider="groq")

    jobs = [
        ("RESUME", row["resume_text"], CandidateProfile, RESUME_PROMPT),
        ("JOB", row["job_description_text"], JobProfile, JOB_PROMPT),
    ]
    total_tokens = 0
    for name, text, schema, prompt in jobs:
        print(f"\n===== {name} ({len(text.split())} words) =====")
        profile, usage = client.extract(prompt, text, schema)
        profile, report = check_evidence(profile, text)
        print(json.dumps(profile.model_dump(), indent=2))
        print(f"\nEvidence check: kept {report['kept']} items, dropped {len(report['dropped'])}")
        for dropped in report["dropped"]:
            print("  dropped:", dropped["field"], "->", dropped["item"].get("name") or dropped["item"].get("title"))
        print("Usage:", usage)
        total_tokens += usage["total_tokens"] or 0

    print(f"\nTotal tokens for this resume + job: {total_tokens}")
    print("Pair label in dataset:", row["label"])


if __name__ == "__main__":
    main()