# Scottish Council Recycling Analytics Platform: data pipeline

Builds the project's PostgreSQL database from the published raw files.
Owner: Atul Antony (Data Engineer). Plan: see the "Database Build Plan" doc.

Layers: **raw** files (in the `Raw Data` folder, never edited or committed),
**stg** (one typed table per source), **dw** (curated dimensions, facts and
hand-off views), **audit** (runs, checksums, validation results, exceptions).

## Status (12 Nov 2026)

| Done | Next |
|---|---|
| All sources (parsers P1-P18): SEPA series 2011-2025, NRS population and land area, SIMD 2020v2, URC 2022, boundaries, LGBF waste indicators, SEPA national series; complete 480-row analysis panel; O5 revision and method-change metrics; validation V01-V27; **reporting model (`bi` schema, 34 DAX measures, model test log M01-M08; Power BI hand-checked 4 Nov)**; 2026-2030 forecast loaded (M04); drivers analysis (V20); RQ1 collection services, descriptive (V21); waste sites and capacity context (V24-V26); **lineage table for every pipeline stage (O6, V27)**; audit; data dictionary; CSV exports; 83 tests | v1.0 tag; report sections |

## One-time setup on Windows

1. **Install PostgreSQL 17.** Download the Windows installer from
   <https://www.postgresql.org/download/windows/> (EDB). Keep the defaults
   (port 5432, include pgAdmin 4 and Command Line Tools). Write down the
   password you set for the `postgres` superuser.
2. **Create the project database.** Open *SQL Shell (psql)* from the Start
   menu, press Enter through the prompts, type the superuser password, then run
   (choose your own password):
   ```sql
   CREATE ROLE recycling LOGIN PASSWORD 'choose-a-password';
   CREATE DATABASE recycling OWNER recycling;
   CREATE DATABASE recycling_test OWNER recycling;
   ```
   `recycling` is your working copy; `recycling_test` is wiped by the tests.
3. **Python environment.** Python 3.12, from this folder:
   ```
   py -3.12 -m venv .venv
   .venv\Scripts\activate
   pip install -r requirements.txt -e .
   ```
4. **Settings.** Copy `.env.example` to `.env` and put your password and the
   path to the `Raw Data` folder in it. Keep `TEST_DB_URL` pointing at
   `recycling_test`: the tests wipe their database. `.env` is git-ignored.

## Build

```
python -m pipeline check-sources   # every raw file matches its recorded checksum
python -m pipeline init-db         # drops and rebuilds the schema, loads reference tables only
python -m pipeline build           # full rebuild: schema + all sources + validation + dictionary
python -m pipeline export          # CSV copies of the hand-off tables in data/exports/
python -m pipeline measures        # regenerate the Power BI measure files from powerbi/measures.yaml
pytest -q -ra                      # tests, run in recycling_test (need TEST_DB_URL; data tests also need RAW_DIR)
```

**What the green CI tick covers.** CI has a PostgreSQL database but not the
raw files (they are never committed), so it runs only the schema, reference,
dictionary, forecast-contract, measure-file, drivers-method and collection-services-parser tests (33). The 24 data tests (SEPA series, O5, context sources, LGBF, drivers,
collection services, exports, rebuild checksums) skip there, and the CI log lists them. They run only
on a machine with the Raw Data folder, so run `pytest -q -ra` locally after
every build and before every push: all 57 should pass with 0 skipped.

**No database?** The latest exports are committed in `data/exports/`, starting
with `council_year_panel.csv` (see `data/exports/README.md` for every column).
They are regenerated from a successful build with `python -m pipeline export`.

`init-db` and `build` delete everything in the `stg`, `dw` and `audit` schemas and starts
again. That is deliberate: the database can always be rebuilt from the raw
files, so nothing in it is edited by hand.

## Working in VS Code

The repo includes VS Code settings (`.vscode/`). Open the `recycling-platform`
folder (File > Open Folder) and accept the recommended extensions (Python,
Python Debugger, PostgreSQL). Then:

- **Interpreter:** Ctrl+Shift+P > *Python: Select Interpreter* > `.venv`. The
  terminal (Command Prompt) then activates it automatically.
- **Run a step:** Run and Debug (Ctrl+Shift+D) > pick *Pipeline: build*, *export*,
  *check raw-file checksums* or *regenerate Power BI measures* > F5. Click in the
  margin of any line to set a breakpoint and step through it.
- **Tests:** the Testing panel (flask icon) lists every test; run one with ▶. They
  use `TEST_DB_URL` from `.env`, never your working database.
- **Database:** the PostgreSQL extension connects to `localhost` / `recycling`
  with your own login, so you can query `dw` and `bi` without pgAdmin.

## Shared database (optional, not in use)

