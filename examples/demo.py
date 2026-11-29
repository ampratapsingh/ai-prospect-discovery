"""Local, credential-free HTTP demo over the five documented evidence cases."""
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.main import Discovery, router
from app.providers import InvalidQuery
from .verify import CASES, ReviewedExamples


class ExampleProvider(ReviewedExamples):
    async def intent(self, query):
        for case in CASES:
            if query.casefold() == case["query"].casefold():
                return await super().intent(case["query"])
        raise InvalidQuery()


@asynccontextmanager
async def lifespan(app):
    app.state.discovery = Discovery(ExampleProvider())
    yield


app = FastAPI(title="Prospect Discovery · Reviewed Examples", lifespan=lifespan,
              description="Offline demonstration. Submit one of the five example queries from the README.")
app.include_router(router)
