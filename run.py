"""One command for the whole pipeline: python run.py --data <folder>"""
import argparse
from pathlib import Path

from clean import clean, mixed_units
from ingest import report
from privacy import deidentify
from query import connect, research_question


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", required=True, help="folder with the four CSV files")
    parser.add_argument("--out", default="output", help="folder for results")
    args = parser.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    con = clean(args.data)
    report(con)
    print("Tests still in mixed units:", mixed_units(con) or "none")
    for table in ("rejects", "fixes"):  # neither holds patient details
        con.execute(f"COPY {table} TO '{(out / (table + '.csv')).as_posix()}' (HEADER)")

    database = out / "dataset.duckdb"
    deidentify(con, database)
    con.close()

    safe = connect(database)
    print("\nResearch question:", research_question(safe))
    safe.close()


if __name__ == "__main__":
    main()