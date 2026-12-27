"""Second opinion: answer the research question from the raw CSVs, without the pipeline.

Uses only Python's csv module, so a bug in the SQL cannot repeat itself here.
Usage: python verify.py <data folder>
"""
import csv
import sys
from datetime import date
from pathlib import Path


def rows(folder, name):
    with open(folder / f"{name}.csv", newline="", encoding="utf-8") as handle:
        yield from csv.DictReader(handle)


def day(text):
    return date.fromisoformat(text[:10])


def eighteenth_birthday(born):
    try:
        return born.replace(year=born.year + 18)
    except ValueError:  # born on 29 February
        return born.replace(year=born.year + 18, day=28)


def answer(folder):
    adult_from = {r["Id"]: eighteenth_birthday(day(r["BIRTHDATE"])) for r in rows(folder, "patients")}
    diabetic = {r["PATIENT"] for r in rows(folder, "conditions") if r["CODE"] == "44054006"}
    first = {}
    for r in rows(folder, "medications"):
        if "metformin" in r["DESCRIPTION"].lower():
            start, patient = day(r["START"]), r["PATIENT"]
            first[patient] = min(start, first.get(patient, start))
    eligible = {p for p, start in first.items()
                if p in diabetic and p in adult_from and start >= adult_from[p]}
    found = set()
    for r in rows(folder, "observations"):
        patient = r["PATIENT"]
        if (patient in eligible and r["CODE"] == "4548-4" and r["UNITS"] == "%" and r["VALUE"]
                and float(r["VALUE"]) > 5.7 and day(r["DATE"]) > first[patient]):
            found.add(patient)
    return len(found)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("Usage: python verify.py <data folder>")
    count = answer(Path(sys.argv[1]))
    print("Independent check:", count if count >= 10 else "fewer than 10")