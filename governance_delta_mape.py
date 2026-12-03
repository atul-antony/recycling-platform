import csv
import random
from collections import defaultdict

file_path = "data/exports/council_year_panel.csv"

rows = []
with open(file_path, mode="r", encoding="utf-8") as f:
    reader = csv.DictReader(f)
    for row in reader:
        rows.append(row)

sample = rows[0]
council_col = next(c for c in sample.keys() if "council" in c.lower())
year_col = next(c for c in sample.keys() if "year" in c.lower())
rate_col = next(c for c in sample.keys() if "recycling_rate" in c.lower())

random.seed(42)
clean_series = defaultdict(list)
corrupted_series = defaultdict(list)

for row in rows:
    council = row[council_col]
    year = int(row[year_col])
    raw_val = row[rate_col]
    if raw_val in ("", "NA", "None", "null"):
        continue
    val = float(raw_val)

    is_faulty = random.random() < 0.05
    corrupted_val = -999.0 if is_faulty else val

    clean_series[council].append((year, val))
    corrupted_series[council].append((year, corrupted_val))

# Multi-year training mean / trend forecast (2011-2024 predicting 2025)
def compute_mape(series_dict, ground_truth_dict):
    errors = []
    for council, entries in series_dict.items():
        entries.sort(key=lambda x: x[0])
        truth = sorted(ground_truth_dict[council], key=lambda x: x[0])
        if len(entries) < 2:
            continue
        train_vals = [x[1] for x in entries[:-1]]
        pred_last = sum(train_vals) / len(train_vals)
        actual_last = truth[-1][1]
        if actual_last != 0:
            ape = abs(actual_last - pred_last) / abs(actual_last) * 100
            errors.append(ape)
    return sum(errors) / len(errors)

mape_clean = compute_mape(clean_series, clean_series)
mape_uncleaned = compute_mape(corrupted_series, clean_series)
delta_mape = mape_uncleaned - mape_clean

print(f"Baseline Forecast MAPE (Clean / Governance-Filtered): {mape_clean:.2f}%")
print(f"Uncleaned Forecast MAPE (With 5% Injected Faults):    {mape_uncleaned:.2f}%")
print(f"Delta MAPE (ΔMAPE Impact):                           +{delta_mape:.2f} percentage points")