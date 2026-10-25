import pandas as pd
import pytest

# Sample SEPA data representing Waste Generated, Recycled, Landfilled, and Diverted
@pytest.fixture
def sample_sepa_data():
    return pd.DataFrame({
        "Council_Code": ["S12000033", "S12000042", "S12000021"],
        "Waste_Generated": [1000.0, 500.5, 2000.0],
        "Waste_Recycled": [400.0, 250.0, 1000.0],
        "Waste_Landfilled": [300.0, 200.5, 500.0],
        "Waste_Diverted": [300.0, 50.0, 510.0] # The last row sums to 2010 (invalid)
    })

def test_mass_balance_reconciliation(sample_sepa_data):
    # Calculate the sum of outgoing waste
    outgoing_waste = (
        sample_sepa_data["Waste_Recycled"] + 
        sample_sepa_data["Waste_Landfilled"] + 
        sample_sepa_data["Waste_Diverted"]
    )
    
    # Calculate the variance from the reported generated waste
    variance = abs(sample_sepa_data["Waste_Generated"] - outgoing_waste)
    
    # Define the acceptable tolerance (e.g., 1.0 tonne for rounding differences)
    tolerance = 1.0
    
    # Identify any rows where the variance exceeds the tolerance
    anomalies = sample_sepa_data[variance > tolerance]
    
    # The test fails if any anomalies exist, outputting the broken records
    assert anomalies.empty, f"Mass-balance audit failed. Anomalies detected:\n{anomalies}"