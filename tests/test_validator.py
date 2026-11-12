import pytest
from governance.resilience.pipeline_validator import validate_record

def test_valid_record():
    record = {
        "council_code": "S12000038",
        "council_area": "Renfrewshire",
        "tonnage_collected": 1420.0,
        "recycling_rate_pct": 48.5,
        "contamination_rate_pct": 7.2
    }
    is_valid, _ = validate_record(record)
    assert is_valid == True

def test_missing_mandatory_field():
    record = {
        "council_code": "S12000038",
        "council_area": "Renfrewshire"
        # Missing tonnage_collected
    }
    is_valid, _ = validate_record(record)
    assert is_valid == False

def test_invalid_negative_values():
    record = {
        "council_code": "S12000038",
        "council_area": "Renfrewshire",
        "tonnage_collected": -50.0,
        "recycling_rate_pct": 48.5,
        "contamination_rate_pct": 7.2
    }
    is_valid, _ = validate_record(record)
    assert is_valid == False

def test_invalid_council_code_format():
    record = {
        "council_code": "INVALID_CODE",
        "council_area": "Renfrewshire",
        "tonnage_collected": 1420.0,
        "recycling_rate_pct": 48.5,
        "contamination_rate_pct": 7.2
    }
    is_valid, _ = validate_record(record)
    assert is_valid == False
