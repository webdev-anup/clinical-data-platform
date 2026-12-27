"""Break the pipeline on purpose. All data here is made up."""
import csv
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import privacy  # noqa: E402
import query  # noqa: E402
from clean import clean  # noqa: E402


def write(folder, name, header, rows):
    with open(folder / f"{name}.csv", "w", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(header)
        writer.writerows(rows)


@pytest.fixture
def pipeline(tmp_path, monkeypatch):
    """12 good patients, one of them with a rare condition, plus bad rows."""
    monkeypatch.setattr(privacy, "KEY_FILE", tmp_path / "key")
    ids = [f"real-{i}" for i in range(12)]
    write(tmp_path, "patients", ["Id", "BIRTHDATE", "GENDER", "SSN", "FIRST"],
          [[p, "1980-01-01", "F", "999-11-2222", "Zelda"] for p in ids])
    write(tmp_path, "conditions", ["START", "STOP", "PATIENT", "CODE", "DESCRIPTION"],
          [["2010-01-01", "", p, "44054006", "Diabetes"] for p in ids]
          + [["2010-01-01", "", ids[0], "RARE", "Rare disease"],
             ["2010-02-30", "", ids[1], "44054006", "impossible date"]])
    write(tmp_path, "medications", ["START", "STOP", "PATIENT", "CODE", "DESCRIPTION"],
          [["2018-01-01T10:00:00Z", "", p, "1", "Metformin 500 MG Oral Tablet"] for p in ids]
          + [["2018-01-01T10:00:00Z", "", "nobody", "1", "Metformin 500 MG Oral Tablet"]])
    header = ["DATE", "PATIENT", "ENCOUNTER", "CODE", "DESCRIPTION", "VALUE", "UNITS", "TYPE"]
    good = [["2019-01-01T00:00:00Z", p, "e", "4548-4", "HbA1c", "6.5", "%", "numeric"] for p in ids]
    wrong_unit = ["2019-02-01T00:00:00Z", ids[0], "e", "4548-4", "HbA1c", "48", "mmol/mol", "numeric"]
    write(tmp_path, "observations", header, good + [wrong_unit])

    con = clean(tmp_path)
    reasons = {r[0] for r in con.execute("SELECT reason FROM rejects").fetchall()}
    database = tmp_path / "out" / "dataset.duckdb"
    privacy.deidentify(con, database)
    con.close()
    safe = query.connect(database)
    yield reasons, safe
    safe.close()


def test_wrong_unit_is_rejected(pipeline):
    assert "HbA1c not in %" in pipeline[0]


def test_impossible_date_is_rejected(pipeline):
    assert "impossible date" in pipeline[0]


def test_unknown_patient_is_rejected(pipeline):
    assert "unknown patient" in pipeline[0]


def test_query_that_singles_out_one_patient_is_refused(pipeline):
    assert query.count_by_diagnosis(pipeline[1], "RARE")["refused"]


def test_injected_operator_is_blocked(pipeline):
    with pytest.raises(ValueError):
        query.count_by_lab(pipeline[1], "4548-4", "> 0 OR 1=1 --", 5)


def test_no_identity_in_output(pipeline):
    safe = pipeline[1]
    dump = ""
    for table in ("patients", "conditions", "medications", "observations"):
        dump += str(safe.execute(f"SELECT * FROM {table}").fetchall())
    for secret in ("real-", "999-11-2222", "Zelda"):
        assert secret not in dump


def test_date_shift_keeps_the_answer(pipeline):
    assert query.research_question(pipeline[1]) == {"refused": False, "patients": 12}