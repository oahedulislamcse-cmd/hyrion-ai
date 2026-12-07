"""Show the structure of the gold-set files: names, row counts and column names only."""
from pathlib import Path

import pandas as pd

GOLD = Path(__file__).resolve().parents[1] / "data" / "gold"
for file in sorted(GOLD.iterdir()):
    if file.suffix.lower() == ".csv":
        df = pd.read_csv(file)
    elif file.suffix.lower() in (".xlsx", ".xls"):
        df = pd.read_excel(file)
    else:
        print(f"{file.name}  (not a table)")
        continue
    print(f"{file.name}: {len(df)} rows")
    print(f"   columns: {list(df.columns)}")