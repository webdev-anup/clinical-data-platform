"""Count patients in the de-identified dataset. No function here returns a record."""
import duckdb

MIN_COUNT = 10
OPERATORS = {">", ">=", "<", "<=", "="}


def connect(db_path):
    return duckdb.connect(str(db_path), read_only=True)


def safe_count(con, sql, params):
    n = con.execute(sql, params).fetchall()[0][0]
    if n < MIN_COUNT:
        # Same reply for 0 and 9, so a refusal does not reveal whether anyone matched.
        return {"refused": True, "reason": f"fewer than {MIN_COUNT} patients"}
    return {"refused": False, "patients": n}


def count_by_diagnosis(con, code):
    return safe_count(con, "SELECT count(DISTINCT pid) FROM conditions WHERE code = ?", [code])


def count_by_drug(con, name):
    return safe_count(con, """SELECT count(DISTINCT pid) FROM medications
        WHERE list_contains(string_split(generic, ' / '), ?)""", [name.lower()])


def count_by_lab(con, code, operator, value):
    if operator not in OPERATORS:
        raise ValueError(f"operator must be one of {sorted(OPERATORS)}")
    return safe_count(con, f"""SELECT count(DISTINCT pid) FROM observations
        WHERE code = ? AND value {operator} ?""", [code, float(value)])


RESEARCH_SQL = """
WITH first_metformin AS (
    SELECT pid, min(start_date) AS first_date FROM medications
    WHERE list_contains(string_split(generic, ' / '), 'metformin')
    GROUP BY pid
)
SELECT count(*) FROM first_metformin f JOIN patients p USING (pid)
WHERE f.first_date >= p.adult_from
  AND EXISTS (SELECT 1 FROM conditions c WHERE c.pid = f.pid AND c.code = '44054006')
  AND EXISTS (SELECT 1 FROM observations o WHERE o.pid = f.pid AND o.code = '4548-4'
              AND o.value > 5.7 AND o.test_date > f.first_date)
"""


def research_question(con):
    return safe_count(con, RESEARCH_SQL, [])