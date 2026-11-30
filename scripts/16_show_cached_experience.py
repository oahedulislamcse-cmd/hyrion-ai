"""Print the job history the LLM extracted for each resume in the API cache."""
import json
from pathlib import Path

for path in Path("data/interim/api_cache/resume").glob("*.json"):
    profile = json.loads(path.read_text(encoding="utf-8"))
    print(f"\n{path.name} | {(profile.get('headline') or '')[:80]}")
    for role in profile["experience"]:
        print(f"   {role['start']} -> {role['end']}  |  {role['title']}  |  {role.get('organization') or '-'}")