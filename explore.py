from ingest import ingest

con = ingest("coherent-clinical-data-csv")

print("--- Tests with more than one unit ---")
for row in con.execute("""
    SELECT CODE, any_value(DESCRIPTION), string_agg(DISTINCT coalesce(UNITS, '(blank)'), ' | ')
    FROM clean_observations
    GROUP BY CODE
    HAVING count(DISTINCT coalesce(UNITS, '')) > 1
""").fetchall():
    print(row)

print("--- Drug names ---")
for row in con.execute("""
    SELECT DISTINCT DESCRIPTION FROM clean_medications ORDER BY 1
""").fetchall():
    print(row[0])