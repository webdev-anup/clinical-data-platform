# Mini Clinical Data Platform

Turns four raw patient CSVs into a clean, de-identified DuckDB dataset that can only be queried for counts.
All data is synthetic (Coherent Data Set, MITRE, CC BY 4.0) and is not included in this repo.

## Setup (Python 3.12 or newer)
    python -m pip install -r requirements.txt

## Run the whole pipeline
    python run.py --data path/to/coherent-clinical-data-csv

Writes `output/dataset.duckdb`, `output/rejects.csv` and `output/fixes.csv`.

## Query API
    python -m uvicorn api:app
Web page: http://127.0.0.1:8000 · API docs: http://127.0.0.1:8000/docs

## Tests and independent check
    python -m pytest -q tests
    python verify.py path/to/coherent-clinical-data-csv

## Result
Adults (18+ at first metformin) with diabetes and an HbA1c above 5.7% on a later day: **66**

## Files
| File | Job |
|---|---|
| ingest.py | load, reject with reason, reconcile counts |
| clean.py | generic drug names, one unit per test |
| privacy.py | made-up IDs, date shifting, allow-listed columns |
| query.py, api.py | counts only, refused below 10 |
| verify.py | recomputes the answer without the pipeline |

See REPORT.md for design and limits.