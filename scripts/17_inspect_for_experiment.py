"""Print what the fairness experiment needs: feature names, job-only features,
data files (shapes and columns only) and the functions in train.py. No data values are printed."""
import ast
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from hyrion.features.feature_schema import FEATURE_NAMES  # noqa: E402

print("FEATURE_NAMES:", list(FEATURE_NAMES))

# JOB_ONLY_FEATURES from the backend pipeline (read without importing the model)
tree = ast.parse((ROOT / "backend" / "app" / "pipeline.py").read_text(encoding="utf-8"))
for node in tree.body:
    if isinstance(node, ast.Assign) and any(getattr(t, "id", "") == "JOB_ONLY_FEATURES" for t in node.targets):
        print("JOB_ONLY_FEATURES:", ast.unparse(node.value))

print("\nDATA FILES:")
for folder in ["data/processed", "data/splits", "data/features", "models"]:
    path = ROOT / folder
    if not path.exists():
        continue
    for file in sorted(path.rglob("*")):
        if file.suffix == ".parquet":
            df = pd.read_parquet(file)
        elif file.suffix == ".csv":
            df = pd.read_csv(file, nrows=5)
            df_len = sum(1 for _ in open(file, encoding="utf-8")) - 1
            print(f"  {file.relative_to(ROOT)}  rows={df_len}  columns={list(df.columns)}")
            continue
        elif file.is_file():
            print(f"  {file.relative_to(ROOT)}  ({file.stat().st_size // 1024} KB)")
            continue
        else:
            continue
        print(f"  {file.relative_to(ROOT)}  shape={df.shape}  columns={list(df.columns)[:30]}")

print("\ntrain.py:")
tree = ast.parse((ROOT / "hyrion" / "model" / "train.py").read_text(encoding="utf-8"))
for node in tree.body:
    if isinstance(node, ast.FunctionDef):
        print(f"  def {node.name}({', '.join(a.arg for a in node.args.args)})")
    elif isinstance(node, ast.Assign):
        names = [getattr(t, "id", "?") for t in node.targets]
        print(f"  {', '.join(names)} = {ast.unparse(node.value)[:80]}")