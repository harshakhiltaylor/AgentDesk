"""
db.py
-----
PostgreSQL connection pool, schema creation and sample data.

Set up by hand with:  python -m database.db
"""
import atexit
import os
from functools import lru_cache
from pathlib import Path

import psycopg
from dotenv import load_dotenv
from psycopg import sql
from psycopg.conninfo import conninfo_to_dict, make_conninfo
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from psycopg_pool import ConnectionPool

load_dotenv(Path(__file__).parent.parent / ".env")

DEFAULT_URL = "postgresql://agentdesk:agentdesk@localhost:5432/agentdesk"


def database_url() -> str:
    return os.getenv("DATABASE_URL") or DEFAULT_URL


@lru_cache(maxsize=1)
def pool() -> ConnectionPool:
    """One shared pool, opened on first use."""
    shared = ConnectionPool(database_url(), min_size=1, max_size=10, timeout=5, open=True,
                            check=ConnectionPool.check_connection,
                            kwargs={"row_factory": dict_row, "connect_timeout": 5})
    atexit.register(shared.close)
    return shared


def query(statement: str, params=()) -> list[dict]:
    with pool().connection() as conn:
        return conn.execute(statement, params).fetchall()


def execute(statement: str, params=()) -> None:
    with pool().connection() as conn:
        conn.execute(statement, params)


def create_database_if_missing() -> None:
    """Create the database named in DATABASE_URL. Used for the test database."""
    name = conninfo_to_dict(database_url())["dbname"]
    with psycopg.connect(make_conninfo(database_url(), dbname="postgres"), autocommit=True,
                         connect_timeout=5) as conn:
        if not conn.execute("SELECT 1 FROM pg_database WHERE datname = %s", (name,)).fetchone():
            conn.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))


def setup() -> None:
    """Create missing tables, and load the sample data if there are no customers yet."""
    with pool().connection() as conn:
        # One process at a time, so parallel starts cannot collide
        conn.execute("SELECT pg_advisory_xact_lock(727001)")
        conn.execute((Path(__file__).parent / "schema.sql").read_text())
        if not conn.execute("SELECT 1 FROM customers LIMIT 1").fetchone():
            _load_sample_data(conn)


def _load_sample_data(conn) -> None:
    from data.extended_mock_data import (
        EXTENDED_TICKETS, get_all_billing, get_all_contracts, get_all_customers)
    from data.mock_data import FEATURE_DOCS, FEATURE_MATRIX, SUPPORT_TICKETS

    def insert(table: str, columns: list[str], rows: list[dict]) -> None:
        statement = sql.SQL("INSERT INTO {} ({}) VALUES ({})").format(
            sql.Identifier(table),
            sql.SQL(", ").join(map(sql.Identifier, columns)),
            sql.SQL(", ").join([sql.Placeholder()] * len(columns)))
        with conn.cursor() as cur:
            cur.executemany(statement, [[row.get(c) for c in columns] for row in rows])

    limits = ("api_rate_limit", "seats_limit")
    insert("plans", ["name", "features", *limits], [
        {"name": name, "features": Jsonb({k: v for k, v in plan.items() if k not in limits}),
         **{k: plan[k] for k in limits}} for name, plan in FEATURE_MATRIX.items()])
    insert("feature_docs", ["feature", "name", "description", "setup", "plans", "note"],
           [{"feature": key, **doc} for key, doc in FEATURE_DOCS.items()])
    insert("customers", ["customer_id", "name", "email", "company", "industry", "plan", "seats",
                         "seats_used", "account_status", "features_enabled", "mrr", "created_at"],
           list(get_all_customers().values()))
    insert("contracts", ["contract_id", "customer_id", "plan", "start_date", "end_date",
                         "sla_response_hours", "included_features", "seats", "special_terms",
                         "sla_violation_penalty"], list(get_all_contracts().values()))
    insert("billing_history", ["invoice", "customer_id", "date", "amount", "status"],
           [{"customer_id": cid, **row} for cid, rows in get_all_billing().items() for row in rows])
    insert("support_tickets", ["ticket_id", "customer_id", "contract_id", "created_at", "issue",
                               "priority", "status", "last_response_at"],
           list({**SUPPORT_TICKETS, **EXTENDED_TICKETS}.values()))


if __name__ == "__main__":
    setup()
    print("Database ready:", {t: query(f"SELECT count(*) AS n FROM {t}")[0]["n"] for t in
                              ("customers", "contracts", "billing_history", "support_tickets")})
