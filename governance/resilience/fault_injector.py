import random

def load_dictionary():
    """Loads injection parameters or dictionaries if needed."""
    return {"fault_types": ["missing_mandatory", "negative_value", "invalid_code"]}

def inject_faults(record):
    """Takes a clean record and randomly injects a fault for resilience testing."""
    corrupted = record.copy()
    fault_type = random.choice(["missing_key", "negative_tonnage", "bad_code"])
    
    if fault_type == "missing_key":
        # Remove a mandatory key
        corrupted.pop("tonnage_collected", None)
    elif fault_type == "negative_tonnage":
        # Make a value negative
        corrupted["tonnage_collected"] = -100.0
    elif fault_type == "bad_code":
        # Introduce an invalid council code format
        corrupted["council_code"] = "INVALID_99"
        
    return corrupted
