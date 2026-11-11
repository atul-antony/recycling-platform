import db_loader
import os
import re
from fault_injector import load_dictionary, inject_faults

def validate_and_load_record(record):
    """Validates a record against schema rules before committing to PostgreSQL."""
    # 1. Schema Validation Check (Mandatory Keys & Nulls)
    missing_mandatory = [k for k in ["council_area", "tonnage_collected", "recycling_rate_pct"] if k not in record or record[k] is None]
    
    # 2. Format Validation Check (Council Code 9-character format e.g., S12000033)
    council_code = record.get("council_code", "S12000033")
    code_pattern = re.compile(r"^S12\d{6}$")
    invalid_code = not bool(code_pattern.match(str(council_code))) if "council_code" in record else False

    # 3. Business Logic / Range Validation Check (e.g., no negative tonnages/rates)
    invalid_values = [k for k, v in record.items() if isinstance(v, (int, float)) and v < 0]
    
    if missing_mandatory or invalid_values or invalid_code:
        return False # Invalid / Fault detected
    return True # Valid / Clean

def run_metrics_evaluation():
    print("--- Running Pipeline Resilience & Metrics Evaluation ---")
    
    clean_record = {
        "council_code": "S12000033",
        "council_area": "Renfrewshire",
        "tonnage_collected": 1420.0,
        "recycling_rate_pct": 48.5,
        "contamination_rate_pct": 7.2
    }
    
    total_runs = 10
    true_positives = 0  # Fault injected AND successfully caught
    false_negatives = 0 # Fault injected BUT missed by validator

    valid_data = []
    invalid_data = []
    
    for i in range(1, total_runs + 1):
        record_to_test = clean_record.copy()
        
        # Inject a fault
        corrupted_record = inject_faults(record_to_test)
        
        # Run through validator
        is_valid = validate_and_load_record(corrupted_record)
        
        # Categorize for database insertion
        if is_valid:
            valid_data.append(corrupted_record)
        else:
            invalid_data.append(corrupted_record)

        if not is_valid:
            true_positives += 1
            print(f"Run {i}: ❌ Anomaly correctly caught and quarantined.")
        else:
            false_negatives += 1
            print(f"Run {i}: ⚠️ Anomaly missed! Passed into database.")

    recall = (true_positives / total_runs) * 100
    
    print("\n==============================")
    print(f"Total Test Batches: {total_runs}")
    print(f"Anomalies Caught: {true_positives}")
    print(f"Pipeline Recall Rate: {recall:.1f}%")
    print("==============================")

    return valid_data, invalid_data

if __name__ == "__main__":
    valid_data, invalid_data = run_metrics_evaluation()

    print("\nConnecting to PostgreSQL to load results...")
    conn = db_loader.create_db_connection()

    if conn:
        db_loader.setup_tables(conn)
        
        if valid_data:
            db_loader.load_clean_data(conn, valid_data)
        
        if invalid_data:
            db_loader.load_failed_data(conn, invalid_data)
        
        conn.close()
        print("Database loading complete.")
