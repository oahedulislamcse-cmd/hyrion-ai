"""Print the source of the skill-matching functions and the first lines of the alias file."""
import inspect
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from hyrion.features import build_features as bf  # noqa: E402

for name in ["_normalize_names", "_is_matched", "_coverage"]:
    print("=" * 70)
    print(inspect.getsource(getattr(bf, name)))

print("=" * 70)
print("configs/skill_aliases.csv (first 8 lines):")
lines = (ROOT / "configs" / "skill_aliases.csv").read_text(encoding="utf-8").splitlines()
print("\n".join(lines[:8]))
print(f"... {len(lines) - 1} aliases in total")