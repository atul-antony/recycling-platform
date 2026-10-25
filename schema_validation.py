import pandas as pd
import pandera as pa
from pandera import Column, DataFrameSchema, Check

# Define the data quality contract for the Scottish Waste Data
waste_schema = DataFrameSchema({
    # The Council Code must strictly match the Scottish ONS format (e.g., S12000033)
    "Council_Code": Column(str, Check.str_matches(r"^S12\\d{6}"), nullable=False),
    
    # The reporting year must be an integer (e.g., 2024)
    "Year": Column(int, Check.in_range(2011, 2030), nullable=False),
    
    # Tonnages must be floats and cannot be negative
    "Waste_Generated_Tonnage": Column(float, Check.ge(0.0)),
    "Waste_Recycled_Tonnage": Column(float, Check.ge(0.0)),
    
    # Recycling rate must be a float between 0% and 100%
    "Recycling_Rate_Percentage": Column(float, Check.in_range(0.0, 100.0))
})

# Test function to run the validation
def validate_waste_data(df: pd.DataFrame):
    try:
        validated_df = waste_schema.validate(df)
        print("Data Validation Passed! No schema defects found.")
        return validated_df
    except pa.errors.SchemaError as e:
        print(f"Data Validation Failed! Defect isolated: \n{e}")
        # In the future, we will route these errors to your exception audit log
        return None

if __name__ == "__main__":
    # Create test data: Row 1 is perfect, Row 2 has a broken Council Code and negative tonnage
    test_data = pd.DataFrame({
        "Council_Code": ["S12000033", "INVALID_CODE_99"], 
        "Year": [2024, 2024],
        "Waste_Generated_Tonnage": [1500.5, -50.0],
        "Waste_Recycled_Tonnage": [750.2, 0.0],
        "Recycling_Rate_Percentage": [50.0, 0.0]
    })
    
    # Run the validation
    validate_waste_data(test_data)