The group currently builds separate local copies (see `docs/decisions.md`).
If that changes, the group can read one hosted PostgreSQL database that only
the Data Engineer builds. Teammates get their own read-only login, so nobody can change the data by
accident.

- **Build into it:** set `DB_URL` in `.env` to the hosted connection string
  (keep `?sslmode=require`), then `python -m pipeline build`.
- **Tests:** always run in the local `recycling_test` database (`TEST_DB_URL`).
  Database tests skip unless `TEST_DB_URL` points at localhost and the database
  name ends in `_test`; `DB_URL` is never used by the tests.
- **Read access:** run once on the hosted database as its owner:
  ```sql
  CREATE ROLE recycling_readers NOLOGIN;
  CREATE ROLE firstname LOGIN PASSWORD 'their-own-password' IN ROLE recycling_readers;
  ```
  One login per teammate. Every build re-grants `SELECT` on `stg`, `dw` and
  `audit` to `recycling_readers` (`sql/08_grants.sql`).
- A build takes a few seconds and recreates every table; tell the group before
  rebuilding so nobody is mid-refresh.

## Connecting Power BI

Power BI Desktop → Get data → PostgreSQL database → Server `localhost`,
Database `recycling` (or the hosted server and database) → Import. Sign in
with your own login (Database credentials). For the dashboard, import the six
reporting-model views in the `bi` schema and follow `docs/powerbi_model.md`
(relationships, measures, checks). For analysis, `dw.v_council_year_panel` is the
one-table panel.

## Layout

```
config/sources.yaml   every raw file: path, release, parser, header rows, sha256
reference/            hand-maintained tables (councils, name variants, periods, releases, known exceptions)
sql/                  00 schemas · 01 reference · 02 staging · 03 curated · 04 audit · 05 views · 07 reporting model (bi) · 08 grants
src/pipeline/         Python package (python -m pipeline ...)
powerbi/              measures.yaml (source of every DAX measure) → measures.dax, create_measures.csx
data/inputs/          files from teammates (forecast_table.csv from Forecasting)
tests/                pytest; CI runs the schema/reference tests against PostgreSQL 17 on every push (data tests run locally)
docs/decisions.md     dated design decisions
docs/governance_approvals.md  Governance lead's approvals (hand-maintained; never generated)
docs/drivers_analysis.md drivers analysis: method, results, choices to confirm (V20)
docs/collection_services_rq1.md RQ1: collection frequency vs recycling, descriptive only (V21)
docs/powerbi_model.md building the Power BI model; measure_dictionary.md, model_test_log.md (generated)
```

## Checking a build

Every build writes its results to the `audit` schema:

```sql
SELECT * FROM audit.validation_result;                 -- one row per rule
SELECT * FROM audit.exception WHERE NOT known;         -- logged issues not yet documented
SELECT * FROM audit.table_checksum;                    -- identical on every rebuild
SELECT * FROM audit.lineage;                           -- every object at every stage: inputs, raw files, rows, sha256
SELECT * FROM audit.v_lineage_council_year;            -- each council-year back to its file, sheet and row
```

**Lineage (O6).** `audit.lineage` has one row per object at each stage: raw file,
reference file, hand-in file (the forecast), staging table, curated table, view
and Power BI model view. Each row gives its direct inputs, the raw files it goes
back to through every step, its row count and a sha256 (for the tables in
`audit.table_checksum`, the same value). Staging inputs come from the rows'
`src_file_id` and view inputs from PostgreSQL's own catalogue; the inputs of
tables built in Python are declared in `src/pipeline/lineage.py`, and rule V27
fails if any `stg`, `dw` or `bi` object is missing, an input does not exist, or
a raw file is used by nothing. `audit.v_lineage_council_year` traces each of the
480 council-years to the SEPA file, its checksum, the worksheet and row (or, for
2011-2020, the CSV lines summed). Both are exported as `lineage.csv` and
`lineage_council_year.csv`, so Governance can check them without PostgreSQL.

## O5: revisions and the 2022 method change

`dw.v_o5_council` (96 rows) and `dw.v_o5_summary` (3 rows) compare three pairs
of values SEPA published for the same council-year:

| Code | Comparison | Source |
|---|---|---|
| R21 | 2021 as first published vs revised | 2022 data tables, Table 16 |
| M22 | 2022 old vs new method (new method counts metals recovered from incinerator bottom ash as recycled) | 2022 data tables, Table 15 |
| R23 | 2023 as first published vs revised | 2024 release, 2023 revisions file |

Each council gets its rate, rank and tonnes before and after; the summary gives
the Scotland change, mean/median/max council change, rank changes and
Spearman's rho. Rule V19 checks every "after" rate equals the series value.

The data dictionary is regenerated on every build: `docs/data_dictionary.md`.
