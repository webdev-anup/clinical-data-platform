# Design report

## Design
CSV -> ingest (in memory) -> normalise -> de-identify -> DuckDB file -> counts-only API.
Raw identities are never written to disk. Output columns are an allow-list.

## Rules and rows affected
- Exact repeated rows removed: 1,249 observations
- Invalid STOP blanked, row kept (START is still valid): 70 medications
- Unit labels unified: ALT, AST, ALP 10 rows each; GFR 14,640; globulin g/L to g/dL 12,773 (same value range, so relabelled, not converted)
- Also checked: blank required fields, impossible dates, unknown patients, dates before birth, HbA1c not in %
- Every input row is either kept or logged: input = clean + rejected

## Privacy
Keyed HMAC IDs; one date shift (1-365 days back) per patient; no birth date stored, only the shifted 18th birthday; text results dropped; counts under 10 refused.

**Queries that together reveal one person** (not coded): two allowed counts can differ by one. I would allow only a fixed set of filters, keep a query log per user, refuse a query whose patient set differs from an earlier one by fewer than 10, limit the number of queries, and consider rounding or adding noise to counts.

## Beyond the brief
Row reconciliation, and verify.py, which recomputes the answer with plain Python. The aim is to prove that no row vanishes and that one bug cannot hide in both calculations.

## Limits and what I left out
- Brand drug names are mapped by hand; an unknown brand stays as its brand name
- Only the unit differences seen in this data are mapped; others are listed by run.py
- No login or rate limit on the API
- The key is a local file; losing it changes all IDs
- The web page is deliberately small (counts only, no charts): correctness and privacy came first

## AI log
I used Claude for the plan, the code, the tests and the drafts of these documents. I ran everything and checked the output.
- Its script used fetchone(), which failed on DuckDB 2.0; changed to fetchall()
- Its first rule rejected 70 medication rows for a bad STOP; changed to keep the row
- Its first drug-name parser left dose text such as "/ml" in names; fixed after testing on all names