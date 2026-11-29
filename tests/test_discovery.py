import asyncio
import json
import unittest
from unittest.mock import AsyncMock

import httpx

from app.evidence import bio_contacts, consolidate, extract, owned_links
from app.main import Discovery, app
from app.models import Intent
from app.platforms import SCOPES, profile
from app.providers import Hit, InvalidQuery, ProviderError, Providers
from examples.verify import CASES, ReviewedExamples


class EvidenceTests(unittest.TestCase):
    def setUp(self):
        self.intent = Intent(valid=True, target_type="individual", **CASES[2])
        self.hit = Hit(CASES[2]["url"], CASES[2]["name"], CASES[2]["summary"], [])

    def test_account_routes(self):
        for url, platform in {
            "https://uk.linkedin.com/in/example": "LinkedIn", "https://twitter.com/example": "X",
            "https://youtube.com/@example": "YouTube", "https://instagram.com/example/": "Instagram",
            "https://facebook.com/profile.php?id=123": "Facebook", "https://threads.net/@example": "Threads",
        }.items():
            with self.subTest(url=url):
                self.assertEqual(profile(url).platform, platform)
        for url in ["https://x.com/home", "https://instagram.com/p/story", "https://x.com/name/status/1",
                    "https://youtube.com/watch?v=a", "https://linkedin.com.evil.org/in/someone",
                    "https://user@x.com/name", "https://x.com:99999/name", "https://threads.net/search",
                    "https://facebook.com/login.php", "https://instagram.com/.."]:
            with self.subTest(url=url):
                self.assertIsNone(profile(url))

    def test_relevance_requires_all_dimensions(self):
        for snippet in ["Startup founder in Berlin", "London startup investor", "London bakery founder"]:
            self.hit.snippet = snippet
            self.assertIsNone(extract(self.hit, self.intent))

    def test_contacts_require_subject_and_valid_format(self):
        self.hit.entities = [{"url": "https://other.org/person", "email": "office@example.org", "name": "Other"}]
        self.assertEqual(len(extract(self.hit, self.intent).social_link), 1)
        self.assertFalse(owned_links({"email": "broken@", "telephone": "020", "sameas": "https://wa.me/12345"}))
        self.assertFalse(owned_links({"contacturl": "https://instagram.com/support"}))
        links = owned_links({"email": "office@example.org", "telephone": "+1 202-555-0123",
                             "sameas": "https://wa.me/12025550123"})
        self.assertEqual({l.platform for l in links}, {"Email", "Phone", "WhatsApp"})
        self.assertEqual({l.platform for l in bio_contacts("My email is office@example.org")}, {"Email"})
        self.assertFalse(bio_contacts("My partner's contact is office@example.org"))
        self.assertFalse(bio_contacts("Reposted: My email is office@example.org"))

    def test_personal_sites_and_identity(self):
        original = extract(self.hit, self.intent)
        other = Hit("https://example.org/founder", self.hit.title, self.hit.snippet, [])
        self.assertIsNone(extract(other, self.intent))
        entity = {"url": other.url, "name": other.title, "kind": "person"}
        other.entities = [entity]
        self.assertEqual(len(consolidate([original, extract(other, self.intent)])), 2)
        entity["sameas"] = self.hit.url
        merged = consolidate([original, extract(other, self.intent), original])
        self.assertEqual(len(merged), 1)
        self.assertEqual({l.platform for l in merged[0].social_link}, {"Google", "LinkedIn"})

    def test_global_query_retains_published_city(self):
        self.hit.entities = [{"url": self.hit.url, "name": self.hit.title, "addresslocality": "London"}]
        intent = self.intent.model_copy(update={"place_terms": [], "country": "", "city": ""})
        self.assertEqual(extract(self.hit, intent).location, "London")


class ApiTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.sources = ReviewedExamples()
        self.engine = Discovery(self.sources)
        app.state.discovery = self.engine
        self.client = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test")
        self.addAsyncCleanup(self.client.aclose)

    async def post(self, query):
        return await self.client.post("/prospect-discovery", json={"query": query})

    async def test_five_required_queries(self):
        for case in CASES:
            with self.subTest(query=case["query"]):
                response = await self.post(case["query"])
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.json()["total_prospects"], 1)
                self.assertEqual(response.json()["prospects"][0]["name"], case["name"])

    async def test_invalid_empty_and_outage(self):
        self.assertEqual((await self.post("   ")).status_code, 422)
        self.sources.search = AsyncMock(return_value=[])
        self.assertEqual((await self.post(CASES[0]["query"])).json()["prospects"], [])
        self.sources.search = AsyncMock(side_effect=ProviderError)
        self.assertEqual((await self.post(CASES[1]["query"])).status_code, 503)
        self.sources.intent = AsyncMock(side_effect=InvalidQuery)
        self.assertEqual((await self.post("tell me a joke")).status_code, 422)

    async def test_partial_results_recover(self):
        search = self.sources.search

        async def partial(scope, intent):
            if scope == "X":
                raise ProviderError()
            return await search(scope, intent)
        self.sources.search = partial
        query = CASES[2]["query"]
        response = await self.post(query)
        self.assertEqual(response.headers["X-Unavailable-Scopes"], "X")
        self.assertEqual(response.json()["total_prospects"], 1)
        self.sources.search = search
        self.assertNotIn("X-Unavailable-Scopes", (await self.post(query)).headers)

    async def test_cache_coalesces_concurrent_calls(self):
        self.sources.intent = AsyncMock(wraps=self.sources.intent)
        self.sources.search = AsyncMock(wraps=self.sources.search)
        await asyncio.gather(*(self.post(CASES[0]["query"]) for _ in range(3)))
        self.assertEqual(self.sources.intent.await_count, 1)
        self.assertEqual(self.sources.search.await_count, len(SCOPES))

    async def test_missing_search_configuration_precedes_inference(self):
        from unittest.mock import patch
        with patch.dict("os.environ", {"BRAVE_SEARCH_API_KEY": "", "GOOGLE_API_KEY": "",
                                       "GOOGLE_CSE_ID": "", "ANTHROPIC_API_KEY": "test-key"}):
            with patch.object(Providers, "intent", new_callable=AsyncMock) as intent:
                async with app.router.lifespan_context(app):
                    self.assertEqual((await self.post(CASES[0]["query"])).status_code, 503)
                    intent.assert_not_awaited()


class ProviderTests(unittest.IsolatedAsyncioTestCase):
    async def test_wire_formats_and_retry(self):
        intent = Intent(valid=True, target_type="individual", **CASES[2])
        requests = []

        def serve(request):
            requests.append(request)
            if len(requests) == 2:
                return httpx.Response(429, headers={"Retry-After": "0"})
            if request.method == "POST":
                body = json.loads(request.content)
                self.assertEqual(request.url.host, "api.anthropic.com")
                self.assertEqual(body["model"], "claude-haiku-5-5")
                self.assertEqual(body["messages"][0]["content"], "some query")
                self.assertEqual(body["output_config"]["format"]["type"], "json_schema")
                return httpx.Response(200, json={"stop_reason": "end_turn", "content": [
                    {"type": "text", "text": intent.model_dump_json()}]})
            if "googleapis" in request.url.host:
                return httpx.Response(200, json={"items": [{"title": "Site", "pagemap": {
                    "person": [{"name": "Site"}]}, "link": "https://example.org", "snippet": "Evidence"}]})
            return httpx.Response(200, json={"web": {"results": [{"title": "Site", "url": "https://example.org",
                                                                 "description": "Evidence"}]}})

        async with httpx.AsyncClient(transport=httpx.MockTransport(serve)) as client:
            sources = Providers(client)
            sources.anthropic_key = sources.engine = sources.google = sources.brave = "test-key"
            self.assertEqual(await sources.intent("some query"), intent)
            self.assertEqual((await sources.search("LinkedIn", intent))[0].entities[0]["kind"], "person")
            sources.google = None
            self.assertEqual((await sources.search("Instagram", intent))[0].snippet, "Evidence")
            self.assertIn("site:instagram.com", requests[-1].url.params["q"])
            self.assertEqual(len(requests), 4)
