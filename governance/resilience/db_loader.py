import os
import json
import psycopg
from dotenv import load_dotenv
from urllib.parse import urlparse

load_dotenv()

def create_db_connection():
    """Creates a PostgreSQL connection using psycopg 3 with strict TEST_DB_URL validation."""
    # 1. Enforce strict TEST_DB_URL with no fallback to DB_URL
    db_url = os.getenv("TEST_DB_URL")
    if not db_url:
        raise ValueError("CRITICAL: TEST_DB_URL is not set. Refusing to run in a non-test environment.")
    
    # Verify that the database name strictly ends in _test
    parsed_url = urlparse(db_url)
    db_name = parsed_url.path.lstrip('/')
    if not db_name.endswith('_test'):
        raise ValueError(f"CRITICAL: Database name '{db_name}' does not end in '_test'. Refusing execution.")

    # 2. Fix connection string format for psycopg (replace SQLAlchemy prefix)
    db_url = db_url.replace("postgresql+psycopg://", "postgresql://", 1)

    try:
        conn = psycopg.connect(db_url)
        return conn
    except Exception as e:
        raise RuntimeError(f"Database connection failed: {e}")

def setup_tables(conn):
    """Sets up clean tables and audit exception tracking."""
    with conn.cursor() as cur:
        cur.execute("""
            DROP TABLE IF EXISTS clean_recycling_data CASCADE;
            DROP TABLE IF EXISTS audit_exception CASCADE;
            
            CREATE TABLE clean_recycling_data (
                id SERIAL PRIMARY KEY,
                council_code VARCHAR(10),
                council_area TEXT,
                tonnage_collected FLOAT,
                recycling_rate_pct FLOAT,
                contamination_rate_pct FLOAT,
                loaded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
            
            CREATE TABLE audit_exception (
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
                    record.get("council_code"), # 3. Dropped "S12000038" default fallback to match validation
                    record.get("council_area"),
                    record.get("tonnage_collected"),
                    record.get("recycling_rate_pct"),
                    record.get("contamination_rate_pct")
                )
            )
        conn.commit()

def load_failed_data(conn, failed_records):
    """Inserts failed payloads as valid JSON using json.dumps with specific reasons."""
    with conn.cursor() as cur:
        for item in failed_records:
            record = item.get("record")
            reason = item.get("reason", "Unknown validation exception")
            cur.execute(
                """INSERT INTO audit_exception (payload, error_reason)
                    VALUES (%s, %s)""",
                (json.dumps(record), reason)
            )
        conn.commit()
