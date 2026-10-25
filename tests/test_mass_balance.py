import pandas as pd
import pytest
# NOTE: Check tests/test_drivers.py and paste the exact imports for 'needs_data' and 'db' here.

# @needs_data  <-- Uncomment and ensure this matches test_drivers.py exactly
def test_mass_balance_reconciliation():
    # NOTE: Paste the db.engine() pattern from test_drivers.py here
    # engine = db.engine() 
    
    query = """
    SELECT waste_generated, waste_recycled, other_diversion, waste_landfilled 
    FROM dw.fact_household_waste
    """
    df = pd.read_sql(query, engine)
    
    outgoing_waste = df['waste_recycled'] + df['other_diversion'] + df['waste_landfilled']
    variance = abs(df['waste_generated'] - outgoing_waste)
    
    anomalies = df[variance > 1.0]
    
    assert len(anomalies) == 75, f"Expected 75 anomalies, found {len(anomalies)}"
