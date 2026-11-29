import asyncio
from contextlib import asynccontextmanager
from collections import deque
from pathlib import Path
from time import monotonic

from fastapi.responses import FileResponse

import httpx
from cachetools import TTLCache
from dotenv import load_dotenv
from fastapi import APIRouter, FastAPI, HTTPException, Request, Response

from .evidence import consolidate, extract
from .models import Query, Result
from .platforms import SCOPES
from .providers import InvalidQuery, ProviderError, Providers


class Discovery:
    def __init__(self, providers, scopes=SCOPES):
        self.scopes = tuple(scopes)
        self.attempts = deque()
        self.providers = providers
        self.intents = TTLCache(maxsize=256, ttl=3600)
        self.results = TTLCache(maxsize=128, ttl=1800)
        self.locks = [asyncio.Lock() for _ in range(32)]

    async def run(self, query):
        key = " ".join(query.casefold().split())
        async with self.locks[hash(key) % len(self.locks)]:
            if key in self.results:
                return self.results[key], []
            now = monotonic()
            while self.attempts and self.attempts[0] <= now - 86400:
                self.attempts.popleft()
            if len(self.attempts) >= 40 or (len(self.attempts) >= 5 and self.attempts[-5] > now - 60):
                raise HTTPException(429, "Discovery request limit reached. Try again later.")
            self.attempts.append(now)
            if key not in self.intents:
                self.intents[key] = await self.providers.intent(query)
            intent = self.intents[key]

            async def collect(scope):
                try:
                    async with asyncio.timeout(80 if scope == "Claude Web Search" else 18):
                        return await self.providers.search(scope, intent)
                except (ProviderError, TimeoutError):
                    return None

            batches = await asyncio.gather(*(collect(scope) for scope in self.scopes))
            failed = [scope for scope, batch in zip(self.scopes, batches) if batch is None]
            if len(failed) == len(self.scopes):
                raise ProviderError()
            candidates = (extract(hit, intent) for batch in batches if batch for hit in batch)
            prospects = consolidate(item for item in candidates if item)
            if not failed:
                self.results[key] = prospects
            return prospects, failed


@asynccontextmanager
async def lifespan(app):
    load_dotenv()
    async with httpx.AsyncClient(timeout=httpx.Timeout(7, connect=3)) as client:
        providers = Providers(client)
        search_configured = providers.brave or (providers.google and providers.engine)
        scopes = SCOPES if search_configured else ("Claude Web Search",)
        app.state.discovery = Discovery(providers, scopes) if providers.anthropic_key else None
        yield


app = FastAPI(title="Public Prospect Discovery", version="1.0", lifespan=lifespan)


router = APIRouter()


@router.post("/prospect-discovery", response_model=Result)
async def discover(body: Query, request: Request, response: Response):
    if request.app.state.discovery is None:
        raise HTTPException(503, "Claude credentials are not configured.")
    try:
        async with asyncio.timeout(95):
            prospects, failed = await request.app.state.discovery.run(body.query)
    except InvalidQuery:
        raise HTTPException(422, "Describe an audience or interest to discover.") from None
    except TimeoutError:
        raise HTTPException(504, "Discovery exceeded its time limit.") from None
    except ProviderError:
        raise HTTPException(503, "Discovery unavailable. Check provider configuration and quota.") from None
    if failed:
        response.headers["X-Unavailable-Scopes"] = ", ".join(failed)
    return Result(query=body.query, prospects=prospects, total_prospects=len(prospects))


app.include_router(router)

@app.get("/", include_in_schema=False)
async def home():
    return FileResponse(Path(__file__).with_name("index.html"))
