"""Step 5b: extract every unique job description and resume. Safe to stop and re-run daily."""
import argparse
import json
import sys
import time
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from hyrion.data.splits import PROCESSED_DIR, PROJECT_ROOT
from hyrion.extraction.evidence import check_evidence
from hyrion.extraction.llm_client import ExtractionFailed, LLMClient
from hyrion.extraction.prompts import JOB_PROMPT, PROMPT_VERSION, RESUME_PROMPT
from hyrion.extraction.schemas import CandidateProfile, JobProfile

OUT_DIR = PROJECT_ROOT / "data" / "interim" / "extractions"
TOKENS_PER_MINUTE = 8000  # Groq free-tier limit for this model

# Job descriptions first (shorter), then resumes.
KINDS = {
    "job": ("jd_id", "job_description_text", JobProfile, JOB_PROMPT),
    "resume": ("resume_id", "resume_text", CandidateProfile, RESUME_PROMPT),
}


def pending_documents(pairs: pd.DataFrame) -> list:
    """Every unique document that does not have a saved result yet."""
    todo = []
    for kind, (id_col, text_col, _, _) in KINDS.items():
        unique_docs = pairs.drop_duplicates(id_col)[[id_col, text_col]]
        for doc_id, text in unique_docs.itertuples(index=False):
            if not (OUT_DIR / kind / f"{doc_id}.json").exists():
                todo.append((kind, doc_id, text))
    return todo


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--token-budget", type=int, default=190_000, help="stop after this many tokens")
    parser.add_argument("--limit", type=int, default=None, help="max documents in this run")
    args = parser.parse_args()

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    pairs = pd.read_parquet(PROCESSED_DIR / "pairs.parquet")
    todo = pending_documents(pairs)
    print(f"{len(todo)} documents still to extract.")
    if args.limit:
        todo = todo[: args.limit]

    client = LLMClient(provider="groq")
    used_tokens = done = failed = 0

    for kind, doc_id, text in todo:
        if used_tokens >= args.token_budget:
            print("Token budget reached. Run again tomorrow.")
            break
        _, _, schema, prompt = KINDS[kind]
        try:
            profile, usage = client.extract(prompt, text, schema)
        except ExtractionFailed as error:
            message = str(error)
            if "per day" in message.lower():
                print("Daily limit reached. Run again tomorrow.")
                break
            failed += 1
            with open(OUT_DIR / "failures.jsonl", "a", encoding="utf-8") as log:
                log.write(json.dumps({"kind": kind, "id": doc_id, "error": message[:500]}) + "\n")
            print(f"  FAILED {kind} {doc_id} (logged, will retry next run)")
            continue

        raw_profile = profile.model_dump()  # unfiltered LLM answer, kept for re-checking later
        profile, report = check_evidence(profile, text)
        record = {
            "id": doc_id,
            "kind": kind,
            "prompt_version": PROMPT_VERSION,
            "raw_profile": raw_profile,
            "usage": usage,
            "evidence_report": report,
            "profile": profile.model_dump(),
        }
        out_path = OUT_DIR / kind / f"{doc_id}.json"
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(record, indent=2, ensure_ascii=False), encoding="utf-8")

        tokens = usage["total_tokens"] or 3000
        used_tokens += tokens
        done += 1
        print(f"[{done}] {kind} {doc_id}: {tokens} tokens, kept {report['kept']}, "
              f"dropped {len(report['dropped'])} | used this run: {used_tokens}")
        time.sleep(60 * tokens / TOKENS_PER_MINUTE)  # stay under tokens-per-minute

    print(f"\nThis run: {done} saved, {failed} failed, {used_tokens} tokens.")
    print(f"Remaining: {len(pending_documents(pairs))} documents.")


if __name__ == "__main__":
    main()