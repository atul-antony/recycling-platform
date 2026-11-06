# Governance approvals

Kept by the Governance lead. This file is written by hand and is not generated,
so a rebuild never overwrites it (unlike `docs/data_dictionary.md`). Newest first.
Each entry gives the decision, the evidence behind it and who approved it.

## 6 November 2026

### Waste sites and capacity data: approved by Raj with two conditions (recorded by Atul Antony, Data Engineer)

**Decision:** load SEPA's licensed waste sites and landfill tables (2015-2025) as descriptive
context only, outside the regression. Full description in `docs/facilities_capacity.md`.
Raj Kumar (Drivers) replied on 6 Nov 2026: "Yes, load as descriptive context only, outside the
regression, on two conditions: 2025 shown as provisional, and licensed annual capacity labelled
'assumed tonnes' until SEPA confirms the unit. Not to be used as a predictor: the predictors are
fixed in the spec, and facility counts may result from recycling performance rather than explain it."
Both conditions are in the views (`is_provisional`, `annual_capacity_assumed_t`, `capacity_unit`).
- Governance approval and sign-off are still to be added by the Governance lead.

## 27 October 2026
### 2025 SEPA Data Release Ingestion (recorded by Manuchim Chuku, Governance Lead) 
**Decision:** Extended the time-series to include the newly published 2025 SEPA household waste dataset (now 2011-2025). The automated mass-balance test has been updated to expect 81 total historical anomalies.
**Basis:** The 2025 data was published by SEPA today the 27th day of October 2026. The figures were cross-referenced against SEPA's Table 1A. 
**Status of the figures:** Six councils' 2025 tonnages do not balance (Orkney being the largest). These have been logged as known exceptions without altering the raw SEPA reporting, bringing the total known mass-balance anomalies in the database to 81.


## 4 November 2026

### Drivers analysis: open choices confirmed (recorded by Atul Antony, Data Engineer)

**Decision:** Raj Kumar (owner of the Drivers specification) replied on 4 Nov 2026 that
all three choices the specification left open are OK.

- **Interval type:** ordinary OLS intervals are the main ones, with HC3 robust
  intervals alongside. For deprivation in 2024 only the OLS interval includes zero
  (-4.45 to 0.28, p = 0.08; HC3 -3.90 to -0.28, p = 0.03). The report says the
  evidence is suggestive, not firm, and does not quote the smaller p-value.
- **Land area:** NRS land area is used instead of the Scottish Government figure,
  because it matches the NRS population; the two agree within 0.34% (rule V16).
- **Above or below expected bands:** standardised residual at +-1 and +-2 with neutral
  labels and a caption (about a third of councils fall outside +-1 by chance alone;
  no council is a statistical outlier). A display aid, not in the specification.
- Governance sign-off on this entry is still to be added by the Governance lead.

## 25 October 2026

### RQ1: collection services (recorded by Atul Antony, Data Engineer)

**Decision:** the collection-services table (hand-compiled, October 2026) is
loaded into the database and reported as descriptive evidence beside the drivers
regression, **not** as a regression predictor.

- **Approval:** Raj Kumar (owner of the Drivers specification) agreed on the group
  WhatsApp. The deadline for objections was Friday 23 Oct 2026; none had been
  reported when this was recorded (25 Oct). Governance sign-off on this entry is
  still to be added by the Governance lead.
- **Evidence and limits:** `docs/collection_services_rq1.md` (main comparison of
  26 councils, rho = 0.38, p = 0.054; table is a 2026 snapshot compiled from web
  pages, 16 high / 15 medium / 1 low confidence).

## 20 October 2026

### 1. Target benchmark

**Decision:** the platform's forecasts are assessed against a **60% household
recycling benchmark for 2030**, as recorded in `reference/benchmarks.csv`
(`ZWP60_2030`).

- **Basis:** the 60% household recycling target in Scotland's Zero Waste Plan
  (Scottish Government, 2010). It was set for 2020 and not met: the household
  rate was 42% in 2020 (Scottish Government, 2024) and 44.3% in 2024 (SEPA, 2025).
- **Status of the figure:** a project benchmark, **not** a current Scottish
  Government target. The Circular Economy and Waste Route Map to 2030 (Scottish
  Government, 2024) calls the earlier targets "previous targets", says new
  circular economy targets will be set by 2027, and plans statutory local
  recycling targets for councils from 2030 (no figure set yet). The Circular
  Economy Strategy (March 2026) sets no numeric recycling target.
- **Scope:** household waste, matching the SEPA data in the platform. Not to be
  confused with the EU target of 60% of *municipal* waste by 2030
  (Directive (EU) 2018/851), which covers a wider waste stream.
- **Still to do:** set `status` to `confirmed` and fill in `confirmed_by` and
  `confirmed_on` in `reference/benchmarks.csv`; the dashboard caption shows
  "(proposed)" until then.

### 2. Historical data variance (2011-2020)

**Decision:** variance approved. The published figures are kept as they are,
with no adjustment (as in `docs/decisions.md`). Forecasting models treat
2020/21 as a structural break.

- **What was flagged:** for 2011-2020, Scotland rebuilt from the 32 councils
  differs from SEPA's current national series. The difference attributable to
  SEPA's metals method is 0.01-0.22 percentage points of the recycling rate
  (rule M06, `docs/model_test_log.md`); per-council break sizes are in
  `dw.seam_estimate`.
- **Root cause:** with the 2022 statistics, SEPA began counting metals
  recovered from incinerator bottom ash (IBA) as recycled and applied this to
  its national historic series (SEPA, 2023, notes to Tables 6-9). The council
  figures used for 2021 onwards follow the new method (2021 via SEPA's revised
  figures, checked by rule V10); the council figures for 2011-2020
  (statistics.gov.scot) were published earlier and use the old method.

**Approved by:** Governance lead (GitHub: Manisky09), 20 October 2026.

**Record of changes.** First written in `docs/data_dictionary.md` (commit
`c7e60cc`). Moved here on 20 October 2026 by the Data Engineer because that file
is regenerated on every build, with two corrections for accuracy:
- Point 1 originally read "a 60% municipal recycling rate by 2030, in alignment
  with the official Scottish Government Circular Economy and Waste Route Map".
  The Route Map sets no such target and the benchmark covers household waste,
  so the basis now matches `reference/benchmarks.csv`.
- Point 2 originally gave the variance in % and dated the method change to
  2021. It is now in percentage points (pp), and the change is dated to the
  2022 statistics, which is when SEPA introduced it.
