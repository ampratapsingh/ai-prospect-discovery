"""Exercise the HTTP contract with reviewed evidence, or an already running live API."""
import argparse
import asyncio
import json
from pathlib import Path

import httpx

from app.main import Discovery, app
from app.models import Intent, Result
from app.providers import Hit

CASES = json.loads(Path(__file__).with_name("cases.json").read_text())


class ReviewedExamples:
    async def intent(self, query):
        case = next(c for c in CASES if c["query"] == query)
        return Intent(valid=True, target_type="individual", **case)

    async def search(self, scope, intent):
        if scope != "LinkedIn":
            return []
        # Return the same corpus on every query so relevance must select the result.
        return [Hit(c["url"], c["name"], c["summary"], []) for c in CASES]


async def verify(base_url):
    transport = None
    if not base_url:
        app.state.discovery = Discovery(ReviewedExamples())
        transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url=base_url or "http://replay", timeout=105) as client:
        for case in CASES:
            response = await client.post("/prospect-discovery", json={"query": case["query"]})
            response.raise_for_status()
            result = Result.model_validate(response.json())
            if not base_url:
                assert [p.name for p in result.prospects] == [case["name"]]
            print(json.dumps({"mode": "HTTP endpoint" if base_url else "reviewed example",
                              "status": response.status_code, "data": result.model_dump()}, ensure_ascii=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", help="Use an already running API for live verification")
    asyncio.run(verify(parser.parse_args().base_url))
