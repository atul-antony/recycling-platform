// Tabular Editor 2 script: creates or replaces every measure in the model.
// Generated from powerbi/measures.yaml by `python -m pipeline measures`. Do not edit by hand.
// Power BI Desktop: External Tools > Tabular Editor > C# Script tab > open this file > Run (F5),
// then Save (Ctrl+S) to write the measures back to Power BI.
var t = Model.Tables["_Measures"];
Measure m;
if (t.Measures.Contains(@"Generated (t)")) t.Measures[@"Generated (t)"].Delete();
m = t.AddMeasure(@"Generated (t)", @"SUM ( fact_waste[generated_t] )", @"1 Observed");
m.FormatString = @"#,0";
m.Description = @"Household waste generated, tonnes (SEPA).";
m.IsHidden = false;
if (t.Measures.Contains(@"Recycled (t)")) t.Measures[@"Recycled (t)"].Delete();
m = t.AddMeasure(@"Recycled (t)", @"SUM ( fact_waste[recycled_t] )", @"1 Observed");
m.FormatString = @"#,0";
m.Description = @"Household waste recycled, including composted, tonnes (SEPA).";
m.IsHidden = false;
if (t.Measures.Contains(@"Recycling rate (%)")) t.Measures[@"Recycling rate (%)"].Delete();
m = t.AddMeasure(@"Recycling rate (%)", @"DIVIDE ( [Recycled (t)], [Generated (t)] ) * 100", @"1 Observed");
m.FormatString = @"0.0";
m.Description = @"Recycled tonnes divided by generated tonnes x 100, for whatever councils and years are selected. For one council-year this reproduces SEPA's published rate; for all 32 councils it is Scotland's rate.";
m.IsHidden = false;
if (t.Measures.Contains(@"Recycled per person (kg)")) t.Measures[@"Recycled per person (kg)"].Delete();
m = t.AddMeasure(@"Recycled per person (kg)", @"DIVIDE ( [Recycled (t)] * 1000, SUM ( fact_waste[population] ) )", @"1 Observed");
m.FormatString = @"0.0";
m.Description = @"Recycled tonnes x 1000 divided by NRS mid-year population.";
m.IsHidden = false;
if (t.Measures.Contains(@"Generated per person (kg)")) t.Measures[@"Generated per person (kg)"].Delete();
m = t.AddMeasure(@"Generated per person (kg)", @"DIVIDE ( [Generated (t)] * 1000, SUM ( fact_waste[population] ) )", @"1 Observed");
m.FormatString = @"0.0";
m.Description = @"Generated tonnes x 1000 divided by NRS mid-year population.";
m.IsHidden = false;
if (t.Measures.Contains(@"Recycling rate, previous year (%)")) t.Measures[@"Recycling rate, previous year (%)"].Delete();
m = t.AddMeasure(@"Recycling rate, previous year (%)", @"VAR y = SELECTEDVALUE ( dim_year[year] )
RETURN
    IF (
        NOT ISBLANK ( y ),
        CALCULATE ( [Recycling rate (%)], REMOVEFILTERS ( dim_year ), dim_year[year] = y - 1 )
    )", @"2 Change over time");
m.FormatString = @"0.0";
m.Description = @"Recycling rate in the year before the one selected. Needs exactly one year in the filter context; other filters on the year table are removed so the previous year is not filtered out.";
m.IsHidden = false;
if (t.Measures.Contains(@"Year-on-year change (pp)")) t.Measures[@"Year-on-year change (pp)"].Delete();
m = t.AddMeasure(@"Year-on-year change (pp)", @"VAR cur = [Recycling rate (%)]
VAR prev = [Recycling rate, previous year (%)]
RETURN
    IF ( NOT ISBLANK ( cur ) && NOT ISBLANK ( prev ), cur - prev )", @"2 Change over time");
m.FormatString = @"+0.0;-0.0;0.0";
m.Description = @"Recycling rate minus the previous year's, in percentage points. Read with [Year-on-year note]: across 2013-14 and 2020-21 the figures are not like-for-like.";
m.IsHidden = false;
if (t.Measures.Contains(@"Year-on-year like-for-like")) t.Measures[@"Year-on-year like-for-like"].Delete();
m = t.AddMeasure(@"Year-on-year like-for-like", @"VAR y = SELECTEDVALUE ( dim_year[year] )
VAR ok = CALCULATE ( SELECTEDVALUE ( dim_year[yoy_like_for_like] ), REMOVEFILTERS ( dim_year ), dim_year[year] = y )
RETURN
    IF ( NOT ISBLANK ( y ), IF ( ok, 1, 0 ) )", @"2 Change over time");
m.FormatString = @"0";
m.Description = @"1 if the selected year is like-for-like with the year before, 0 if a definition change, the 2020/21 change of vintage and metals method, or the start of the forecasts falls between them. For conditional formatting.";
m.IsHidden = false;
if (t.Measures.Contains(@"Year-on-year note")) t.Measures[@"Year-on-year note"].Delete();
m = t.AddMeasure(@"Year-on-year note", @"VAR y = SELECTEDVALUE ( dim_year[year] )
VAR note = CALCULATE ( MAX ( dim_year[break_note] ), REMOVEFILTERS ( dim_year ), dim_year[year] = y )
RETURN
    IF ( NOT ISBLANK ( note ), ""Not like-for-like with "" & ( y - 1 ) & "": "" & note )", @"2 Change over time");
m.FormatString = @"";
m.Description = @"Why the selected year is not like-for-like with the year before; blank if it is.";
m.IsHidden = false;
if (t.Measures.Contains(@"Benchmark rate (%)")) t.Measures[@"Benchmark rate (%)"].Delete();
m = t.AddMeasure(@"Benchmark rate (%)", @"SELECTEDVALUE ( dim_benchmark[rate_pct] )", @"3 Benchmark");
m.FormatString = @"0.0";
m.Description = @"The project benchmark from dim_benchmark (60%). Blank if the table ever holds more than one benchmark and none is selected, so a gap is never computed against an unnamed target.";
m.IsHidden = false;
if (t.Measures.Contains(@"Benchmark year")) t.Measures[@"Benchmark year"].Delete();
m = t.AddMeasure(@"Benchmark year", @"SELECTEDVALUE ( dim_benchmark[target_year] )", @"3 Benchmark");
m.FormatString = @"0";
m.Description = @"Year the benchmark is applied to (2030).";
m.IsHidden = false;
if (t.Measures.Contains(@"Benchmark caption")) t.Measures[@"Benchmark caption"].Delete();
m = t.AddMeasure(@"Benchmark caption", @"VAR lbl = SELECTEDVALUE ( dim_benchmark[label] )
VAR st = SELECTEDVALUE ( dim_benchmark[status] )
RETURN
    IF (
        NOT ISBLANK ( lbl ),
        lbl & IF ( st = ""confirmed"", """", "" (proposed, awaiting Governance confirmation)"" )
    )", @"3 Benchmark");
m.FormatString = @"";
m.Description = @"Label for visuals: the benchmark and whether Governance has confirmed it. Shows ""proposed"" until reference/benchmarks.csv records the confirmation.";
m.IsHidden = false;
if (t.Measures.Contains(@"Latest observed year")) t.Measures[@"Latest observed year"].Delete();
m = t.AddMeasure(@"Latest observed year", @"CALCULATE ( MAX ( dim_year[year] ), REMOVEFILTERS ( dim_year ), dim_year[is_observed] = TRUE () )", @"3 Benchmark");
m.FormatString = @"0";
m.Description = @"Last year with SEPA data (2024), whatever years are filtered.";
m.IsHidden = false;
if (t.Measures.Contains(@"Recycling rate, latest year (%)")) t.Measures[@"Recycling rate, latest year (%)"].Delete();
m = t.AddMeasure(@"Recycling rate, latest year (%)", @"VAR ly = [Latest observed year]
RETURN
    CALCULATE ( [Recycling rate (%)], REMOVEFILTERS ( dim_year ), dim_year[year] = ly )", @"3 Benchmark");
m.FormatString = @"0.0";
m.Description = @"Recycling rate in the latest observed year, whatever years are filtered.";
m.IsHidden = false;
if (t.Measures.Contains(@"Gap to benchmark (pp)")) t.Measures[@"Gap to benchmark (pp)"].Delete();
m = t.AddMeasure(@"Gap to benchmark (pp)", @"VAR r = [Recycling rate (%)]
VAR b = [Benchmark rate (%)]
RETURN
    IF ( NOT ISBLANK ( r ) && NOT ISBLANK ( b ), b - r )", @"3 Benchmark");
m.FormatString = @"+0.0;-0.0;0.0";
m.Description = @"Benchmark minus the recycling rate in the filtered years; positive = short of the benchmark.";
m.IsHidden = false;
if (t.Measures.Contains(@"Gap to benchmark, latest year (pp)")) t.Measures[@"Gap to benchmark, latest year (pp)"].Delete();
m = t.AddMeasure(@"Gap to benchmark, latest year (pp)", @"VAR r = [Recycling rate, latest year (%)]
VAR b = [Benchmark rate (%)]
RETURN
    IF ( NOT ISBLANK ( r ) && NOT ISBLANK ( b ), b - r )", @"3 Benchmark");
m.FormatString = @"+0.0;-0.0;0.0";
m.Description = @"The ""current gap"": benchmark minus the latest observed rate (2024), whatever years are filtered. Positive = short of the benchmark.";
m.IsHidden = false;
if (t.Measures.Contains(@"Councils at or above benchmark, latest year")) t.Measures[@"Councils at or above benchmark, latest year"].Delete();
m = t.AddMeasure(@"Councils at or above benchmark, latest year", @"VAR b = [Benchmark rate (%)]
RETURN
    IF (
        NOT ISBLANK ( b ),
        COUNTROWS (
            FILTER ( VALUES ( dim_council[council_code] ), [Recycling rate, latest year (%)] >= b )
        ) + 0
    )", @"3 Benchmark");
m.FormatString = @"0";
m.Description = @"How many of the councils in the selection had a latest-year rate at or above the benchmark.";
m.IsHidden = false;
if (t.Measures.Contains(@"Rank, latest year")) t.Measures[@"Rank, latest year"].Delete();
m = t.AddMeasure(@"Rank, latest year", @"IF (
    HASONEVALUE ( dim_council[council_code] ),
    RANKX ( ALL ( dim_council ), [Recycling rate, latest year (%)], , DESC )
)", @"3 Benchmark");
m.FormatString = @"0";
m.Description = @"Council's position among all 32 by latest-year recycling rate (1 = highest; ties share a rank, as SQL RANK). Blank unless one council is selected.";
m.IsHidden = false;
if (t.Measures.Contains(@"Selected scenario")) t.Measures[@"Selected scenario"].Delete();
m = t.AddMeasure(@"Selected scenario", @"IF (
    ISFILTERED ( dim_scenario ),
    SELECTEDVALUE ( dim_scenario[scenario_code] ),
    ""current_trend""
)", @"4 Forecast");
m.FormatString = @"";
m.Description = @"Scenario code the forecast measures use: the one selected, or current_trend when no scenario filter is set. Blank if several are selected.";
m.IsHidden = false;
if (t.Measures.Contains(@"Forecast rate (%)")) t.Measures[@"Forecast rate (%)"].Delete();
m = t.AddMeasure(@"Forecast rate (%)", @"VAR sc = [Selected scenario]
RETURN
    IF (
        HASONEVALUE ( dim_council[council_code] ) && HASONEVALUE ( dim_year[year] ) && NOT ISBLANK ( sc ),
        CALCULATE ( MAX ( fact_forecast[point_pct] ), dim_scenario[scenario_code] = sc )
    )", @"4 Forecast");
m.FormatString = @"0.0";
m.Description = @"Forecast recycling rate (point estimate) for one council, one year and the selected scenario.";
m.IsHidden = false;
if (t.Measures.Contains(@"Forecast lower 80 (%)")) t.Measures[@"Forecast lower 80 (%)"].Delete();
m = t.AddMeasure(@"Forecast lower 80 (%)", @"VAR sc = [Selected scenario]
RETURN
    IF (
        HASONEVALUE ( dim_council[council_code] ) && HASONEVALUE ( dim_year[year] ) && NOT ISBLANK ( sc ),
        CALCULATE ( MAX ( fact_forecast[lower80_pct] ), dim_scenario[scenario_code] = sc )
    )", @"4 Forecast");
m.FormatString = @"0.0";
m.Description = @"Lower bound of the 80% prediction interval (one council, one year, selected scenario).";
m.IsHidden = false;
if (t.Measures.Contains(@"Forecast upper 80 (%)")) t.Measures[@"Forecast upper 80 (%)"].Delete();
m = t.AddMeasure(@"Forecast upper 80 (%)", @"VAR sc = [Selected scenario]
RETURN
    IF (
        HASONEVALUE ( dim_council[council_code] ) && HASONEVALUE ( dim_year[year] ) && NOT ISBLANK ( sc ),
        CALCULATE ( MAX ( fact_forecast[upper80_pct] ), dim_scenario[scenario_code] = sc )
    )", @"4 Forecast");
m.FormatString = @"0.0";
m.Description = @"Upper bound of the 80% prediction interval (one council, one year, selected scenario).";
m.IsHidden = false;
if (t.Measures.Contains(@"Forecast lower 95 (%)")) t.Measures[@"Forecast lower 95 (%)"].Delete();
m = t.AddMeasure(@"Forecast lower 95 (%)", @"VAR sc = [Selected scenario]
RETURN
    IF (
        HASONEVALUE ( dim_council[council_code] ) && HASONEVALUE ( dim_year[year] ) && NOT ISBLANK ( sc ),
        CALCULATE ( MAX ( fact_forecast[lower95_pct] ), dim_scenario[scenario_code] = sc )
    )", @"4 Forecast");
m.FormatString = @"0.0";
m.Description = @"Lower bound of the 95% prediction interval (one council, one year, selected scenario).";
m.IsHidden = false;
if (t.Measures.Contains(@"Forecast upper 95 (%)")) t.Measures[@"Forecast upper 95 (%)"].Delete();
m = t.AddMeasure(@"Forecast upper 95 (%)", @"VAR sc = [Selected scenario]
RETURN
    IF (
        HASONEVALUE ( dim_council[council_code] ) && HASONEVALUE ( dim_year[year] ) && NOT ISBLANK ( sc ),
        CALCULATE ( MAX ( fact_forecast[upper95_pct] ), dim_scenario[scenario_code] = sc )
    )", @"4 Forecast");
m.FormatString = @"0.0";
m.Description = @"Upper bound of the 95% prediction interval (one council, one year, selected scenario).";
m.IsHidden = false;
if (t.Measures.Contains(@"Rate, observed or forecast (%)")) t.Measures[@"Rate, observed or forecast (%)"].Delete();
m = t.AddMeasure(@"Rate, observed or forecast (%)", @"IF (
    SELECTEDVALUE ( dim_year[is_observed] ),
    [Recycling rate (%)],
    [Forecast rate (%)]
)", @"4 Forecast");
m.FormatString = @"0.0";
m.Description = @"SEPA's rate for observed years and the forecast for forecast years, so one line can run 2011-2030. Forecast years show a value only for one council.";
m.IsHidden = false;
if (t.Measures.Contains(@"Forecast rate, benchmark year (%)")) t.Measures[@"Forecast rate, benchmark year (%)"].Delete();
m = t.AddMeasure(@"Forecast rate, benchmark year (%)", @"VAR by = [Benchmark year]
RETURN
    CALCULATE ( [Forecast rate (%)], REMOVEFILTERS ( dim_year ), dim_year[year] = by )", @"4 Forecast");
m.FormatString = @"0.0";
m.Description = @"Forecast rate in the benchmark year (2030) for one council and the selected scenario.";
m.IsHidden = false;
if (t.Measures.Contains(@"Gap to benchmark, benchmark year (pp)")) t.Measures[@"Gap to benchmark, benchmark year (pp)"].Delete();
m = t.AddMeasure(@"Gap to benchmark, benchmark year (pp)", @"VAR f = [Forecast rate, benchmark year (%)]
VAR b = [Benchmark rate (%)]
RETURN
    IF ( NOT ISBLANK ( f ) && NOT ISBLANK ( b ), b - f )", @"4 Forecast");
m.FormatString = @"+0.0;-0.0;0.0";
m.Description = @"The ""2030 gap"": benchmark minus the forecast rate in the benchmark year, for one council and the selected scenario. Positive = forecast short of the benchmark.";
m.IsHidden = false;
if (t.Measures.Contains(@"Probability of reaching benchmark")) t.Measures[@"Probability of reaching benchmark"].Delete();
m = t.AddMeasure(@"Probability of reaching benchmark", @"VAR sc = [Selected scenario]
VAR by = [Benchmark year]
RETURN
    IF (
        HASONEVALUE ( dim_council[council_code] ) && NOT ISBLANK ( sc ),
        CALCULATE (
            MAX ( fact_forecast[prob_reach_benchmark] ),
            REMOVEFILTERS ( dim_year ), dim_year[year] = by,
            dim_scenario[scenario_code] = sc
        )
    )", @"4 Forecast");
m.FormatString = @"0%";
m.Description = @"Forecasting's estimated probability (0-1) that the council reaches the benchmark by the benchmark year, for the selected scenario.";
m.IsHidden = false;
if (t.Measures.Contains(@"Probability dots")) t.Measures[@"Probability dots"].Delete();
m = t.AddMeasure(@"Probability dots", @"VAR p = [Probability of reaching benchmark]
VAR n = MAX ( 0, MIN ( 10, ROUND ( p * 10, 0 ) ) )
RETURN
    IF ( NOT ISBLANK ( p ), REPT ( UNICHAR ( 9679 ), n ) & REPT ( UNICHAR ( 9675 ), 10 - n ) )", @"4 Forecast");
m.FormatString = @"";
m.Description = @"[Probability of reaching benchmark] as 10 dots for the Scenarios page: one filled dot per 10 percentage points, rounded to the nearest 10 (halves round up), so 0.73 shows 7 filled and 3 empty. Blank when the probability is blank. Show the percentage next to it: at 0.04 or 0.96 the dots read 0 or 10, but the event is not impossible or certain.";
m.IsHidden = false;
if (t.Measures.Contains(@"Forecast status")) t.Measures[@"Forecast status"].Delete();
m = t.AddMeasure(@"Forecast status", @"VAR sc = [Selected scenario]
VAR by = [Benchmark year]
VAR st =
    CALCULATE (
        MAX ( fact_forecast[status] ),
        REMOVEFILTERS ( dim_year ), dim_year[year] = by,
        dim_scenario[scenario_code] = sc
    )
VAR bl =
    CALCULATE (
        SELECTEDVALUE ( fact_forecast[borderline] ),
        REMOVEFILTERS ( dim_year ), dim_year[year] = by,
        dim_scenario[scenario_code] = sc
    )
RETURN
    IF (
        HASONEVALUE ( dim_council[council_code] ) && NOT ISBLANK ( st ),
        SWITCH ( st, ""on_track"", ""On track"", ""at_risk"", ""At risk"", st )
            & IF ( bl, "" (borderline)"", """" )
    )", @"4 Forecast");
m.FormatString = @"";
m.Description = @"Forecasting's classification in the benchmark year: ""On track"" or ""At risk"", with ""(borderline)"" when the 80% interval contains the benchmark.";
m.IsHidden = false;
if (t.Measures.Contains(@"Forecast table loaded")) t.Measures[@"Forecast table loaded"].Delete();
m = t.AddMeasure(@"Forecast table loaded", @"IF ( COUNTROWS ( ALL ( fact_forecast ) ) > 0, 1, 0 )", @"4 Forecast");
m.FormatString = @"0";
m.Description = @"1 once Forecasting's table is in the model, 0 before; for a ""forecasts not yet available"" banner.";
m.IsHidden = false;
if (t.Measures.Contains(@"Published rate (%)")) t.Measures[@"Published rate (%)"].Delete();
m = t.AddMeasure(@"Published rate (%)", @"IF (
    HASONEVALUE ( dim_council[council_code] ) && HASONEVALUE ( dim_year[year] ),
    MAX ( fact_waste[recycling_rate_pub] )
)", @"5 Checks");
m.FormatString = @"0.0";
m.Description = @"SEPA's published rate for one council-year, as stored (1 dp for most years). For reconciliation only: totals are never built from it.";
m.IsHidden = true;
if (t.Measures.Contains(@"Rate minus published (pp)")) t.Measures[@"Rate minus published (pp)"].Delete();
m = t.AddMeasure(@"Rate minus published (pp)", @"VAR p = [Published rate (%)]
RETURN
    IF ( NOT ISBLANK ( p ), [Recycling rate (%)] - p )", @"5 Checks");
m.FormatString = @"+0.00;-0.00;0.00";
m.Description = @"[Recycling rate (%)] minus SEPA's published rate for one council-year. Within 0.05 pp wherever SEPA rounds to 1 dp; rule V07/M07 checks all 448.";
m.IsHidden = true;
if (t.Measures.Contains(@"Data release, latest year")) t.Measures[@"Data release, latest year"].Delete();
m = t.AddMeasure(@"Data release, latest year", @"VAR ly = [Latest observed year]
RETURN
    CALCULATE ( MAX ( dim_year[release_id] ), REMOVEFILTERS ( dim_year ), dim_year[year] = ly )", @"5 Checks");
m.FormatString = @"";
m.Description = @"SEPA release the latest observed year comes from, for the data-source footnote.";
m.IsHidden = false;
Info("34 measures created in _Measures.");
