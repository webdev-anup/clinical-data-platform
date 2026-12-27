"""Load the four CSVs, reject bad rows with a reason, and check the counts add up."""
import sys
from pathlib import Path

import duckdb

# Columns that must not be blank. STOP may be blank (still ongoing).
REQUIRED = {
    "patients": ["Id", "BIRTHDATE"],
    "conditions": ["START", "PATIENT", "CODE"],
    "medications": ["START", "PATIENT", "CODE", "DESCRIPTION"],
    "observations": ["DATE", "PATIENT", "CODE", "VALUE"],
}
DATE_COLUMN = {"conditions": "START", "medications": "START", "observations": "DATE"}


def calendar_date(column):
    """The date as written in the file (no timezone conversion). NULL if invalid."""
    return (f"CASE WHEN regexp_matches({column}, '^\\d{{4}}-\\d{{2}}-\\d{{2}}($|[T ])') "
            f"THEN TRY_CAST(left({column}, 10) AS DATE) END")


def blank(column):
    return f"coalesce(trim({column}), '') = ''"


def rules_for(table):
    """(condition, reason) pairs. The first one that matches wins."""
    rules = [(blank(c), f"blank {c}") for c in REQUIRED[table]]
    if table == "patients":
        born = calendar_date("BIRTHDATE")
        rules.append((f"{born} IS NULL OR {born} > current_date", "impossible birth date"))
        rules.append(("copy_no > 1", "repeated row"))
        rules.append(("id_no > 1", "same Id used twice"))
        return rules

    event = calendar_date(DATE_COLUMN[table])
    rules.append((f"{event} IS NULL OR {event} > current_date", "impossible date"))
    if table == "observations":
        rules.append(("CODE = '4548-4' AND UNITS IS DISTINCT FROM '%'", "HbA1c not in %"))
    rules.append(("born IS NULL", "unknown patient"))
    rules.append((f"{event} < born", "dated before birth"))
    rules.append(("copy_no > 1", "repeated row"))
    return rules


def load_table(con, folder, table):
    path = (folder / f"{table}.csv").as_posix().replace("'", "''")
    con.execute(f"""CREATE TABLE raw_{table} AS
        SELECT row_number() OVER () + 1 AS line_no, *
        FROM read_csv('{path}', all_varchar=true, header=true)""")

    columns = [r[0] for r in con.execute(f"DESCRIBE raw_{table}").fetchall() if r[0] != "line_no"]
    same_row = ", ".join(f'"{c}"' for c in columns)
    extra = f"row_number() OVER (PARTITION BY {same_row} ORDER BY line_no) AS copy_no"
    join = ""
    if table == "patients":
        extra += ", row_number() OVER (PARTITION BY Id ORDER BY line_no) AS id_no"
    else:
        extra += ", p.born"
        join = (f"LEFT JOIN (SELECT Id, {calendar_date('BIRTHDATE')} AS born "
                "FROM clean_patients) p ON r.PATIENT = p.Id")

    cases = " ".join(f"WHEN {cond} THEN '{reason}'" for cond, reason in rules_for(table))
    con.execute(f"""CREATE TEMP TABLE checked AS
        SELECT *, CASE {cases} END AS reason
        FROM (SELECT r.*, {extra} FROM raw_{table} r {join})""")

    # The reject log holds line numbers and reasons only, never patient details.
    con.execute(f"""INSERT INTO rejects
        SELECT '{table}', line_no, reason FROM checked WHERE reason IS NOT NULL""")
    keep = ", ".join(f'"{c}"' for c in columns)
    con.execute(f"CREATE TABLE clean_{table} AS SELECT {keep} FROM checked WHERE reason IS NULL")
    con.execute("DROP TABLE checked")
    if table in ("conditions", "medications"):
        fix_stop_dates(con, table)


def fix_stop_dates(con, table):
    """A bad STOP does not make the START wrong: keep the row, blank STOP, and log it."""
    stop, start = calendar_date("STOP"), calendar_date("START")
    bad = f"NOT ({blank('STOP')}) AND ({stop} IS NULL OR {stop} < {start})"
    count = con.execute(f"SELECT count(*) FROM clean_{table} WHERE {bad}").fetchall()[0][0]
    con.execute(f"UPDATE clean_{table} SET STOP = NULL WHERE {bad}")
    con.execute("INSERT INTO fixes VALUES (?, 'bad STOP blanked', ?)", [table, count])


def ingest(folder):
    """Returns an in-memory database, so raw identities are never written to disk."""
    con = duckdb.connect()
    con.execute("CREATE TABLE rejects (file VARCHAR, line_no BIGINT, reason VARCHAR)")
    con.execute("CREATE TABLE fixes (file VARCHAR, fix VARCHAR, row_count BIGINT)")
    for table in REQUIRED:  # patients first: the other files are checked against it
        load_table(con, Path(folder), table)
    return con


def report(con):
    def count(sql):
        return con.execute(sql).fetchall()[0][0]

    for table in REQUIRED:
        total = count(f"SELECT count(*) FROM raw_{table}")
        clean = count(f"SELECT count(*) FROM clean_{table}")
        rejected = count(f"SELECT count(*) FROM rejects WHERE file = '{table}'")
        if total != clean + rejected:
            raise RuntimeError(f"{table}: {total} rows in, but {clean} + {rejected} out")
        print(f"{table}: input={total} clean={clean} rejected={rejected}")
    print("\nReasons:")
    for row in con.execute("""SELECT file, reason, count(*) FROM rejects
                              GROUP BY ALL ORDER BY ALL""").fetchall():
        print(f"  {row[0]}: {row[1]} = {row[2]}")
    print("\nFixed (row kept):")
    for row in con.execute("SELECT * FROM fixes WHERE row_count > 0").fetchall():
        print(f"  {row[0]}: {row[1]} = {row[2]}")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("Usage: python ingest.py <data folder>")
    report(ingest(sys.argv[1]))