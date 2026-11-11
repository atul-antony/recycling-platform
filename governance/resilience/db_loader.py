import os
import psycopg
from dotenv import load_dotenv

# Load environment variables from the project root .env file
load_dotenv()

def create_db_connection():
    """Creates a PostgreSQL connection using psycopg 3 and environment variables."""
    try:
        conn = psycopg.connect(
            dbname=os.getenv("DB_NAME", "environmental_db"),
            user=os.getenv("DB_USER", "postgres"),
            password=os.getenv("DB_PASSWORD", "postgres"),
            host=os.getenv("DB_HOST", "localhost"),
            port=os.getenv("DB_PORT", "5432")
        )
        return conn
    except Exception as e:
        print(f"Database connection failed: {e}")
        return None

def setup_tables(conn):
    """Sets up clean tables and the Dead-Letter Queue."""
    with conn.cursor() as cur:
        cur.execute("""
            DROP TABLE IF EXISTS clean_recycling_data CASCADE;
            DROP TABLE IF EXISTS dead_letter_queue CASCADE;
            
            CREATE TABLE clean_recycling_data (
                id SERIAL PRIMARY KEY,
                council_code VARCHAR(10),
                council_area TEXT,
                tonnage_collected FLOAT,
                recycling_rate_pct FLOAT,
                contamination_rate_pct FLOAT,
                loaded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
            
            CREATE TABLE dead_letter_queue (
                id SERIAL PRIMARY KEY,
                payload JSONB,
                error_reason TEXT,
                quarantined_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
        """)
        conn.commit()

def load_clean_data(conn, data):
    with conn.cursor() as cur:
        for record in data:
            cur.execute(
                """INSERT INTO clean_recycling_data (council_code, council_area, tonnage_collected, recycling_rate_pct, contamination_rate_pct)
                   VALUES (%s, %s, %s, %s, %s)""",
                (
                    record.get("council_code", "S12000033"),
                    record.get("council_area"),
                    record.get("tonnage_collected"),
                    record.get("recycling_rate_pct"),
                    record.get("contamination_rate_pct")
                )
            )
        conn.commit()

def load_failed_data(conn, data):
    with conn.cursor() as cur:
        for record in data:
            cur.execute(
                """INSERT INTO dead_letter_queue (payload, error_reason)
                   VALUES (%s, %s)""",
                (str(record), "Validation rule violation / schema anomaly")
            )
        conn.commit()
