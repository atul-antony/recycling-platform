# Load .env (DB_URL, RAW_DIR) before any test module evaluates its skip conditions.
import pipeline.config  # noqa: F401
