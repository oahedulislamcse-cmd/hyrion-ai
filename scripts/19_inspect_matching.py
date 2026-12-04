"""Print function/class names of the feature + normalizer code and the layout of extraction files.
Prints names and keys only, never CV content."""
import ast
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def args_of(fn):
    return ", ".join(a.arg for a in fn.args.args)


def show(relative):
    path = ROOT / relative
    if not path.exists():
        print(f"\n{relative}: (not found)")
        return
    print(f"\n{relative}:")
    for node in ast.parse(path.read_text(encoding="utf-8")).body:
        if isinstance(node, ast.FunctionDef):
            print(f"  def {node.name}({args_of(node)})")
        elif isinstance(node, ast.ClassDef):
            print(f"  class {node.name}")
            for sub in node.body:
                if isinstance(sub, ast.FunctionDef):
                    print(f"    def {sub.name}({args_of(sub)})")
        elif isinstance(node, ast.Assign):
            names = [getattr(t, "id", "?") for t in node.targets]
            print(f"  {', '.join(names)} = {ast.unparse(node.value)[:70]}")


for file in ["hyrion/features/build_features.py", "hyrion/extraction/rag/normalizer.py",
             "scripts/08_build_features.py"]:
    show(file)

print("\ndata/interim folders:")
for folder in sorted(p for p in (ROOT / "data" / "interim").iterdir() if p.is_dir()):
    print(f"  {folder.name}/  ({sum(1 for _ in folder.rglob('*.json'))} json files)")

extractions = ROOT / "data" / "interim" / "extractions"
if extractions.exists():
    files = sorted(extractions.rglob("*.json"))
    print(f"\nExample extraction files (names and keys only):")
    for file in files[:2] + [f for f in files if "jd" in f.name.lower() or "job" in str(f.parent).lower()][:1]:
        data = json.loads(file.read_text(encoding="utf-8"))
        print(f"  {file.relative_to(ROOT)}")
        if isinstance(data, dict):
            for key, value in data.items():
                inner = list(value.keys())[:12] if isinstance(value, dict) else type(value).__name__
                print(f"      {key}: {inner}")