# AI-powered prospect discovery

A FastAPI service that turns a natural-language audience query into public profiles with source-backed links and published contacts. The live path uses Claude Haiku 5.5 for intent and either Brave Search or Google Custom Search for discovery. The credential-free demo searches a small directory of reviewed public profiles using free-text keywords and common aliases. It accepts new queries and returns an empty list when the directory has no match. Try “F1 lovers in India” or “Formula One fans based in Mumbai”. [Public demo](https://ai-prospect-discovery-9sxl.onrender.com/docs)

## Run the local demo

Use Python 3.11 or later. The recorded verification used Python 3.14.2.

```sh
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-lock.txt
uvicorn examples.demo:app --host 127.0.0.1 --port 4000
```

Open [interactive API documentation](http://localhost:4000/docs) or submit a request.

```sh
curl -sS http://localhost:4000/prospect-discovery \
  -H 'Content-Type: application/json' \
  -d '{"query":"Startup founders in London UK"}'
```

The reviewed London example returns the following response.

```json
{
  "success": true,
  "query": "Startup founders in London UK",
  "total_prospects": 1,
  "prospects": [{
    "name": "Harry Bremner",
    "location": "London, UK",
    "social_link": [{
      "platform": "LinkedIn",
      "link": "https://linkedin.com/in/harry-bremner-a00263198"
    }]
  }]
}
```

## Run live discovery

1. Stop the example server if it occupies port 4000. Copy `.env.example` to `.env`.
2. Set `ANTHROPIC_API_KEY` and `BRAVE_SEARCH_API_KEY`. For an eligible Google Programmable Search Engine, supply `GOOGLE_API_KEY` and `GOOGLE_CSE_ID` instead of the Brave key. Configure that engine to cover the desired websites. When both search configurations are present, the service selects Google.
3. Run `uvicorn app.main:app --host 127.0.0.1 --port 4000`. Use the same POST route for arbitrary audience descriptions.
4. On a hosting service, install the locked requirements, configure the secrets in its environment, and start `uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-4000}"`. The documentation is served at `/docs`. Apply an ingress quota appropriate to the provider budget before exposing the paid endpoint.

Google has closed its Custom Search JSON API to new customers. Brave provides the onboarding path for a new account. Use the provider plan and result-storage rights appropriate to the deployment. [Google API availability](https://developers.google.com/custom-search/v1/overview) · [Brave Search API](https://api-dashboard.search.brave.com/app/documentation/web-search/get-started)

## Discovery coverage

| Source or output | Evidence used |
|---|---|
| Google / independent websites | A Google-indexed page with URL-bound Person or Organization metadata can supply the website, equivalent accounts and public contacts. Google search-result URLs are excluded. |
| LinkedIn | Individual and company profile paths, including localized LinkedIn hosts. |
| X | Public account paths on X and Twitter. Status pages are excluded. |
| YouTube | Public handles, channel IDs and legacy creator paths. |
| Instagram | Public account paths. Post and reel paths are excluded. |
| Facebook | Public profile or page slugs and numeric profile.php IDs. |
| Threads | Public handles on threads.com and threads.net. |
| WhatsApp | Explicit wa.me links associated with the subject, carrying a valid international number. |
| Email and phone | Validated published addresses and international numbers returned as mailto and tel links. |

Search uses publicly indexed evidence. The service can return zero results when an account is private, absent from the index, or lacks evidence of the requested audience and place. The returned location reflects the matched public text. Cross-platform coverage and contacts vary by profile. See the [detailed architecture](docs/architecture.md) for decision rules, concurrency, failure isolation and extension points.

| HTTP outcome | Meaning |
|---|---|
| 200 | Complete search, including zero matches. |
| 200 with X-Unavailable-Scopes | One or more scopes failed. The body contains qualifying results from the remaining scopes. |
| 422 | Invalid request or a query without a usable audience. |
| 503 | Intent service unavailable, missing configuration or failure of every search scope. |
| 504 | Overall discovery deadline expired. |

## Assignment verification

On 29 November 2026 the production Anthropic adapter parsed the London startup-founder query with Claude Haiku 5.5. The response identified an individual audience, London as the city and the UK as the country. Anthropic reported 971 input tokens and 169 output tokens for this one request.

All five assignment cases have reproducible offline results. Search adapter protocol tests use simulated Google and Brave responses. End-to-end live discovery, live contact attribution, and cross-platform precision still need verification with a search credential. The hosted demo searches the five assignment profiles plus the public profiles recorded in [the directory supplement](examples/profiles.json). The live application is a separate entry point.

## Verification

```sh
python -m unittest discover -v
python -m examples.verify
python -m examples.verify --base-url http://127.0.0.1:4000
```

The first command runs contract, evidence, identity, cache, provider protocol and failure tests. The second runs reviewed cases through FastAPI in process. The third exercises whichever server is listening over HTTP. To measure provider performance, point it at the live application with credentials. The [verification log](examples/verification.jsonl) contains the reviewed responses. The [case file](examples/cases.json) contains the source URLs, paraphrased evidence and manually specified intent examples. These cases are isolated from the live service.

| Assignment query | Reviewed evidence |
|---|---|
| Football lovers in Washington DC in USA | Washington, DC professional describes a lifelong interest in soccer. [Grace Sherman](https://www.linkedin.com/in/grace-sherman-95b6a3202) |
| Digital marketing agency owners in New York USA | New York profile identifies a digital marketing agency co-founder. Current ownership percentage is unknown. [Simon Jack](https://www.linkedin.com/in/simon-jack-78431b210) |
| Startup founders in London UK | London profile describes co-founding a startup. [Harry Bremner](https://uk.linkedin.com/in/harry-bremner-a00263198) |
| Cricket lovers in Ahmedabad India | Ahmedabad profile explicitly identifies a cricket enthusiast. [Abhishek Paliwal](https://in.linkedin.com/in/abhishek-paliwal-42b6b0286) |
| Restaurant owners in Dubai UAE | Dubai profile describes a restaurant owner and director. [Mitesh Patel](https://ae.linkedin.com/in/patel-mitesh) |

## Model comparison and decision

Rates are standard USD per million text tokens, input / output, consulted on 29 November 2026. The expected task fit and latency judgments below are engineering estimates. These five replay cases do not benchmark any model.

| Provider and model | Input / output | Input context | Structured JSON | Speed and expected accuracy for this task |
|---|---:|---:|---|---|
| Google Gemini 3.1 Flash-Lite | $0.25 / $1.50 | 1,048,576 | Schema-constrained | Low-latency extraction. Good starting point for an audience, role and location schema. Geographic ambiguity still needs evaluation. |
| Anthropic Claude Haiku 5.5 | From $0.10 / $0.50 | 1M | Schema-constrained | Fast small-model alternative for entity extraction and short classifications. Compare place normalization and role synonyms on the same inputs. |
| Google Gemini 3.1 Pro Preview | $2 / $12 for prompts up to 200K | 1,048,576 | Schema-constrained | Reasoning-oriented candidate for difficult intent disambiguation. Expect higher latency and cost. Preview availability can change. |

Pricing, context and schema support come from the providers. [Gemini pricing](https://ai.google.dev/gemini-api/docs/pricing) · [Flash-Lite specifications](https://ai.google.dev/gemini-api/docs/models/gemini-3.1-flash-lite) · [Pro specifications](https://ai.google.dev/gemini-api/docs/models/gemini-3.1-pro-preview) · [Gemini structured outputs](https://ai.google.dev/gemini-api/docs/structured-output) · [Claude model comparison](https://platform.claude.com/docs/en/models/overview) · [Claude structured outputs](https://platform.claude.com/docs/en/build-with-claude/structured-outputs)

**Default to Claude Haiku 5.5.** One short structured call supplies the audience, query terms, synonyms and geography for every platform. A planning estimate of 800 input tokens including schema and 160 billable output tokens at the published starting rates gives **$0.00016 per uncached discovery** for the LLM. Search API charges are additional, with seven initial searches and up to one retry per scope. Claude output is capped at 512 tokens and the service makes one attempt per intent lookup. Account pricing and output length affect the bill. Allow an estimated 1–4 seconds for ordinary intent extraction and roughly 4–15 seconds for a full successful lookup, depending on the index, queue and quota. These figures have not been measured against live providers.

Gemini Flash-Lite is a fallback candidate for future evaluation and would require its own adapter. The implementation exposes upstream failures for the caller to handle. Intent caching, short prompts, bounded search depth and deterministic URL, contact and relevance checks limit cost. Before changing models, run a labeled query set, compare field accuracy and prospect precision, then measure p50/p95 latency, token use and search charges. Include ambiguous cities, multilingual terms, namesakes and negative examples.
