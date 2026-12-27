"""Read-only HTTP API over the de-identified dataset. It only ever returns counts."""
import os

from fastapi import FastAPI, HTTPException

import query

app = FastAPI(title="Mini Clinical Data Platform")


def run(function, *args):
    path = os.environ.get("DATASET", "output/dataset.duckdb")
    if not os.path.exists(path):
        raise HTTPException(503, "Run the pipeline first: python run.py --data <folder>")
    con = query.connect(path)
    try:
        return function(con, *args)
    except ValueError as error:
        raise HTTPException(400, str(error))
    finally:
        con.close()


@app.get("/count/diagnosis/{code}")
def diagnosis(code: str):
    return run(query.count_by_diagnosis, code)


@app.get("/count/drug/{name}")
def drug(name: str):
    return run(query.count_by_drug, name)


@app.get("/count/lab/{code}")
def lab(code: str, operator: str, value: float):
    return run(query.count_by_lab, code, operator, value)


@app.get("/research")
def research():
    return run(query.research_question)