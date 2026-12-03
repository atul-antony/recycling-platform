import os
import re
from governance.resilience import db_loader
from governance.resilience.fault_injector import inject_faults

def validate_record(record):
    """Validates a record against schema rules and returns (is_valid, reason)."""
    # council_code is now strictly mandatory with no default fallback
    missing = [k for k in ["council_code", "council_area", "tonnage_collected", "recycling_rate_pct"] if k not in record or record[k] is None]
    if missing:
        return False, f"Missing mandatory fields: {', '.join(missing)}"
    
    code = record.get("council_code")
    if not bool(re.match(r"^S12\d{6}$", str(code))):
        return False, f"Invalid council code format: {code}"

    negative_fields = [k for k, v in record.items() if isinstance(v, (int, float)) and v < 0]
    if negative_fields:
        return False, f"Negative values detected in: {', '.join(negative_fields)}"
    
    return True, "Valid"

def run_metrics_evaluation():
    print("--- Running Pipeline Resilience & Metrics Demonstration ---")
    
    clean_record = {
        "council_code": "S12000038", # Renfrewshire code
        "council_area": "Renfrewshire",
        "tonnage_collected": 1420.0,
        "recycling_rate_pct": 48.5,
        "contamination_rate_pct": 7.2
    }
    
    total_runs = 10
    caught_count = 0
    valid_data = []
    invalid_data = []
    
    for i in range(1, total_runs + 1):
        corrupted_record, fault_desc = inject_faults(clean_record.copy())
        is_valid, reason = validate_record(corrupted_record)
        
        if is_valid:
            valid_data.append(corrupted_record)
            print(f"Run {i}: ⚠️ Anomaly missed")
        else:
            caught_count += 1
            invalid_data.append({"record": corrupted_record, "reason": reason})
            print(f"Run {i}: ❌ Caught anomaly: {reason}")

    print(f"\nDemonstration complete: Caught {caught_count}/{total_runs} injected faults.")
    return valid_data, invalid_data

if __name__ == "__main__":
    valid_data, invalid_data = run_metrics_evaluation()
    conn = db_loader.create_db_connection()
    if conn:
        db_loader.setup_tables(conn)
        if valid_data:
            db_loader.load_clean_data(conn, valid_data)
        if invalid_data:
            db_loader.load_failed_data(conn, invalid_data)
        conn.close()
        print("Database loading complete.")
