"""Replies may only send customers to app pages that the feature docs mention."""
import unittest

from agents.app_pages import ASK_US, invented_pages, without_invented_pages
from data.mock_data import FEATURE_DOCS
from tests.test_graph_behaviour import FakeLLM, GraphTestCase

DOCS = list(FEATURE_DOCS.values())


class TestInventedPages(unittest.TestCase):
    def test_pages_that_are_not_in_the_docs_are_found(self):
        for text in (
            "View your usage in Settings → Developer → API Usage.",
            "Go to **Billing > Upgrade Plan**.",
            "navigate to *Billing > Upgrade Plan*.",
            "Log in to your Account Settings → Billing page.",
            "Open the Billing page and confirm.",
            "You will see the Seats option in Settings.",
            "Request more seats through the admin console.",
            "Click your account icon in the upper-right corner.",
            "Then select **Account Overview**.",
            "Click the “Upgrade Now” button.",
            "Go to Settings -> Security -> API Keys.",      # each word is real, but not together
        ):
            with self.subTest(text=text):
                self.assertTrue(invented_pages(text, DOCS))

    def test_documented_pages_and_plain_text_are_fine(self):
        for text in (
            "Go to Settings → Appearance → Theme → Select 'Dark'.",
            "Open **Settings** > **Appearance** > **Theme** and choose Dark.",
            "Create a key in Settings -> Developer -> API Keys, then copy it.",
            "Configure it in Settings › Security › SSO.",
            "You will find it in the Analytics tab.",
            "Moving from Starter → Pro gives you 50 seats.",
            "Select “Dark.” The interface changes at once.",
            "You can choose **Pro** or Enterprise. Select the plan you want and tell us.",
            "The Pro option gives you 50 seats.",
            "Open Settings to begin.",
            "This page explains it. Usage above 1,000 calls is refused.",
        ):
            with self.subTest(text=text):
                self.assertEqual(invented_pages(text, DOCS), [])

    def test_customer_may_be_answered_about_a_page_they_named(self):
        text = "Thanks for telling us that the Reports page is slow."
        self.assertTrue(invented_pages(text, DOCS))
        self.assertEqual(invented_pages(text, DOCS, "Your Reports page is slow"), [])

    def test_only_the_wrong_sentence_is_removed(self):
        text = "The limit is 1,000 calls. Check it in Settings → Developer → API Usage. Ask us for more."
        self.assertEqual(without_invented_pages(text, DOCS), "The limit is 1,000 calls. Ask us for more.")

    def test_steps_with_a_wrong_page_are_replaced_as_a_whole(self):
        text = ("Do this:\n\n1. Log in.\n\n2. Go to **Billing > Upgrade Plan**.\n   - Confirm.\n3. Tell your team.\n\n"
                "Then create a key:\n\n1. Open Settings → Developer → API Keys.\n2. Copy the key.\n\nThank you.")
        self.assertEqual(without_invented_pages(text, DOCS),
                         f"Do this:\n\n{ASK_US}\n\nThen create a key:\n\n"
                         "1. Open Settings → Developer → API Keys.\n2. Copy the key.\n\nThank you.")


class TwoDrafts(FakeLLM):
    """Writes the first reply, then the second one when asked again."""
    def __init__(self, *drafts, **replies):
        super().__init__(**replies)
        self.drafts = list(drafts)

    def __call__(self, system, user, **kwargs):
        if "final reply to a customer" in system:
            self.replies["synthesis"] = self.drafts.pop(0)
        return super().__call__(system, user, **kwargs)


class TestReplyInTheGraph(GraphTestCase):
    BAD = "The limit is 1,000 calls. See Settings → Developer → API Usage."

    def test_writer_is_told_which_pages_exist(self):
        llm = FakeLLM()
        self.investigate(llm)
        self.assertIn("Settings -> Developer -> API Keys", llm.prompts["synthesis"][0])

    def test_bad_draft_is_rewritten(self):
        llm = TwoDrafts(self.BAD, "The limit is 1,000 calls.")
        result = self.investigate(llm)
        self.assertEqual(result["response"], "The limit is 1,000 calls.")
        self.assertIn("API Usage", llm.prompts["synthesis"][1])

    def test_page_is_removed_when_the_rewrite_does_not_help(self):
        for second in (self.BAD, "", RuntimeError("rate limited")):
            with self.subTest(second=second):
                result = self.investigate(TwoDrafts(self.BAD, second))
                self.assertEqual(result["response"], "The limit is 1,000 calls.")
                self.assertEqual(result["failed_agents"], [])

    def test_reply_with_nothing_else_becomes_the_standard_message(self):
        result = self.investigate(FakeLLM(synthesis="Go to Billing > Upgrade Plan."))
        self.assertNotIn("Billing", result["response"])
        self.assertEqual(result["failed_agents"], ["SynthesisAgent"])

    def test_good_reply_costs_no_extra_call(self):
        llm = FakeLLM(synthesis="Go to Settings → Appearance → Theme.")
        self.investigate(llm)
        self.assertEqual(len(llm.prompts["synthesis"]), 1)


if __name__ == "__main__":
    unittest.main()
