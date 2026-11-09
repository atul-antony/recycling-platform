import psycopg2
from psycopg2 import Error

def create_db_connection():
    """Establishes a connection to the PostgreSQL database."""
    try:
        connection = psycopg2.connect(
            host='localhost',          # Change if using a cloud database
            database='environmental_db', # The name of your database
            user='postgres',           # Default PostgreSQL username
            password='your_password',  # Your PostgreSQL password
            port='5432'                # Default PostgreSQL port
        )
        print("Successfully connected to PostgreSQL database.")
        return connection
    except Error as e:
        print(f"Error while connecting to PostgreSQL: {e}")
        return None

def setup_tables(conn):
    cursor = conn.cursor()
    
    # Drop old tables to prevent stale schema mismatches, then recreate them fresh
    cursor.execute("DROP TABLE IF EXISTS clean_recycling_data CASCADE;")
    cursor.execute("DROP TABLE IF EXISTS dead_letter_queue CASCADE;")
    
    # 1. Create clean data table
    cursor.execute("""
        CREATE TABLE clean_recycling_data (
            id SERIAL PRIMARY KEY,
            council_area VARCHAR(100),
            tonnage_collected NUMERIC,
            recycling_rate_pct NUMERIC,
            contamination_rate_pct NUMERIC,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
    """)
    
    # 2. Create dead-letter queue table for failed records
    cursor.execute("""
        CREATE TABLE dead_letter_queue (
            id SERIAL PRIMARY KEY,
            council_area VARCHAR(100),
            tonnage_collected NUMERIC,
            recycling_rate_pct NUMERIC,
            contamination_rate_pct NUMERIC,
            error_reason TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
    """)
    
    conn.commit()
    cursor.close()

def load_clean_data(conn, records):
    cursor = conn.cursor()
    # Adjust your SQL columns to match your table schema exactly
    insert_query = """
        INSERT INTO clean_recycling_data (council_area, tonnage_collected, recycling_rate_pct, contamination_rate_pct)
        VALUES (%s, %s, %s, %s)
    """
    # Convert each dictionary to a tuple of values
    values = [
        (
            r.get("council_area"), 
            r.get("tonnage_collected"), 
            r.get("recycling_rate_pct"), 
            r.get("contamination_rate_pct", 0.0)
        ) 
        for r in records
    ]
    cursor.executemany(insert_query, values)
    conn.commit()
    cursor.close()

def load_failed_data(conn, records):
    cursor = conn.cursor()
    insert_query = """
        INSERT INTO dead_letter_queue (council_area, tonnage_collected, recycling_rate_pct, contamination_rate_pct, error_reason)
        VALUES (%s, %s, %s, %s, %s)
    """
    # Convert each dictionary to a tuple of values, adding a default error reason if missing
    values = [
        (
            r.get("council_area"), 
            r.get("tonnage_collected"), 
            r.get("recycling_rate_pct"), 
            r.get("contamination_rate_pct", 0.0),
            r.get("error_reason", "Validation Failed / Anomaly Detected")
        ) 
        for r in records
    ]
    cursor.executemany(insert_query, values)
    conn.commit()
    cursor.close()