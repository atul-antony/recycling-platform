# Scottish Council Recycling Analytics Platform: data pipeline

Builds the project's PostgreSQL database from the published raw files.
Owner: Atul Antony (Data Engineer). Plan: see the "Database Build Plan" doc.

Layers: **raw** files (in the `Raw Data` folder, never edited or committed),
**stg** (one typed table per source), **dw** (curated dimensions, facts and
hand-off views), **audit** (runs, checksums, validation results, exceptions).

## Status (15 Oct 2026)

| Done | Next |
|---|---|
| Schema, reference tables, SEPA parsers P1-P4, 448-row waste fact, waste_versions, seam estimate, validation V01-V12, audit, data dictionary v0, tests | NRS population, SIMD, urban-rural, land area (17-18 Oct) |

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
   ```
3. **Python environment.** Python 3.12, from this folder:
   ```
   py -3.12 -m venv .venv
   .venv\Scripts\activate
   pip install -r requirements.txt -e .
   ```
4. **Settings.** Copy `.env.example` to `.env` and put your password and the
   path to the `Raw Data` folder in it. `.env` is git-ignored.

## Build

```
python -m pipeline check-sources   # every raw file matches its recorded checksum
python -m pipeline init-db         # drops and rebuilds the schema, loads reference tables only
python -m pipeline build           # full rebuild: schema + SEPA series + validation + dictionary
pytest -q                          # tests (need DB_URL; data tests also need RAW_DIR)
```

`init-db` and `build` delete everything in the `stg`, `dw` and `audit` schemas and starts
again. That is deliberate: the database can always be rebuilt from the raw
files, so nothing in it is edited by hand.

## Connecting Power BI

Power BI Desktop → Get data → PostgreSQL database → Server `localhost`,
Database `recycling` → Import. Sign in with the `recycling` role (Database
credentials). Use the views in `dw`, starting with `dw.v_council_year_panel`.

## Layout

```
config/sources.yaml   every raw file: path, release, parser, header rows, sha256
reference/            hand-maintained tables (councils, name variants, periods, releases, known exceptions)
sql/                  00 schemas · 01 reference · 02 staging · 03 curated · 04 audit · 05 views
src/pipeline/         Python package (python -m pipeline ...)
tests/                pytest; CI runs them against PostgreSQL 17 on every push
docs/decisions.md     dated design decisions
```

## Checking a build

Every build writes its results to the `audit` schema:

```sql
SELECT * FROM audit.validation_result;                 -- one row per rule
SELECT * FROM audit.exception WHERE NOT known;         -- logged issues not yet documented
SELECT * FROM audit.table_checksum;                    -- identical on every rebuild
```

The data dictionary is regenerated on every build: `docs/data_dictionary.md`.
