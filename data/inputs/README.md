# Inputs from teammates

Files here are produced by group members, not downloaded, so they are committed
(unlike the raw files) and have no fixed checksum.

| File | From | Read by |
|---|---|---|
| `forecast_table.csv` | Forecasting lead | `python -m pipeline build` → `dw.fact_forecast` → `bi.fact_forecast` |

`forecast_table_TEMPLATE.csv` has the exact header. The column rules are in
`docs/powerbi_model.md` section 4. The build checks them (rule M04) and loads the
file only if every check passes; otherwise the forecast table stays empty and the
build output says what to fix.
