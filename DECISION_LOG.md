# Decision Log — Monday.com BI Agent

## Key Assumptions

1. **Data remains in Monday.com**: The agent queries Monday.com boards live via GraphQL API. No CSV data is hardcoded — the CSVs are only used for initial board setup.

2. **Column naming flexibility**: Monday.com column titles may differ slightly from CSV headers after import. The data processor uses fuzzy column name mapping to handle variations (e.g., "Deal Status" vs "deal_status" vs "Status").

3. **Currency is Indian Rupees (INR)**: All monetary values are formatted in the Indian number system (Lakhs/Crores) based on the data patterns and company context (Skylark Drones, India-based).

4. **"Energy sector" ≈ Renewables**: When founders ask about "energy sector," the agent maps this to the "Renewables" sector label found in the data, as this is the closest semantic match.

5. **Deal values are masked but proportional**: The CSV states values are "masked," so absolute figures are treated as representative for relative analysis (ratios, rankings, distributions).

6. **Empty rows are noise**: Both CSVs contain trailing empty rows and header rows with commas — these are filtered out during processing.

## Trade-offs Chosen

| Decision | Alternative Considered | Why This Choice |
|----------|----------------------|-----------------|
| **FastAPI + Groq LLaMA (Python)** | Node.js, LangChain, or MCP-based approach | FastAPI provides async performance, excellent data processing, and straightforward deployment. Groq direct API gives full control over prompting with ultra-fast inference and free tier access. |
| **API-based integration** (not MCP) | Monday.com MCP server | Direct GraphQL API is more mature, better documented, gives fine-grained pagination/caching control, and avoids MCP setup complexity for the evaluator. |
| **In-memory caching** | Redis, SQLite | Simplifies deployment to a single service. TTL-based cache (5 min default) balances freshness with API rate limits. Production would use Redis. |
| **Full data context to LLM** | RAG / embedding-based retrieval | With ~350 deals + ~180 work orders, the full summarized context fits within GPT-4o's context window. RAG adds complexity without benefit at this data scale. |
| **Server-rendered frontend** | React SPA, Next.js | Vanilla HTML/CSS/JS served by FastAPI eliminates build steps, reduces deployment complexity, and makes the prototype instantly testable. |
| **Conversation memory (in-process)** | Database-backed sessions | Adequate for a prototype. Last 5 exchanges are retained per session for follow-up questions. |

## What I'd Do Differently With More Time

1. **Persistent caching with Redis** — Replace in-memory cache with Redis for multi-instance deployments and cache survival across restarts.

2. **Streaming responses** — Use Server-Sent Events (SSE) to stream AI responses token-by-token for better UX on longer answers.

3. **User authentication** — Add OAuth or API key auth to restrict access and enable per-user conversation history.

4. **Historical trend analysis** — Store snapshots of board data over time to enable "how has our pipeline changed this quarter?" type queries.

5. **Automated scheduled reports** — Cron-based weekly/monthly report generation sent via email or Slack.

6. **Better error recovery** — Implement circuit breaker pattern for Monday.com API, with graceful fallback to last-known-good cached data.

7. **Testing** — Add comprehensive unit tests for data processing, integration tests for Monday.com API, and end-to-end tests.

8. **Observability** — Structured logging with correlation IDs, OpenTelemetry tracing, and Prometheus metrics.

## How I Interpreted "Leadership Updates"

**Interpretation**: Leadership updates are structured, executive-ready reports that a founder or executive can use directly in board meetings, investor updates, or weekly standup reviews — without any additional data wrangling.

**Implementation**: The `/api/report` endpoint generates a comprehensive Markdown report with:

- **Executive Summary** — AI-generated 3-4 sentence overview of business health
- **Pipeline Overview** — Deal counts, values, win rate, closing-this-quarter forecast
- **Revenue & Collections** — Billed, collected, receivable, billing rate metrics
- **Sector Performance** — Cross-board sector analysis (deals + work orders)
- **Operational Status** — Work order completion rates and status
- **Risks & Concerns** — Automatically identified business risks (overdue deals, low collection rates, AR priority accounts, pipeline inflation from low-probability deals)
- **Recommendations** — Data-driven actionable suggestions
- **Data Quality Notes** — Transparent about what data is missing or incomplete

The report is downloadable as Markdown (can be pasted into Notion, Slack, or converted to PDF) and copyable to clipboard. The format is designed to be scannable — executives should be able to grasp the key takeaways in 30 seconds.
