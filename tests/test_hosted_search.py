from unittest import IsolatedAsyncioTestCase, TestCase
from unittest.mock import AsyncMock
from time import monotonic

from fastapi import HTTPException

from app.main import Discovery
from app.providers import ProviderError, cited_hits


class SearchEvidenceTests(TestCase):
    def test_only_source_excerpts_join_to_returned_urls(self):
        source = "https://linkedin.com/in/test"
        data = {"stop_reason": "end_turn", "content": [
            {"type": "web_search_tool_result", "content": [{"url": source, "title": "Test"}]},
            {"type": "text", "text": "Invented contact and job.", "citations": [
                {"type": "web_search_result_location", "url": source, "cited_text": "London"},
                {"type": "web_search_result_location", "url": source, "cited_text": "founder"},
                {"type": "web_search_result_location", "url": "https://example.org", "cited_text": "other"},
            ]},
        ]}
        hits = cited_hits(data)
        self.assertEqual([h.snippet for h in hits], ["London founder"])

    def test_tool_outage_and_real_empty_search(self):
        with self.assertRaises(ProviderError):
            cited_hits({"content": [{"type": "web_search_tool_result", "content": {"error_code": "unavailable"}}]})
        self.assertEqual(cited_hits({"content": [{"type": "web_search_tool_result", "content": []}]}), [])


class BudgetTests(IsolatedAsyncioTestCase):
    async def test_global_limits_before_spend_and_cached_reads(self):
        provider = AsyncMock()
        discovery = Discovery(provider)
        discovery.attempts.extend([monotonic()] * 5)
        with self.assertRaises(HTTPException) as caught:
            await discovery.run("New request")
        self.assertEqual(caught.exception.status_code, 429)
        provider.intent.assert_not_called()
        discovery.results["known request"] = []
        self.assertEqual(await discovery.run("Known request"), ([], []))
