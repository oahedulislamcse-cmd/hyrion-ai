"""Find saved extractions where the LLM returned nothing; --move puts them aside so they are re-extracted."""
import json
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from hyrion.data.splits import PROJECT_ROOT

EXTRACTIONS = PROJECT_ROOT / "data" / "interim" / "extractions"
BACKUP = EXTRACTIONS / "_empty_backup"


def main() -> None:
    empty = []
    for kind in ("job", "resume"):
        for path in sorted((EXTRACTIONS / kind).glob("*.json")):
            profile = json.loads(path.read_text(encoding="utf-8"))["profile"]
            lists = [value for value in profile.values() if isinstance(value, list)]
            if lists and not any(lists):
                empty.append(path)
    print(f"Empty extractions: {len(empty)}")
    for path in empty:
        print("  ", path.parent.name, path.stem)

    if "--move" in sys.argv and empty:
        for path in empty:
            target = BACKUP / path.parent.name
            target.mkdir(parents=True, exist_ok=True)
            shutil.move(str(path), str(target / path.name))
        print(f"Moved {len(empty)} file(s) to {BACKUP}. They will be re-extracted on the next run.")


if __name__ == "__main__":
    main()