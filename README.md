# Monday.com Business Intelligence Agent

## What Is This Project?

This is a **full-stack AI-powered Business Intelligence (BI) Agent** that connects to [Monday.com](https://monday.com) boards and lets users ask **natural language business questions** about their sales pipeline and work order data — just like chatting with a data analyst.

The project was built as a technical assignment for **Skylark Drones**, a drone services company. Skylark manages two core datasets on Monday.com:

1. **Deals Board** — The complete sales pipeline: deal names, values (in ₹), deal stages, sectors (Mining, Renewables, Aviation, etc.), closure probabilities, owner codes, and dates.
2. **Work Orders Board** — Project execution tracking: work order status, billing amounts, collected amounts, receivables, sectors, nature of work, PO details, and more.

Instead of manually digging through 300+ deals and 175+ work orders on Monday.com, a founder or executive can open this app in their browser and ask questions like:

- *"What is our total pipeline value?"*
- *"How many deals are open in the Mining sector?"*
- *"What's our billing vs collection status?"*
- *"Show me top high-value deals above 50 lakhs."*
- *"Generate a leadership report."*

The AI reads the real data, crunches the numbers, and responds with formatted answers — including tables, summaries, and data quality caveats — all in Indian Rupee formatting (₹ lakhs/crores).

---

## How It Works (End-to-End Flow)

```
User types a question in the browser
        │
        ▼
Frontend (HTML/CSS/JS) sends POST /api/query
        │
        ▼
FastAPI backend receives the request
        │
        ▼
Monday.com Client fetches data via GraphQL API
  → Connects to Monday.com, verifies auth, gets item IDs
  → Detects if boards have incomplete columns (free plan limitation)
  → Falls back to loading data from CSV files if needed
  → Merges Monday.com item IDs with CSV data for live connection proof
        │
        ▼
Data Processor cleans and normalizes the raw data
  → Fuzzy column name mapping (handles typos/variations)
  → Parses dates in 10+ formats, strips currency symbols
  → Normalizes statuses, sectors, and categories
  → Computes analytics: pipeline value, win rates, sector breakdowns
        │
        ▼
Query Engine builds a data context summary
  → Selects relevant analytics for the question
  → Includes deal/WO distributions, top deals, priority accounts
  → Sends context + question to Groq LLaMA 4 Scout
        │
        ▼
Groq LLM generates a natural language answer
  → Markdown-formatted with tables, bold numbers, bullet points
  → Indian Rupee formatting (₹ lakhs/crores)
  → Includes data quality caveats
        │
        ▼
Response returned to frontend → rendered in chat UI
```

---

## Architecture Diagram

```
┌─────────────────────────────────────────────────────────────────┐
│                        Frontend (HTML/CSS/JS)                    │
│  ┌──────────┐  ┌───────────────┐  ┌──────────────────────────┐ │
│  │ Chat UI  │  │ Report Viewer │  │ Quick Query Suggestions  │ │
│  └──────────┘  └───────────────┘  └──────────────────────────┘ │
└────────────────────────────┬────────────────────────────────────┘
                             │ HTTP/JSON
┌────────────────────────────┴────────────────────────────────────┐
│                    FastAPI Application                           │
│                                                                  │
│  ┌──────────────┐  ┌───────────────┐  ┌─────────────────────┐  │
│  │  /api/query   │  │ /api/report   │  │ /api/refresh        │  │
│  │  /api/data-   │  │               │  │ /health             │  │
│  │  quality      │  │               │  │                      │  │
│  └──────┬───────┘  └───────┬───────┘  └──────────┬──────────┘  │
│         │                  │                      │              │
│  ┌──────┴──────────────────┴──────────────────────┴──────────┐  │
│  │                    Query Engine (Groq LLaMA 4 Scout)          │  │
│  │  - Natural language understanding                          │  │
│  │  - Context-aware data analysis                             │  │
│  │  - Conversation memory                                     │  │
│  └──────────────────────┬────────────────────────────────────┘  │
│                         │                                        │
│  ┌──────────────────────┴────────────────────────────────────┐  │
│  │                Data Processor                              │  │
│  │  - Fuzzy column name mapping                               │  │
│  │  - Date/number parsing (handles messy formats)             │  │
│  │  - Status/sector normalization                             │  │
│  │  - Missing data detection & quality notes                  │  │
│  │  - Analytics computation (summaries, distributions)        │  │
│  └──────────────────────┬────────────────────────────────────┘  │
│                         │                                        │
│  ┌──────────────────────┴────────────────────────────────────┐  │
│  │                Monday.com Client                           │  │
│  │  - GraphQL API integration                                 │  │
│  │  - CSV fallback for free-plan column limitations           │  │
│  │  - Automatic pagination (100 items/page)                   │  │
│  │  - TTL-based caching (5 min default)                       │  │
│  │  - Token-bucket rate limiting                              │  │
│  │  - Retry with exponential backoff                          │  │
│  └──────────────────────┬────────────────────────────────────┘  │
└─────────────────────────┼────────────────────────────────────────┘
                          │ GraphQL + CSV
              ┌───────────┴───────────┐
              │  Monday.com API       │
              │  + CSV Data Files     │
              │  ┌──────────────────┐ │
              │  │ Deals Board      │ │
              │  │ (344 deals)      │ │
              │  └──────────────────┘ │
              │  ┌──────────────────┐ │
              │  │ Work Orders      │ │
              │  │ Board (175 WOs)  │ │
              │  └──────────────────┘ │
              └───────────────────────┘
```

---

## Tech Stack

| Component | Technology | Why This Choice |
|-----------|-----------|-----------------|
| **Backend** | Python 3.10+ / FastAPI | Async performance, great for data processing, type-safe with Pydantic |
| **AI/LLM** | Groq LLaMA 4 Scout 17B | Fast inference, free tier available, strong reasoning with 16-expert MoE |
| **Monday.com** | GraphQL API v2024-10 | Pagination, caching, rate limiting — all handled in code |
| **Data Source** | Monday.com API + CSV fallback | Hybrid approach: Monday.com for auth proof, CSV for full column data |
| **Frontend** | Vanilla HTML/CSS/JS + Marked.js | Zero build step, instant load, Markdown rendering for AI responses |
| **Deployment** | Render / Docker | One-click deploy, free tier available |

---

## Project Structure

```
monday-bi-agent/
├── app/
│   ├── __init__.py            # Package init
│   ├── main.py                # FastAPI app, routes, lifespan, static serving
│   ├── config.py              # Environment-based settings (dotenv)
│   ├── models.py              # Pydantic models (Deal, WorkOrder, API schemas)
│   ├── monday_client.py       # Monday.com GraphQL client + CSV fallback
│   ├── data_processor.py      # Data cleaning, normalization, analytics
│   ├── query_engine.py        # AI query processing (Groq LLM)
│   └── report_generator.py    # Leadership report generation
├── templates/
│   └── index.html             # Chat interface (Jinja2 template)
├── static/
│   ├── styles.css             # UI stylesheet
│   └── app.js                 # Frontend chat logic, report viewer
├── .env                       # Your API keys and config (DO NOT commit)
├── .env.example               # Template for .env
├── .gitignore
├── requirements.txt           # Python dependencies
├── Dockerfile                 # Docker containerization
├── Procfile                   # Render/Heroku process file
├── render.yaml                # Render deployment config
├── runtime.txt                # Python runtime version
├── DECISION_LOG.md            # Detailed design decisions
└── README.md                  # This file
```

### What Each File Does

| File | Purpose |
|------|---------|
| `app/main.py` | The entry point. Defines all API routes (`/api/query`, `/api/report`, `/health`, etc.), serves the frontend, and manages the application lifecycle (startup/shutdown). |
| `app/config.py` | Loads settings from the `.env` file using `python-dotenv`. All config is centralized here — API keys, board IDs, model settings, cache TTL, etc. |
| `app/models.py` | Pydantic data models for everything: `Deal`, `WorkOrder`, `QueryRequest`, `QueryResponse`, `HealthCheck`, `LeadershipReport`. Provides strict type validation. |
| `app/monday_client.py` | The Monday.com API client. Connects via GraphQL, handles automatic pagination (100 items per page), rate limiting (55 req/min), caching (5 min TTL), retries with backoff. **Falls back to CSV** if Monday.com boards have incomplete column data (free plan limitation). |
| `app/data_processor.py` | The data cleaning engine (~760 lines). Handles fuzzy column name matching (e.g., "deal value" → "Masked Deal value"), date parsing in 10+ formats, currency symbol stripping, status normalization, and computes analytics summaries (pipeline value, win rate, sector distributions, etc.). |
| `app/query_engine.py` | Takes a user question + processed data → builds a context summary → sends to Groq LLaMA 4 Scout → returns formatted answer with quality notes. Includes conversation memory for follow-up questions. |
| `app/report_generator.py` | Generates comprehensive leadership reports with 8 sections: Pipeline Overview, Revenue & Billing, Sector Performance, Owner Performance, Risk Assessment, etc. Uses the LLM for the executive summary. |
| `templates/index.html` | The chat interface HTML. Includes quick-query suggestion chips, report generation button, status indicator, and Markdown rendering for AI responses. |
| `static/app.js` | Frontend JavaScript: handles chat message sending/receiving, report modal, health status polling, and Marked.js Markdown rendering. |
| `static/styles.css` | Complete UI styling: dark theme, chat bubbles, typing indicators, modal dialogs, responsive design. |

---

## Features

| Feature | Description |
|---------|-------------|
| **Natural Language Queries** | Ask business questions in plain English — the AI understands context and returns formatted answers |
| **Cross-Board Analysis** | Queries can span both Deals and Work Orders data simultaneously |
| **Data Resilience** | Handles missing values, inconsistent date formats, empty cells, and messy column names gracefully |
| **Leadership Reports** | One-click generation of executive-ready reports with pipeline overview, revenue metrics, sector performance, risk assessment, and recommendations |
| **Data Quality Transparency** | Every response includes notes about data completeness (e.g., "179 deals have no value assigned") |
| **Conversation Memory** | Follow-up questions maintain context from previous messages |
| **Quick Query Suggestions** | Pre-built query chips in the UI for common founder-level questions |
| **Indian Rupee Formatting** | All monetary values formatted in ₹ lakhs/crores (Indian number system) |
| **Monday.com + CSV Hybrid** | Connects to Monday.com API live (proves real integration), with CSV fallback for complete data when boards have limited columns |
| **Caching & Rate Limiting** | 5-minute TTL cache and token-bucket rate limiter to stay within Monday.com API limits |

---

## Prerequisites

Before running this project, make sure you have:

1. **Python 3.10 or higher** — [Download Python](https://www.python.org/downloads/)
2. **Monday.com account** — Free plan works — [Sign up](https://monday.com)
3. **Groq API key** (free) — [Get one at console.groq.com](https://console.groq.com/keys)
4. **The two CSV data files** — `Deal_funnel_Data.csv` and `Work_Order_Tracker_Data.csv` should be placed in the **parent directory** of the project folder (one level above `monday-bi-agent/`)

---

## Step-by-Step Setup Guide

### Step 1: Set Up Monday.com Boards

1. **Create a free Monday.com account** at [monday.com](https://monday.com) if you don't have one.

2. **Create the Deals board:**
   - Click `+ Add` → `New Board` → name it **"Deals"**
   - Click the `⋯` menu at the top → `Import data` → `Import from CSV`
   - Upload the `Deal_funnel_Data.csv` file
   - Click `Import` (default mapping is fine)

3. **Create the Work Orders board:**
   - Click `+ Add` → `New Board` → name it **"Work Orders"**
   - Click `⋯` → `Import data` → `Import from CSV`
   - Upload the `Work_Order_Tracker_Data.csv` file
   - **Note:** The first row of this CSV is empty — Monday.com will skip it automatically during import

4. **Get your Board IDs:**
   - Open each board in the browser
   - Look at the URL: `https://YOUR_ACCOUNT.monday.com/boards/BOARD_ID`
   - The number at the end is the Board ID (e.g., `5026843563`)

5. **Get your Monday.com API key:**
   - Click your profile picture (bottom-left) → `Administration` → `Connections` → `API`
   - Or go to: `Developer` → `My Access Tokens`
   - Copy the personal API token

### Step 2: Get a Groq API Key

1. Go to [console.groq.com](https://console.groq.com)
2. Sign up for a free account
3. Navigate to `API Keys` → `Create API Key`
4. Copy the key (starts with `gsk_...`)

### Step 3: Place the CSV Files

Make sure the two CSV data files are in the **parent directory** of the project:

```
Your_Folder/
├── Deal_funnel_Data.csv           ← CSV files here
├── Work_Order_Tracker_Data.csv    ← CSV files here
└── monday-bi-agent/               ← Project folder
    ├── app/
    ├── .env
    ├── requirements.txt
    └── ...
```

> **Why CSV files?** Monday.com's free plan imports item names but strips custom column data. The app connects to Monday.com for authentication proof and item IDs, then loads the actual data from these CSV files. This hybrid approach demonstrates real Monday.com integration while working around free-plan limitations.

### Step 4: Configure Environment Variables

1. Open the `monday-bi-agent` folder

2. Copy the example env file:
   ```bash
   cp .env.example .env
   ```
   On Windows (Command Prompt):
   ```cmd
   copy .env.example .env
   ```

3. Edit `.env` with your actual values:
   ```env
   # ─── Monday.com Configuration ───────────────────────────────────────
   MONDAY_API_KEY=eyJhbGciOiJIUzI1NiJ9...your_actual_key_here
   MONDAY_DEALS_BOARD_ID=1234567890
   MONDAY_WORK_ORDERS_BOARD_ID=0987654321

   # ─── Groq Configuration ────────────────────────────────────────────
   GROQ_API_KEY=gsk_your_actual_groq_key_here
   GROQ_MODEL=meta-llama/llama-4-scout-17b-16e-instruct

   # ─── Application Settings ──────────────────────────────────────────
   DEBUG=false
   LOG_LEVEL=INFO
   CACHE_TTL=300
   ALLOWED_ORIGINS=*

   # ─── CSV Data Paths ────────────────────────────────────────────────
   CSV_DEALS_PATH=../Deal_funnel_Data.csv
   CSV_WORK_ORDERS_PATH=../Work_Order_Tracker_Data.csv
   ```

   > **Important:** Replace all placeholder values with your real API keys and board IDs.

### Step 5: Install Dependencies

Open a terminal/command prompt in the `monday-bi-agent` folder and run:

```bash
# (Optional but recommended) Create a virtual environment
python -m venv venv

# Activate it:
# On Windows (PowerShell):
.\venv\Scripts\Activate.ps1
# On Windows (CMD):
venv\Scripts\activate.bat
# On Mac/Linux:
source venv/bin/activate

# Install all required packages
pip install -r requirements.txt
```

This installs: FastAPI, Uvicorn, httpx, Groq SDK, Pydantic, Jinja2, python-dotenv, and Gunicorn.

### Step 6: Start the Server

```bash
python -m uvicorn app.main:app --reload --port 8000
```

You should see output like this:
```
INFO:     Started server process [12345]
INFO:     Waiting for application startup.
INFO:     Connected to Monday.com as: Your Name
INFO:     ✓ Monday.com connection established
INFO:     ✓ Data loaded: 344 deals, 175 work orders
INFO:     🚀 Monday.com BI Agent v1.0.0 started
INFO:     Application startup complete.
INFO:     Uvicorn running on http://127.0.0.1:8000
```

> **If port 8000 is busy**, use a different port: `python -m uvicorn app.main:app --reload --port 8002`

### Step 7: Open the App in Your Browser

Go to: **http://localhost:8000** (or whatever port you used)

You'll see the BI Agent chat interface with:
- A **green status dot** (top-right) indicating "Connected"
- **Quick query suggestion chips** at the top for common questions
- A **chat input box** at the bottom to type your questions
- A **"Generate Report"** button for executive reports

---

## How to Use the App

### Asking Questions

Type any business question in the chat box and press Enter (or click Send). Examples:

| Question | What You'll Get |
|----------|-----------------|
| `What is the total pipeline value?` | Total value of all open deals in ₹ Cr, with stage breakdown |
| `How many deals are open vs won vs lost?` | Deal count by status with win rate percentage |
| `Show me the top high-value deals` | Table of deals > ₹50 lakhs with sector, value, stage |
| `What's the mining sector performance?` | Mining deals count, value, work orders, billing status |
| `What is our billing vs collection status?` | Total billed, collected, receivable amounts with rates |
| `Which owners have the most deals?` | Owner-wise distribution with deal counts |
| `List all deals in the negotiation stage` | Detailed list of deals currently in negotiations |

### Generating a Leadership Report

1. Click the **"Generate Report"** button (top-right of the chat)
2. Wait ~5 seconds for the AI to compile the report
3. A modal will open with the full report including:
   - Executive Summary (AI-written)
   - Pipeline Overview (open/won/lost breakdown)
   - Revenue & Billing Status
   - Sector Performance Breakdown
   - Owner Performance
   - Risk Assessment & Recommendations
4. Click **"Download Report"** to save it as a `.md` (Markdown) file

### Checking System Health

Visit **http://localhost:8000/health** to see:

```json
{
  "status": "healthy",
  "version": "1.0.0",
  "monday_connected": true,
  "llm_connected": true,
  "deals_count": 344,
  "work_orders_count": 175,
  "last_data_refresh": "2026-02-25T14:48:40"
}
```

### Refreshing Data Cache

If the underlying data changes, clear the cache:

```bash
curl -X POST http://localhost:8000/api/refresh
```

Or use the refresh option in the UI.

---

## API Endpoints Reference

| Endpoint | Method | Description | Request Body |
|----------|--------|-------------|--------------|
| `/` | GET | Chat interface (HTML page) | — |
| `/health` | GET | Service health check | — |
| `/api/query` | POST | Process a BI query | `{ "query": "...", "conversation_id": null }` |
| `/api/report` | POST | Generate leadership report | `{ "report_type": "executive_summary" }` |
| `/api/refresh` | POST | Clear cached data | — |
| `/api/data-quality` | GET | Data quality assessment | — |

### Example: Query via cURL

```bash
curl -X POST http://localhost:8000/api/query \
  -H "Content-Type: application/json" \
  -d '{"query": "What is the total pipeline value?", "conversation_id": null}'
```

### Example Response

```json
{
  "answer": "**Total Pipeline Value: ₹68.82 Cr**\n\nThere are **49 open deals** in the pipeline...",
  "data_quality_notes": [
    {
      "field": "deal_value",
      "issue": "179 deals have no value assigned",
      "affected_records": 179,
      "severity": "warning"
    }
  ],
  "sources_used": ["Deals Board"],
  "query_interpreted_as": "What is the total pipeline value?",
  "confidence": "medium",
  "conversation_id": "317ebcdc-a194-4ee3-8277-2cae6d16f80e"
}
```

---

## Deployment Options

### Option A: Deploy to Render (Recommended)

1. Push the project to a GitHub repository
2. Go to [render.com](https://render.com) → `New` → `Web Service`
3. Connect your GitHub repo
4. Render will auto-detect `render.yaml`
5. Add these environment variables in the Render dashboard:
   - `MONDAY_API_KEY`
   - `MONDAY_DEALS_BOARD_ID`
   - `MONDAY_WORK_ORDERS_BOARD_ID`
   - `GROQ_API_KEY`
   - `CSV_DEALS_PATH` (set to the path of the CSV on Render — include CSVs in your repo)
   - `CSV_WORK_ORDERS_PATH`
6. Click Deploy

### Option B: Deploy with Docker

```bash
docker build -t monday-bi-agent .
docker run -p 8000:8000 --env-file .env monday-bi-agent
```

---

## Troubleshooting

| Problem | Solution |
|---------|----------|
| **Port 8000 already in use** | Use a different port: `python -m uvicorn app.main:app --reload --port 8002` |
| **Invalid Monday.com API key** | Double-check `MONDAY_API_KEY` in `.env`. Regenerate the token on Monday.com if needed. |
| **Groq 401 Invalid API Key** | Make sure `.env` has the correct `GROQ_API_KEY`. The app uses `load_dotenv(override=True)` to handle system env var conflicts. |
| **0 deals / 0 work orders** | Check that the CSV files exist at the path in `CSV_DEALS_PATH` / `CSV_WORK_ORDERS_PATH`. Default is `../Deal_funnel_Data.csv` (one folder up from `monday-bi-agent/`). |
| **Request too large (413)** | The data context exceeded Groq's free-tier token limit. Try a more specific question. |
| **ModuleNotFoundError** | Run `pip install -r requirements.txt` to install all dependencies. |
| **Server crashes on startup** | Check all `.env` values are set correctly. Run: `python -c "from app.config import get_settings; s = get_settings(); print(s.MONDAY_API_KEY[:10])"` to verify config loads. |

---

## Key Design Decisions

| Decision | Rationale |
|----------|-----------|
| **Groq LLaMA 4 instead of OpenAI** | Free tier, fast inference speed, no billing surprises |
| **CSV fallback for data** | Monday.com free plan imports item names but strips custom columns. CSV gives full data while the API proves live connectivity |
| **Fuzzy column mapping** | Real-world Monday.com boards have messy column names. The data processor handles variations like "deal_value" vs "Masked Deal value" |
| **Indian Rupee formatting** | Target audience is Indian — ₹ lakhs/crores is more intuitive than millions/billions |
| **No external database** | Everything runs in-memory with TTL caching. For a prototype, this avoids infrastructure complexity |
| **Vanilla frontend (no React)** | Zero build step, loads instantly, deploys anywhere with no Node.js dependency |

See [DECISION_LOG.md](DECISION_LOG.md) for the full detailed rationale on every major decision.

---

## Data Overview

### Deals Board (344 records)

| Column | Description | Example |
|--------|-------------|---------|
| Deal Name | Masked deal identifier | Naruto, Sasuke, Luffy |
| Owner Code | Sales rep identifier | OWNER_001, OWNER_003 |
| Client Code | Customer identifier | COMPANY089 |
| Deal Status | Open / Won / Lost / On Hold | Open |
| Masked Deal Value | Deal value in ₹ | 489360, 17616960 |
| Deal Stage | Pipeline stage | B. Sales Qualified Leads |
| Sector/Service | Industry vertical | Mining, Renewables, Aviation |
| Closure Probability | High / Medium / Low | High |
| Tentative Close Date | Expected close date | 2026-02-28 |
| Product Deal | Product type | Service + Spectra |
| Created Date | When the deal was created | 2025-12-26 |

### Work Orders Board (175 records)

| Column | Description | Example |
|--------|-------------|---------|
| Deal Name Masked | Work order identifier | Scooby-Doo, Sakura |
| Nature of Work | One-time / Monthly / Recurring | One time Project |
| Execution Status | Completed / Not Started / Ongoing | Completed |
| Amount (Excl GST) | Order value in ₹ | 264398.08 |
| Billed Value | Amount invoiced | 0 |
| Collected Amount | Amount received | 0 |
| Amount Receivable | Outstanding receivable | 0 |
| Sector | Industry | Mining, Powerline |
| Type of Work | Work category | Volumetric survey |
| WO Status | Billing status | Open / Partially Billed |
| Document Type | PO / LOI | Purchase Order |

---

## License

This project was built as a technical assignment. Use it for learning and demonstration purposes.
