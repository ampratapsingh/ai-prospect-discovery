from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator

Phrase = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
Terms = Annotated[list[Phrase], Field(min_length=1, max_length=8)]
Platform = Literal["Google", "LinkedIn", "X", "YouTube", "Instagram", "WhatsApp",
                   "Facebook", "Email", "Phone", "Threads"]


class Query(BaseModel):
    model_config = ConfigDict(extra="forbid")
    query: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=400)]

    @field_validator("query")
    @classmethod
    def meaningful(cls, value: str) -> str:
        if not any(c.isalpha() for c in value) or any(ord(c) < 32 for c in value):
            raise ValueError("Enter a natural-language audience description")
        return value


class Intent(BaseModel):
    valid: bool
    audience: Phrase
    interest: Phrase
    target_type: Literal["individual", "business", "either"]
    city: str
    state: str
    country: str
    country_terms: list[Phrase] = Field(max_length=8)
    topic_terms: Terms
    role_terms: Terms
    place_terms: list[Phrase] = Field(max_length=8)


class Link(BaseModel, frozen=True):
    platform: Platform
    link: str


class Prospect(BaseModel):
    name: Phrase
    location: str | None
    social_link: list[Link]


class Result(BaseModel):
    success: Literal[True] = True
    query: str
    total_prospects: int
    prospects: list[Prospect]
