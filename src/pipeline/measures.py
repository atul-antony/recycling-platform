"""Power BI measures: powerbi/measures.yaml -> DAX file, Tabular Editor script
and the measure dictionary, plus a static check that every reference in the
DAX exists in the model (rule M08)."""
from __future__ import annotations

import re

import yaml

from . import config

MEASURES_FILE = config.REPO_ROOT / "powerbi" / "measures.yaml"
DAX_FILE = config.REPO_ROOT / "powerbi" / "measures.dax"
CSX_FILE = config.REPO_ROOT / "powerbi" / "create_measures.csx"
MD_FILE = config.REPO_ROOT / "docs" / "measure_dictionary.md"

# Power BI table name -> bi view it is imported from (docs/powerbi_model.md)
MODEL_TABLES = {
    "dim_council": "dim_council",
    "dim_year": "dim_year",
    "dim_scenario": "dim_scenario",
    "dim_benchmark": "dim_benchmark",
    "fact_waste": "fact_waste",
    "fact_forecast": "fact_forecast",
}

_COLUMN_REF = re.compile(r"\b([A-Za-z_][A-Za-z0-9_]*)\[([^\]]+)\]")
_MEASURE_REF = re.compile(r"(?<![A-Za-z0-9_\]])\[([^\]]+)\]")
_TABLE_ARG = re.compile(r"\b(?:ALL|REMOVEFILTERS|ISFILTERED|COUNTROWS|ISEMPTY|VALUES)\s*\(\s*([A-Za-z_][A-Za-z0-9_]*)\s*\)")


def load() -> dict:
    with open(MEASURES_FILE, encoding="utf-8") as f:
        return yaml.safe_load(f)


def check_references(bi_columns: dict[str, set[str]]) -> list[str]:
    """Every table[column] must be a column of the matching bi view, every
    [Measure] a defined measure, every bare table argument a model table."""
    d = load()
    names = [m["name"] for m in d["measures"]]
    problems = [f"duplicate measure name {n!r}" for n in {n for n in names if names.count(n) > 1}]
    defined = set(names)
    for m in d["measures"]:
        for key in ("name", "folder", "description", "dax", "sql"):
            if not m.get(key) and m.get(key) != "":
                problems.append(f"{m.get('name', '?')}: no {key}")
        dax = m["dax"]
        stripped = re.sub(r'"[^"]*"', '""', dax)          # ignore text inside string literals
        for table, col in _COLUMN_REF.findall(stripped):
            view = MODEL_TABLES.get(table)
            if view is None:
                problems.append(f"{m['name']}: unknown table {table}")
            elif col not in bi_columns.get(view, set()):
                problems.append(f"{m['name']}: {table}[{col}] is not a column of bi.{view}")
        for ref in _MEASURE_REF.findall(stripped):
            if ref not in defined:
                problems.append(f"{m['name']}: [{ref}] is not a defined measure")
            elif ref == m["name"]:
                problems.append(f"{m['name']}: refers to itself")
        for table in _TABLE_ARG.findall(stripped):
            if table not in MODEL_TABLES:
                problems.append(f"{m['name']}: unknown table {table}")
    return problems


def _dax_block(m: dict) -> str:
    body = m["dax"].strip()
    lines = [f"// {m['folder']} | format: {m.get('format') or '(text)'}"
             + (" | hidden" if m.get("hidden") else ""),
             *[f"// {line}" for line in _wrap(m["description"], 92)],
             f"{m['name']} =" + ("\n" + _indent(body, 4) if "\n" in body else f" {body}"),
             ""]
    return "\n".join(lines)


def _indent(s: str, n: int) -> str:
    return "\n".join(" " * n + line if line else line for line in s.splitlines())


def _wrap(s: str, width: int) -> list[str]:
    words, out, cur = s.split(), [], ""
    for w in words:
        if len(cur) + len(w) + 1 > width and cur:
            out.append(cur)
            cur = w
        else:
            cur = f"{cur} {w}".strip()
    return out + ([cur] if cur else [])


def _cs(s: str) -> str:
    return '@"' + s.replace('"', '""') + '"'


def write_outputs() -> None:
    d = load()
    ms = d["measures"]
    table = d["measure_table"]

    dax = ["// Power BI measures for the Scottish Council Recycling Analytics Platform.",
           "// Generated from powerbi/measures.yaml by `python -m pipeline measures`. Do not edit by hand.",
           f"// Create each one in the '{table}' table: New measure, paste from the name to the end of",
           "// the expression, then set the format string and display folder shown above it.",
           "// Units: rates are percentages 0-100; differences are percentage points (pp).", ""]
    dax += [_dax_block(m) for m in ms]
    DAX_FILE.write_text("\n".join(dax), encoding="utf-8")

    cs = ["// Tabular Editor 2 script: creates or replaces every measure in the model.",
          "// Generated from powerbi/measures.yaml by `python -m pipeline measures`. Do not edit by hand.",
          "// Power BI Desktop: External Tools > Tabular Editor > C# Script tab > open this file > Run (F5),",
          "// then Save (Ctrl+S) to write the measures back to Power BI.",
          f'var t = Model.Tables["{table}"];',
          "Measure m;"]
    for m in ms:
        cs += [f"if (t.Measures.Contains({_cs(m['name'])})) t.Measures[{_cs(m['name'])}].Delete();",
               f"m = t.AddMeasure({_cs(m['name'])}, {_cs(m['dax'].strip())}, {_cs(m['folder'])});",
               f"m.FormatString = {_cs(m.get('format') or '')};",
               f"m.Description = {_cs(m['description'].strip())};",
               f"m.IsHidden = {'true' if m.get('hidden') else 'false'};"]
    cs.append(f'Info("{len(ms)} measures created in {table}.");')
    CSX_FILE.write_text("\n".join(cs) + "\n", encoding="utf-8")

    md = ["# Measure dictionary", "",
          "Generated from `powerbi/measures.yaml` by `python -m pipeline measures`. Do not edit by hand.", "",
          "Every number on the dashboard comes from one of these measures. Rates are percentages "
          "(0-100) and differences are percentage points (pp). A rate over several councils or years "
          "is summed recycled tonnes over summed generated tonnes, never an average of rates. "
          "Gap = benchmark minus rate, so a positive gap means short of the benchmark. "
          "The SQL column holds the same number, computed in the database, for checking the DAX "
          "(rule M07 and the cell check in `docs/powerbi_model.md`).", ""]
    for folder in dict.fromkeys(m["folder"] for m in ms):
        md += [f"## {folder}", "", "| Measure | Format | Definition | Same number in SQL |", "|---|---|---|---|"]
        for m in [m for m in ms if m["folder"] == folder]:
            desc = " ".join(m["description"].split()) + (" *(hidden)*" if m.get("hidden") else "")
            md.append(f"| {m['name']} | `{m.get('format') or 'text'}` | {desc} | `{m['sql']}` |")
        md.append("")
    md += ["## DAX", ""]
    for m in ms:
        md += [f"**{m['name']}**", "", "```dax", m["dax"].strip(), "```", ""]
    MD_FILE.write_text("\n".join(md), encoding="utf-8")
