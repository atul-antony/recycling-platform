import os
import pandas as pd
import pytest
from pathlib import Path
from sqlalchemy import create_engine

# The check to ensure the test only runs when the database is connected
needs_data = pytest.mark.skipif(
    not (os.getenv("DB_URL") and os.getenv("RAW_DIR") and Path(os.getenv("RAW_DIR", "")).is_dir()),
    reason="needs DB_URL and RAW_DIR"
)

@needs_data
def test_mass_balance_reconciliation():
    # Connect to the real database using the environment variable
    engine = create_engine(os.getenv("DB_URL"))
    
    # Query the actual data warehouse table Atul specified
    query = """
    SELECT generated_t, recycled_t, other_diversion_t, landfilled_t 
    FROM dw.fact_household_waste
    """
    df = pd.read_sql(query, engine).astype(float)
    
    # Calculate outgoing waste
    outgoing_waste = df['recycled_t'] + df['other_diversion_t'] + df['landfilled_t']
    
    # Calculate the variance
    variance = abs(df['generated_t'] - outgoing_waste)
    
    # Find any rows where the variance is greater than the 1.0 tonne tolerance
    anomalies = df[variance > 1.0]
    
    # Assert exactly 81 known anomalies exist (75 historical + 6 new from the 2025 data)
    assert len(anomalies) == 81, f"Expected 81 anomalies, found {len(anomalies)}"
