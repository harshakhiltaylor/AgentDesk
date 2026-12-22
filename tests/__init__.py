"""Tests use a separate database, created on demand, and never your real data."""
import os

from dotenv import load_dotenv

load_dotenv(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".env"))
os.environ.setdefault("GROQ_API_KEY", "offline-test-key")
os.environ["OTEL_EXPORTER_OTLP_ENDPOINT"] = ""   # never send test spans
os.environ["DATABASE_URL"] = os.getenv(
    "TEST_DATABASE_URL", "postgresql://agentdesk:agentdesk@localhost:5432/agentdesk_test")

from database import db  # noqa: E402

db.create_database_if_missing()
db.setup()
