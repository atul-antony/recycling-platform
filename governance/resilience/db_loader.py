import os
from urllib.parse import urlparse

def get_test_db_url():
    # Strict TEST_DB_URL with no fallback to DB_URL
    db_url = os.getenv("TEST_DB_URL")
    if not db_url:
        raise ValueError("CRITICAL: TEST_DB_URL is not set. Refusing to run in a non-test environment.")
    
    # Enforce that the database name ends in _test
    parsed_url = urlparse(db_url)
    db_name = parsed_url.path.lstrip('/')
    if not db_name.endswith('_test'):
        raise ValueError(f"CRITICAL: Database name '{db_name}' does not end in '_test'. Refusing execution.")
        
    return db_url
