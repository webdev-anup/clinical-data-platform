"""Build the de-identified dataset. Only the columns listed here ever leave memory."""
import hashlib
import hmac
import secrets
from pathlib import Path

KEY_FILE = Path(".secret_key")  # never commit this file


def load_key():
    """The same key gives the same made-up IDs and date shifts on every run."""
    if not KEY_FILE.exists():
        KEY_FILE.write_text(secrets.token_hex(32))
    return KEY_FILE.read_text().strip().encode()


def digest(key, purpose, patient_id):
    return hmac.new(key, f"{purpose}:{patient_id}".encode(), hashlib.sha256).hexdigest()


def build_id_map(con, key):
    ids = con.execute("SELECT Id FROM clean_patients").fetchall()
    rows = [(i, "P" + digest(key, "id", i)[:16], -(int(digest(key, "shift", i), 16) % 365 + 1))
            for (i,) in ids]
    con.execute("CREATE TEMP TABLE id_map (real_id VARCHAR, pid VARCHAR, shift_days INTEGER)")
    con.executemany("INSERT INTO id_map VALUES (?, ?, ?)", rows)


def shifted(column):
    return f"CAST(left({column}, 10) AS DATE) + m.shift_days"


def deidentify(con, out_path):
    """Allow-list approach: a new identifying column in the input is never copied by accident."""
    build_id_map(con, load_key())
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.unlink(missing_ok=True)
    con.execute(f"ATTACH '{out.as_posix()}' AS safe")

    # No birth date is stored. The 18th birthday is worked out on the real date and
    # then shifted, so "was an adult on this day" stays exact despite leap years.
    con.execute("""CREATE TABLE safe.patients AS
        SELECT m.pid, p.GENDER AS gender,
               CAST(CAST(left(p.BIRTHDATE, 10) AS DATE) + INTERVAL 18 YEAR AS DATE)
                   + m.shift_days AS adult_from
        FROM clean_patients p JOIN id_map m ON p.Id = m.real_id""")
    con.execute(f"""CREATE TABLE safe.conditions AS
        SELECT m.pid, {shifted('START')} AS start_date, {shifted('STOP')} AS stop_date,
               CODE AS code, DESCRIPTION AS description
        FROM clean_conditions t JOIN id_map m ON t.PATIENT = m.real_id""")
    con.execute(f"""CREATE TABLE safe.medications AS
        SELECT m.pid, {shifted('START')} AS start_date, {shifted('STOP')} AS stop_date,
               CODE AS code, generic
        FROM clean_medications t JOIN id_map m ON t.PATIENT = m.real_id""")
    # Text results are not copied: free text could carry identifying detail.
    con.execute(f"""CREATE TABLE safe.observations AS
        SELECT m.pid, {shifted('DATE')} AS test_date, CODE AS code,
               TRY_CAST(VALUE AS DOUBLE) AS value, UNITS AS units
        FROM clean_observations t JOIN id_map m ON t.PATIENT = m.real_id""")
    con.execute("DETACH safe")