"""test_database.py — PostgreSQL schema, seed data and queries."""
import unittest

from data.extended_mock_data import get_all_billing, get_all_contracts, get_all_customers
from database import db, repository as repo


class TestSeed(unittest.TestCase):
    def test_every_customer_and_contract_is_loaded_unchanged(self):
        for cid, expected in get_all_customers().items():
            row = repo.get_customer(cid)
            self.assertEqual({k: row[k] for k in expected}, expected)
        for cid, expected in get_all_contracts().items():
            row = repo.get_contract(cid)
            self.assertEqual({k: row[k] for k in expected}, expected)

    def test_billing_is_newest_first(self):
        expected = sorted(get_all_billing()["CUST-001"], key=lambda r: r["date"], reverse=True)
        self.assertEqual(repo.get_billing("CUST-001"), expected)

    def test_setup_can_run_twice(self):
        before = len(repo.list_customers())
        db.setup()
        self.assertEqual(len(repo.list_customers()), before)
        self.assertEqual(before, 25)

    def test_unknown_customer_is_none(self):
        self.assertIsNone(repo.get_customer("CUST-999"))

    def test_input_is_never_run_as_sql(self):
        self.assertIsNone(repo.get_customer("x' OR '1'='1"))


class TestTickets(unittest.TestCase):
    def test_oldest_unanswered_ticket_only(self):
        self.assertEqual(repo.get_unanswered_ticket("CUST-003")["created_at"], "2024-03-01T09:00:00")
        self.assertIsNone(repo.get_unanswered_ticket("CUST-012"))   # already answered
        self.assertIsNone(repo.get_unanswered_ticket("CUST-001"))   # no ticket

    def test_escalation_ticket_round_trip(self):
        ticket = {"ticket_id": "ESC-TEST01", "reason": "r", "priority": "P1", "team": "Finance",
                  "status": "open", "created_at": "2026-01-02T03:04:05", "context": {"q": "x"}}
        repo.save_escalation(ticket)
        self.addCleanup(repo.delete_escalation, "ESC-TEST01")
        self.assertEqual(repo.get_escalation("ESC-TEST01"), ticket)


class TestConversation(unittest.TestCase):
    def setUp(self):
        repo.clear_conversations()

    def test_last_turns_in_order(self):
        for i in range(5):
            repo.add_turn("conv", "CUST-001", f"q{i}", f"a{i}")
        self.assertEqual([t["query"] for t in repo.recent_turns("conv", "CUST-001", 3)],
                         ["q2", "q3", "q4"])

    def test_history_never_crosses_customers(self):
        repo.add_turn("conv", "CUST-001", "secret", "a")
        self.assertEqual(repo.recent_turns("conv", "CUST-002", 3), [])
        self.assertEqual(repo.recent_turns("conv", None, 3), [])


class TestEvents(unittest.TestCase):
    def setUp(self):
        repo.clear_events()

    def test_events_filter_by_session(self):
        repo.add_event("S1", "a", {"n": 1})
        repo.add_event("S2", "b", {})
        event, = repo.list_events("S1")
        self.assertEqual((event["session"], event["event"], event["data"]), ("S1", "a", {"n": 1}))

    def test_old_events_are_trimmed(self):
        for i in range(12):
            repo.add_event("S", f"e{i}", {})
        repo.trim_events(keep=5)
        self.assertEqual([e["event"] for e in repo.list_events()], [f"e{i}" for i in range(7, 12)])
