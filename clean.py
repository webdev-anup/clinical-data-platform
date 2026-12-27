"""Normalise the ingested tables: generic drug names and one unit per lab test."""
import re
import sys

from ingest import ingest, report

# Brand-only descriptions that do not contain the ingredient name.
BRANDS = {
    "camila": "norethindrone", "errin": "norethindrone", "jolivette": "norethindrone",
    "estrostep": "ethinyl estradiol / norethindrone",
    "levora": "ethinyl estradiol / levonorgestrel",
    "seasonique": "ethinyl estradiol / levonorgestrel",
    "natazia": "dienogest / estradiol valerate",
    "norinyl": "mestranol / norethindrone",
    "ortho tri-cyclen": "ethinyl estradiol / norgestimate",
    "trinessa": "ethinyl estradiol / norgestimate",
    "yaz": "drospirenone / ethinyl estradiol",
    "kyleena": "levonorgestrel", "liletta": "levonorgestrel", "mirena": "levonorgestrel",
    "nuvaring": "ethinyl estradiol / etonogestrel",
    "pulmozyme": "dornase alfa", "verzenio": "abemaciclib",
    "24hr nicotine": "nicotine",
}
SALTS = r" (hydrochloride|hydrocholoride|hydrobromide|bitartrate|maleate|succinate|acetate|monohydrate|sodium|potassium|sulfate|citrate|bromide)\b"
KEEP_WHOLE = ("sodium chloride", "ferrous sulfate", "calcium carbonate")


def generic_name(description):
    text = re.sub(r"\[.*?\]", "", description.lower())
    text = re.sub(r"\s+", " ", text).strip()
    for brand, generic in BRANDS.items():
        if text.startswith(brand):
            return generic

    text = re.sub(r"(?<=mg|nt)/(ml|actuat|hr)\b", "", text)  # "30 mg/ml" -> "30 mg"
    # Leading packaging words: "abuse-deterrent 12 hr", "nda020800 0.3 ml" ...
    text = re.sub(r"^(abuse-deterrent |nda\d+ |[\d.]+ (hr|ml|actuat) )+", "", text)
    names = set()
    for part in re.split(r" / |(?<=[a-z])/(?=[a-z])", text):
        part = re.sub(r" [\d.]+ (mg|unt)\b.*$", "", part).strip()
        if not part.startswith(KEEP_WHOLE):
            part = re.sub(SALTS, "", part)
        part = re.sub(r" (porcine|modified)\b", "", part)
        names.add(part.strip())
    return " / ".join(sorted(names))


# (LOINC code, unit in file) -> (standard unit, multiply value by)
UNIT_RULES = {
    ("6768-6", "[iU]/L"): ("U/L", 1),
    ("1742-6", "[iU]/L"): ("U/L", 1),
    ("1920-8", "[iU]/L"): ("U/L", 1),
    ("33914-3", "mL/min"): ("mL/min/{1.73_m2}", 1),
    # Values span the same range as the g/dL rows, so only the label is wrong.
    ("10834-0", "g/L"): ("g/dL", 1),
}
def normalise_drugs(con):
    names = con.execute("SELECT DISTINCT DESCRIPTION FROM clean_medications").fetchall()
    con.execute("CREATE TABLE drug_names (description VARCHAR, generic VARCHAR)")
    con.executemany("INSERT INTO drug_names VALUES (?, ?)",
                    [(d, generic_name(d)) for (d,) in names])
    con.execute("ALTER TABLE clean_medications ADD COLUMN generic VARCHAR")
    con.execute("""UPDATE clean_medications AS m SET generic = d.generic
                   FROM drug_names d WHERE m.DESCRIPTION = d.description""")


def normalise_units(con):
    for (code, old), (new, factor) in UNIT_RULES.items():
        value = "VALUE" if factor == 1 else f"CAST(TRY_CAST(VALUE AS DOUBLE) * {factor} AS VARCHAR)"
        where = "CODE = ? AND UNITS = ?"
        n = con.execute(f"SELECT count(*) FROM clean_observations WHERE {where}",
                        [code, old]).fetchall()[0][0]
        con.execute(f"UPDATE clean_observations SET VALUE = {value}, UNITS = ? WHERE {where}",
                    [new, code, old])
        con.execute("INSERT INTO fixes VALUES ('observations', ?, ?)",
                    [f"{code}: {old} -> {new}", n])


def clean(folder):
    con = ingest(folder)
    normalise_drugs(con)
    normalise_units(con)
    return con


def mixed_units(con):
    return con.execute("""SELECT CODE, string_agg(DISTINCT UNITS, ' | ') FROM clean_observations
        GROUP BY CODE HAVING count(DISTINCT UNITS) > 1""").fetchall()


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("Usage: python clean.py <data folder>")
    con = clean(sys.argv[1])
    report(con)
    print("\nStill mixed units:", mixed_units(con))
    print("Metformin names:", con.execute(
        "SELECT DISTINCT DESCRIPTION, generic FROM clean_medications WHERE generic LIKE '%metformin%'").fetchall())