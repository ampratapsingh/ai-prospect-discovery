# AI-powered prospect discovery

Search for public profiles by audience, interest and location. The deployed FastAPI service parses each new query with Claude Haiku 5.5, searches the live web through Anthropic, and validates source evidence before returning matches. [Open the site](https://ai-prospect-discovery-9sxl.onrender.com/) · [Interactive API](https://ai-prospect-discovery-9sxl.onrender.com/docs)

## Run locally

Use Python 3.11 or later. Install the pinned dependencies, copy the environment template, and set ANTHROPIC_API_KEY to a Claude API key with web search enabled.

```sh
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-lock.txt
cp .env.example .env
# Set ANTHROPIC_API_KEY in .env before starting.
uvicorn app.main:app --host 127.0.0.1 --port 4000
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

## Production configuration

Render runs one Python worker on the free plan. Set the Anthropic key in the service environment. The canonical start command is `uvicorn app.main:app --host 0.0.0.0 --port "$PORT"`. The earlier Render entry point aliases that same application. The homepage and Swagger call the same live POST endpoint.

Anthropic hosted search is selected when only the Claude key is configured. The service allows two web searches per request across supported profile domains. It joins provider-issued citation excerpts to URLs returned by the search tool. Generated prose is discarded. Google Custom Search or Brave Search can optionally supply indexed metadata instead. Existing Google customers can set GOOGLE_API_KEY and GOOGLE_CSE_ID; Brave customers can set BRAVE_SEARCH_API_KEY.

Successful responses are cached for 30 minutes. Each worker admits five uncached requests per rolling minute and 40 per rolling day, including failed attempts. Cache hits bypass those limits. Counters reset on process restart, including free-instance cold starts. Configure account-level billing limits for a durable spending ceiling and use shared quota storage before scaling to multiple workers.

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
| 429 | The public service has reached its request allowance. |
| 503 | Intent service unavailable, missing configuration or failure of every search scope. |
| 504 | Overall discovery deadline expired. |

## Assignment verification

On 29 November 2026 the production Anthropic adapter parsed the London startup-founder query with Claude Haiku 5.5. The response identified an individual audience, London as the city and the UK as the country. Anthropic reported 971 input tokens and 169 output tokens for this one request.

The public service returned four indexed LinkedIn profiles for “F1 lovers in India” on 29 November 2026. Live matches can change as the index changes. [Public HTTP verification log](examples/live-verification.jsonl)

All five assignment queries returned HTTP 200 in the live run. New York marketing agency owners returned one profile, London startup founders two, and Ahmedabad cricket enthusiasts one. Washington DC football enthusiasts and Dubai restaurant owners returned empty lists after evidence filtering. The five assignment cases also have reproducible offline fixtures. Only the test harness loads these profiles. Public requests retrieve search evidence from the configured provider.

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

**Default to Claude Haiku 5.5.** One structured intent call feeds a second Messages call with up to two hosted searches. At the published starting token rates, 800 input and 160 output tokens for intent cost about $0.00016. A search call with 15,000 input and 1,000 output tokens would add about $0.002 in token fees. At $10 per 1,000 searches, one or two tool uses add $0.01–$0.02. This yields an illustrative total of $0.012–$0.022 per uncached request. Actual usage depends on search context and account pricing. Allow tens of seconds for live retrieval; the overall server deadline is 95 seconds. [Anthropic web search](https://platform.claude.com/docs/en/agents-and-tools/tool-use/web-search-tool)

Gemini Flash-Lite is a fallback candidate for future evaluation and would require its own adapter. The implementation exposes upstream failures for the caller to handle. Intent caching, short prompts, bounded search depth and deterministic URL, contact and relevance checks limit cost. Before changing models, run a labeled query set, compare field accuracy and prospect precision, then measure p50/p95 latency, token use and search charges. Include ambiguous cities, multilingual terms, namesakes and negative examples.
