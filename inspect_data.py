import duckdb, sys
from pathlib import Path

folder = Path(sys.argv[1])
for name in ["patients", "conditions", "medications", "observations"]:
    path = (folder / f"{name}.csv").as_posix()
    t = duckdb.read_csv(path, all_varchar=True)
    total = t.aggregate("count(*)").fetchall()[0][0]
    unique = t.distinct().aggregate("count(*)").fetchall()[0][0]
    print(f"\n{name}: rows={total}, duplicates={total - unique}")
    print(t.columns)