# Discovery architecture

The service answers a bounded discovery question using a single POST. Its unit of evidence is an indexed profile result with a source URL, title, description and optional publisher-declared entity metadata. Model output describes the search intent. Only evidence records can contribute names, account URLs or contacts.

```mermaid
flowchart TD
    A[POST /prospect-discovery] --> B[Validate query and check result cache]
    B --> C[Check intent cache or call Claude Haiku 5.5]
    C --> D[Validate intent and select search provider]
    D --> E[Claude hosted search / optional Google or Brave index]
    E --> F[Normalize hits and validate account routes]
    F --> G[Bind entity metadata to its source URL]
    G --> H[Filter by topic, role, place and country]
    H --> I[Validate published contact fields]
    I --> J[Consolidate on identity evidence]
    J --> K[Validate and return JSON]
```

## Request lifecycle

| Stage | Contract and decision |
|---|---|
| Ingress | A Pydantic request permits one query of 3–400 characters. It trims outer whitespace and rejects control characters and punctuation-only requests. FastAPI handles malformed bodies. |
| Intent | Claude Haiku 5.5 receives the user text and a schema. The schema separates target type, audience, interest, city, state, country, and interchangeable search terms. The adapter validates the JSON and handles model refusal, missing content and irrelevant requests. |
| Search | With an optional index configured, the audience and geographic terms feed an unrestricted query and six domain-restricted queries. The adapter retrieves up to ten hits per scope and normalizes them into the same Hit type. An unrestricted result can also identify a social account. |
| Identity | Registered host and path rules recognize account pages and canonicalize equivalent domains. For an independent website, Google must supply a Person or Organization whose URL matches the result itself. Multiple bound entities make attribution ambiguous and the page is skipped. |
| Relevance | Topic and role evidence must each match a whole phrase after Unicode and punctuation normalization. A requested place also requires a place alias and country evidence when supplied. LinkedIn route type and structured entity type can rule out an incompatible audience. The account name is removed before scoring evidence. |
| Contacts | Publisher-declared fields are accepted only on a bound entity. Social result snippets can also contribute a contact after an explicit first-person label. Phone and WhatsApp numbers require international numbering-plan validation. Email validation checks syntax. No contact verification messages are sent. |
| Consolidation | Candidates with an equivalent name and a shared canonical account or website are grouped. A validated sameAs assertion can supply the shared link. Name alone, a shared phone line or a common email never joins records. Sorting makes output stable. |
| Egress | Prospect and link models define the output. Count is computed from the final groups. A successful empty search returns an empty array. An incomplete search adds a response header listing unavailable scopes. |

## Provider and platform boundaries

The live server contacts fixed provider endpoints. It does not visit URLs returned by search, fetch untrusted HTML, log into social networks or follow redirects to validate accounts. Indexed URLs can be stale. A profile link means the index supplied an account-shaped URL, or a bound entity published it as an equivalent profile. The code retains the result URL during extraction. No permanent dossier or crawl history is maintained.

The hosted search path performs one Messages request with up to two search tool uses across supported social domains. Each returned URL and title comes from a tool result. The extractor uses source citation excerpts associated with that URL. A provider error is reported if no search completed.

The general web scope can return independent sites when Google provides URL-bound entity metadata. Brave supplies titles, descriptions and URLs, so its unrestricted query can discover supported social accounts but the adapter skips independent sites without entity metadata. Both providers depend on what the public index can see. WhatsApp and Email are enrichment outputs associated with a discovered subject. Phone uses the additional platform label Phone with a tel URI.

## Capacity and failure behavior

A worker shares an HTTPX connection pool and allows three outbound requests at once. Brave requests start at least one second apart. HTTP requests have a three-second connect timeout and a seven-second operation timeout. A search request with a 429 or transient gateway response gets one retry when its requested delay fits the two-second retry budget. A longer or nonnumeric Retry-After ends that branch. Each search scope has an 18-second deadline including queue time. The hosted-search branch allows 80 seconds. The full request has a 95-second deadline.

The in-memory intent cache holds 256 keys for one hour. The result cache holds 128 complete sets for thirty minutes. Query case and repeated whitespace do not cause duplicate lookups. A bounded set of locks coalesces simultaneous equivalent requests, including cache misses. Unrelated requests whose hashes land in the same bucket can briefly queue. Partial and failed discoveries are retried on the next request. Caches and pacing are per worker. For a multi-worker deployment, shared quota control belongs at the gateway or in a shared store.

## Precision limits and extension points

Snippet wording can describe a former job, a customer, or a trip. A city match expresses an indexed association, with no assurance of current residence. An ambiguous term such as football can cover soccer or American football. A founder match provides evidence of founding, with no assurance of current equity ownership. Strict evidence requirements miss accounts when geography, role, or ownership is implicit. Shared names with no published cross-link can remain separate. An incidental phrase can still yield a false positive.

Add a search provider in app/providers.py by converting its documented results into Hit records. Add a social host through app/platforms.py with its search scope, URL grammar and canonicalization, then exercise accepted accounts and rejected content routes. Add new identity signals only with a negative test for namesakes. For richer or multilingual relevance, benchmark examples labeled by human reviewers before changing the matching rules.
