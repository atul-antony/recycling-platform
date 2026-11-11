import pytest
from governance.resilience.pipeline_validator import validate_and_load_record

def test_valid_record():
    record = {
        "council_code": "S12000033",
        "council_area": "Renfrewshire",
        "tonnage_collected": 1420.0,
        "recycling_rate_pct": 48.5,
        "contamination_rate_pct": 7.2
    }
    assert validate_and_load_record(record) == True

def test_missing_mandatory_field():
    record = {
        "council_code": "S12000033",
        "council_area": "Renfrewshire"
        # Missing tonnage_collected and recycling_rate_pct
    }
    assert validate_and_load_record(record) == False

def test_invalid_negative_values():
    record = {
        "council_code": "S12000033",
        "council_area": "Renfrewshire",
        "tonnage_collected": -50.0,
        "recycling_rate_pct": 48.5,
        "contamination_rate_pct": 7.2
    }
    assert validate_and_load_record(record) == False

def test_invalid_council_code_format():
    record = {
        "council_code": "INVALID_CODE",
        "council_area": "Renfrewshire",
        "tonnage_collected": 1420.0,
        "recycling_rate_pct": 48.5,
        "contamination_rate_pct": 7.2
    }
    assert validate_and_load_record(record) == False
