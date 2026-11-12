import random

def load_dictionary():
    return {"fault_types": ["missing_mandatory", "negative_value", "invalid_code"]}

def inject_faults(record):
    """Takes a clean record, injects a fault, and returns (corrupted_record, description)."""
    corrupted = record.copy()
    fault_type = random.choice(["missing_key", "negative_tonnage", "bad_code"])
    
    if fault_type == "missing_key":
        corrupted.pop("tonnage_collected", None)
        return corrupted, "Missing mandatory field: tonnage_collected"
    elif fault_type == "negative_tonnage":
        corrupted["tonnage_collected"] = -100.0
        return corrupted, "Negative values detected in tonnage_collected"
    elif fault_type == "bad_code":
        corrupted["council_code"] = "INVALID_99"
        return corrupted, "Invalid council code format"
    
    return corrupted, "Unknown fault"
