import unittest

import httpx

from examples.reviewed import app
from examples.verify import CASES


class PublicDemoTests(unittest.IsolatedAsyncioTestCase):
    async def test_free_text_and_examples(self):
        async with app.router.lifespan_context(app):
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://demo") as c:
                checks = {r["query"]: [r["name"]] for r in CASES}
                checks.update({
                    "F1 lovers in India": ["Nikhil Bhalla", "Nimit Parekh"],
                    "Formula One fans based in Mumbai": ["Nikhil Bhalla", "Nimit Parekh"],
                    "F1 fans in London": [],
                    "Robotics founders in Berlin": [],
                    "Find cricket fans in India": ["Abhishek Paliwal"],
                })
                for query, expected in checks.items():
                    with self.subTest(query=query):
                        r = await c.post("/prospect-discovery", json={"query": query})
                        self.assertEqual(r.status_code, 200)
                        self.assertEqual([p["name"] for p in r.json()["prospects"]], expected)
                        self.assertEqual(r.json()["total_prospects"], len(expected))
                self.assertEqual((await c.post("/prospect-discovery", json={"query": "  "})).status_code, 422)
