"""Credential-free keyword search across reviewed public profiles."""
import json
import re
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI

from app.evidence import consolidate, words
from app.main import router
from app.models import Prospect
from app.platforms import profile
from app.providers import InvalidQuery
from .verify import CASES

STOP_WORDS = set("a an and any are at based find for from in live living located me of people "
                 "please profiles show some the who with".split())
ALIASES = {
    "formula one": "f1", "formula 1": "f1", "united states": "usa",
    "united kingdom": "uk", "united arab emirates": "uae",
    "district of columbia": "dc", "soccer": "football", "co founding": "founder",
    "fans": "fan", "fanatic": "fan", "lovers": "fan", "lover": "fan", "love": "fan",
    "enthusiasts": "fan", "enthusiast": "fan", "founders": "founder",
    "owners": "owner", "creators": "creator", "startups": "startup",
}
ALIAS_PATTERN = re.compile(r"\b(?:" + "|".join(map(re.escape, ALIASES)) + r")\b")


def terms(value):
    normalized = ALIAS_PATTERN.sub(lambda m: ALIASES[m[0]], words(value))
    return set(normalized.split()) - STOP_WORDS


class ReviewedDirectory:
    def __init__(self):
        self.entries = []
        extra = json.loads(Path(__file__).with_name("profiles.json").read_text())
        for record in [*CASES, *extra]:
            link = profile(record["url"])
            if link is None:
                raise ValueError("Reviewed directory contains an invalid profile URL")
            location = ", ".join(filter(None, [record["city"], record["country"]]))
            text = " ".join([record["summary"], record["name"], record["city"], record["state"],
                             record["country"], *record.get("role_terms", [])])
            prospect = Prospect(name=record["name"], location=location, social_link=[link])
            self.entries.append((terms(text), prospect))

    async def run(self, query):
        requested = terms(query)
        if not requested:
            raise InvalidQuery()
        matches = (p for indexed, p in self.entries if requested <= indexed)
        return consolidate(matches), []


@asynccontextmanager
async def lifespan(app):
    app.state.discovery = ReviewedDirectory()
    yield


app = FastAPI(title="Prospect Discovery · Reviewed Profiles", lifespan=lifespan,
              description="Search a small collection of reviewed public profiles by interest, role, "
                          "and location. Try ‘F1 lovers in India’. An empty list means this collection "
                          "contains no matching profile. Live web search is disabled on this demo.")
app.include_router(router)
