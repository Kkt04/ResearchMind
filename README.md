# ResearchMind — Living Literature Review Agent

An independently engineered, source-grounded AI research workspace that ingests academic papers, organizes entities and cross-paper relationships in a **Cognee** knowledge graph alongside **MongoDB** document/chunk persistence, and synthesizes citation-backed answers and structured literature reviews via real-time **Server-Sent Events (SSE)** streaming.

---

## 1. Project Overview & Problem Statement

Researchers working across dozens of PDFs and preprints struggle with three recurring bottlenecks:
1. **Ephemeral context**: Standard chat interfaces forget papers between sessions and treat each query in isolation.
2. **Unverifiable LLM answers**: Generic RAG wrappers often fabricate citations or blend claims across papers without page-level traceability.
3. **Blocking ingestion pipelines**: Parsing multi-page PDFs, extracting structured metadata, and building graph indices synchronously freezes API requests.

**ResearchMind** solves these problems by combining:
- **MongoDB** as the primary operational store for paper metadata, page-indexed text chunks, asynchronous ingestion jobs, conversation threads, and saved literature reviews.
- **Cognee** as a dedicated semantic knowledge graph and vector memory layer (`add` + `cognify` + `search` + feedback updates).
- **A 3-stage grounded synthesis pipeline** that separates retrieval, evidence sufficiency verification, and LLM generation—attaching clickable, page-level citations and explicitly abstaining when the library lacks supporting evidence.

---

## 2. Key Features

- **Multi-Source Asynchronous Paper Ingestion**: Ingest papers via arXiv ID/URL (Atom XML API + PDF full-text extraction), PDF file upload (`PyPDF2` with `%PDF-` signature validation), web/PDF URL, or raw text—processed in non-blocking FastAPI `BackgroundTasks` with MongoDB progress tracking (`pending` → `processing` → `completed` → `failed`).
- **Source-Grounded Q&A & Cross-Paper Chat**: Queries traverse Cognee graph insights and MongoDB page chunks, returning inline numeric citations (`[1]`, `[2]`) mapped to exact `paper_id`, `page_number`, `section`, and `excerpt`—plus early abstention when evidence is insufficient.
- **Real-Time SSE Streaming**: Token-by-token streaming for single-shot queries (`/api/query/stream`), multi-turn chat (`/api/query/chat/stream`), and 7-section literature reviews (`/api/generate/review/stream`) with `AbortController` cancellation.
- **Interactive Paper Inspector & Credibility Loop**: Click any paper card or inline citation badge to inspect extracted methodology, datasets, findings, limitations, research gaps, and searchable page chunks. Rate papers (1–5 stars) with feedback to influence Cognee memory and review weighting.
- **Production-Oriented Backend Controls**: Structured JSON logging with `X-Request-ID` correlation, bounded TTL query caching with automatic invalidation on paper mutations, sliding-window IP rate limiting (`429 Retry-After`), LLM timeouts, and exponential-backoff retries.
- **Reproducible AI Evaluation Suite**: 18-question benchmark (`backend/eval/run_eval.py`) measuring retrieval recall/precision, citation correctness, token-level groundedness, and out-of-corpus hallucination abstention.

---

## 3. Application Preview & Repository Links

- **GitHub Repository**: https://github.com/Kkt04/ResearchMind
- **Live Demo**: Not currently hosted; run locally or via Docker Compose using the instructions below.
- **Application Preview**: The React frontend provides a public landing page (`/`), an interactive 6-step onboarding guide (`/how-to-use`), and three core workspace views—**Research Library** (`/workspace`), **Ask Research** (`/query`), and **Generate Review** (`/review`)—plus an interactive **Paper Inspector** modal. *(Add screenshots in `docs/` once captured from a running local instance.)*

---

## 4. System Architecture Diagram

```mermaid
flowchart LR
    UI["React + Vite Frontend\n(Library · SSE Chat · SSE Review · Inspector)"]
    NGX["Nginx Reverse Proxy\n(Docker port 3000 -> /api & /health)"]
    API["FastAPI Backend :8070\n(Rate Limiter · Request ID · TTL Cache)"]
    BG["FastAPI BackgroundTasks\n(arXiv · PDF · URL · Text -> Page Chunks)"]
    MONGO[("MongoDB 7+\n(papers · ingestion_jobs\nconversations · reviews)")]
    COGNEE[("Cognee Storage\n(Entity Graph · Insights · LanceDB Vectors)")]
    LLM["Async LLM Client\n(Claude AsyncAnthropic / Groq Fallback)"]

    UI -->|Local Dev :8070| API
    UI -->|Docker :3000| NGX
    NGX -->|proxy_buffering off| API
    API --> BG
    BG -->|Metadata, Chunks, Job Status| MONGO
    BG -->|add + cognify| COGNEE
    API -->|Retrieve & Verify| MONGO
    API -->|recall INSIGHTS| COGNEE
    API -->|Grounded Prompt + SSE| LLM
```

---

## 5. AI Agent Architecture & Workflow

Rather than issuing an unconstrained LLM prompt, ResearchMind enforces an explicit **3-stage pipeline** in [`retrieval_service.py`](backend/app/services/retrieval_service.py) and [`query_service.py`](backend/app/services/query_service.py):

```mermaid
sequenceDiagram
    participant User
    participant API as FastAPI Query/Chat
    participant Ret as Stage 1: Retrieval
    participant Ver as Stage 2: Grounding & Verification
    participant LLM as Stage 3: Claude / Groq Synthesis
    participant DB as MongoDB

    User->>API: POST /api/query/chat/stream
    API->>Ret: Query Cognee INSIGHTS + score MongoDB page chunks
    Ret-->>Ver: Ranked chunks + Cognee snippets
    Ver->>Ver: Check overlap threshold & distinct query-term hits
    alt Insufficient evidence
        Ver-->>User: SSE meta + abstention message (skips unnecessary LLM call)
    else Sufficient evidence
        Ver->>LLM: Stream grounded prompt with numbered excerpts [1..N]
        LLM-->>User: SSE token events
        API->>Ver: verify_citations_against_answer()
        API->>DB: Persist user + assistant turn & citations to conversations
        API-->>User: SSE done event with verified citations
    end
```

Key design choices:
- **Abstention before generation**: When no retrieved chunk clears the lexical relevance threshold (`top_raw < 0.25` or fewer than 2 distinct content-term hits on multi-term queries) and Cognee returns no insights, the agent flags `insufficient_evidence = True` and avoids making a speculative LLM call.
- **No fabricated sources**: `verify_citations_against_answer()` restricts returned citations strictly to papers actually present in the retrieved evidence set.

---

## 6. Cognee Knowledge Graph & Retrieval Workflow

[`cognee_client.py`](backend/app/core/cognee_client.py) integrates Cognee while isolating its internal graph, relational, and vector databases from MongoDB:

1. **Ingestion (`remember_paper`)**: Formats paper metadata + full text tagged with `PAPER_ID: <uuid>`, calls `await cognee.add(..., dataset_name="researchmind_papers")` followed by `await cognee.cognify()`, ensuring graph entities and vector indices are constructed.
2. **Recall (`recall_papers` / `recall_for_review`)**: Queries `cognee.search(query_type=SearchType.INSIGHTS, ...)` and combines graph insights with MongoDB page-chunk scoring.
3. **Feedback Loop (`improve_paper`)**: Appends user ratings and qualitative notes into Cognee and triggers `cognify()` / `memify()`.
4. **Deletion (`forget_paper`)**: Locates matching dataset items by `paper_id` and removes them via `cognee.delete()` when supported, alongside deleting the MongoDB document.
5. **Graceful Degradation**: If `COGNEE_ENABLED=false` or no Cognee LLM key is configured, Cognee skips cleanly and MongoDB page-chunk retrieval serves queries without crashing.

---

## 7. LLM Integration & Structured Extraction Workflow

[`llm_client.py`](backend/app/core/llm_client.py) abstracts **Anthropic Claude** (`AsyncAnthropic`) and **Groq** (`AsyncOpenAI` pointed at `https://api.groq.com/openai/v1`):

- **Provider Resolution**: `LLM_PROVIDER=auto` selects Anthropic when `ANTHROPIC_API_KEY` is set, or Groq when `GROQ_API_KEY` is set (overridable via `LLM_PROVIDER=anthropic|groq`).
- **Resilience**: Enforces `LLM_TIMEOUT_SECONDS` (default `45s`), retries transient timeouts/`429`/`5xx` errors with exponential backoff + jitter (`LLM_MAX_RETRIES`), and redacts secret tokens (`sk-*`, `gsk_*`) from error logs and responses.
- **Structured Metadata Extraction**: During ingestion, `extract_metadata_from_text()` prompts the LLM for strict JSON, strips markdown code fences via `LLMClient.parse_json()`, and validates against the Pydantic `PaperMetadata` schema—falling back to extracted title/arXiv metadata if the model returns malformed output.
- **Streaming**: `LLMClient.stream()` yields text deltas asynchronously to FastAPI `StreamingResponse` (`text/event-stream`), keeping system prompts and API keys strictly server-side.

---

## 8. MongoDB Database Architecture & Collections

MongoDB is the primary application database using PyMongo's native asynchronous client (`pymongo.AsyncMongoClient`) in [`backend/app/db/client.py`](backend/app/db/client.py) and [`backend/app/db/repositories.py`](backend/app/db/repositories.py). Indexes are created idempotently on application startup.

| Collection | Purpose | Key Indexes |
| --- | --- | --- |
| `papers` | Paper metadata, credibility rating/feedback, Cognee sync status, and page-indexed `chunks[]` | `idx_papers_id_unique` (`id` unique), `idx_papers_status_created` (`status`, `created_at` desc), `idx_papers_source_created` (`source`, `created_at` desc), `idx_papers_arxiv_unique` (`arxiv_id` unique partial), `idx_papers_rating_created` (`rating` desc, `created_at` desc), `idx_papers_fulltext` (text index) |
| `ingestion_jobs` | Background ingestion progress (`pending`, `processing`, `completed`, `failed`), percentage, and stage | `idx_jobs_id_unique` (`id` unique), `idx_jobs_paper_created` (`paper_id`, `created_at` desc), `idx_jobs_status_updated` (`status`, `updated_at` desc) |
| `conversations` | Persisted multi-turn research chat threads and per-message verified `citations` | `idx_conversations_id_unique` (`id` unique), `idx_conversations_updated` (`updated_at` desc) |
| `reviews` | Generated 7-section academic literature reviews and referenced citations | `idx_reviews_id_unique` (`id` unique), `idx_reviews_generated_title` (`generated_at` desc, `title`) |

**MongoDB vs. Cognee Storage Boundary**:
- **MongoDB** owns application metadata, pagination/filtering, `$facet` library analytics (`GET /api/papers/stats`), background job state, conversation/review history, and raw page chunks for deterministic citation verification.
- **Cognee** owns extracted graph entities, relations, and vector embeddings persisted separately under `COGNEE_DATA_DIR` / `COGNEE_SYSTEM_DIR`.

---

## 9. Complete Technology Stack

- **Backend**: Python 3.12, FastAPI, Uvicorn, Pydantic v2, `pydantic-settings`, PyMongo (`AsyncMongoClient`), `anthropic` (`AsyncAnthropic`), `openai` (Groq-compatible async client), `cognee`, `PyPDF2`, `httpx`
- **Database & Memory**: MongoDB 7+ / 8+ (primary store) + Cognee (knowledge graph + LanceDB vectors)
- **Frontend**: React 18, Vite 5, Tailwind CSS, React Router v6, Axios, Fetch SSE (`ReadableStream`), `react-markdown`, `lucide-react`
- **Testing & Tooling**: Pytest, `pytest-asyncio`, Docker, Docker Compose, Nginx

---

## 10. Backend API Overview

| Method | Endpoint | Description |
| --- | --- | --- |
| `GET` | `/health` | Live MongoDB ping + Cognee & active LLM provider status (`200` / `503`) |
| `GET` | `/api/papers/` | Paginated library (`page`, `limit`, `status`, `source`, `search`) |
| `GET` | `/api/papers/stats` | MongoDB `$facet` aggregation (counts by status/source, avg rating, top tags) |
| `GET` | `/api/papers/{paper_id}` | Full paper details including page-indexed `chunks[]` |
| `POST` | `/api/papers/arxiv` | Queue arXiv Atom + PDF background ingestion (`202 Accepted`, `?sync=true` optional) |
| `POST` | `/api/papers/upload-pdf` | Validate `%PDF-` header & queue PDF ingestion (`202 Accepted`) |
| `POST` | `/api/papers/url` | Queue web/PDF URL ingestion (`202 Accepted`) |
| `POST` | `/api/papers/text` | Queue raw text ingestion (`202 Accepted`) |
| `POST` | `/api/papers/` | Unified ingestion endpoint (`PaperCreate` schema) |
| `GET` | `/api/papers/jobs` | List recent ingestion jobs |
| `GET` | `/api/papers/jobs/{job_id}` | Poll background job `status`, `progress`, and `stage` |
| `DELETE` | `/api/papers/{paper_id}` | Delete paper from MongoDB, call Cognee `forget_paper()`, invalidate cache |
| `POST` | `/api/query/` | Grounded RAG query with TTL cache |
| `POST` | `/api/query/stream` | SSE token-by-token streaming query (`meta`, `token`, `done`, `error`) |
| `POST` | `/api/query/chat` | Grounded multi-turn chat persisted to MongoDB `conversations` |
| `POST` | `/api/query/chat/stream` | SSE streaming multi-turn chat persisted to MongoDB |
| `GET` / `DELETE` | `/api/query/conversations` | List, inspect (`/{id}`), or delete saved chat threads |
| `POST` | `/api/feedback/` | Save 1–5 star rating + feedback, update Cognee, invalidate cache |
| `POST` | `/api/generate/review` | Synthesize & persist 7-section literature review in MongoDB `reviews` |
| `POST` | `/api/generate/review/stream` | SSE streaming literature review generation |
| `GET` / `DELETE` | `/api/generate/reviews` | List, inspect (`/{id}`), or delete saved literature reviews |

---

## 11. Frontend Architecture

Built in React 18 + Vite + Tailwind CSS (`frontend/src/`):
- **Public Landing & Onboarding** ([`Landing.jsx`](frontend/src/pages/Landing.jsx), [`HowToUse.jsx`](frontend/src/pages/HowToUse.jsx), [`PublicNavbar.jsx`](frontend/src/components/layout/PublicNavbar.jsx)): Dedicated `/` landing page with interactive component preview, feature overview, architecture explanation, and `/how-to-use` 6-step interactive guide (with progress tracking, expandable instructions, copyable example prompts, and direct "Try in Chat" launch).
- **Workspace Layout** ([`App.jsx`](frontend/src/App.jsx), [`Sidebar.jsx`](frontend/src/components/layout/Sidebar.jsx)): Fixed desktop sidebar (`lg+`) with a slide-over mobile drawer, live `/health` indicator, and links back to `/` and `/how-to-use`. Unknown routes render [`NotFound.jsx`](frontend/src/pages/NotFound.jsx).
- **API & SSE Client** ([`api.js`](frontend/src/lib/api.js)): Axios for REST endpoints plus a native `fetch` + `ReadableStream` SSE parser (`postSSE`) supporting `AbortController` cancellation.
- **Research Library** ([`Dashboard.jsx`](frontend/src/pages/Dashboard.jsx)) at `/workspace`: MongoDB aggregation stats cards, debounced search, status/source filters, pagination, live 1.5s polling progress bars for active ingestion jobs, custom delete confirmation modal, and [`PaperDetailModal.jsx`](frontend/src/components/features/PaperDetailModal.jsx).
- **Grounded Chat** ([`Query.jsx`](frontend/src/pages/Query.jsx)) at `/query`: Mode selector (`full`, `methods`, `datasets`, `findings`, `gaps`), paper scope filter, MongoDB conversation history drawer, streaming token renderer with Stop button, low-evidence callout, and clickable source citations opening the Paper Inspector at the cited page.
- **Literature Review** ([`Review.jsx`](frontend/src/pages/Review.jsx)) at `/review`: Paper scope selection, live streaming section preview, saved review history, clickable references, and `.md` export.

---

## 12. Project Folder Structure

```text
ResearchMind/
├── backend/
│   ├── app/
│   │   ├── api/                 # FastAPI routers (papers, query, feedback, generate)
│   │   ├── core/                # config, llm_client, cognee_client, cache, rate_limiter, logging_config
│   │   ├── db/                  # AsyncMongoClient lifecycle, index setup, repositories
│   │   ├── models/              # Pydantic v2 request/response schemas
│   │   ├── services/            # paper_service, retrieval_service, query_service, review_service
│   │   └── main.py              # FastAPI app, lifespan, middleware, /health
│   ├── eval/                    # 6-paper corpus, 18-question benchmark, run_eval.py, results.json, REPORT.md
│   ├── tests/                   # Pytest async test suite (18 tests)
│   ├── Dockerfile
│   ├── pytest.ini
│   ├── requirements.txt
│   └── .env.example
├── frontend/
│   ├── src/
│   │   ├── components/          # layout/{Sidebar,PublicNavbar}, ui/*, features/*
│   │   ├── lib/api.js           # REST + SSE client
│   │   ├── pages/               # Landing, HowToUse, Dashboard (/workspace), Query, Review, NotFound
│   │   └── App.jsx
│   ├── Dockerfile
│   ├── nginx.conf               # SPA routing + /api & /health proxy (SSE buffering disabled)
│   └── .env.example
├── docker-compose.yml           # MongoDB + Backend (:8070) + Frontend (:3000)
├── render.yaml                  # Render deployment blueprint with persistent Cognee disk
└── .env.example
```

---

## 13. Local Installation & Setup

### Prerequisites
- Python **3.12+**
- Node.js **20+**
- MongoDB **7+** running locally (`mongod` or Homebrew `mongodb-community`)

### 1. Start MongoDB
```bash
# macOS (Homebrew)
brew services start mongodb-community
# Or run mongod directly on port 27017:
# mongod --dbpath /tmp/researchmind_mongo --port 27017
```

### 2. Backend Setup (Port `8070`)
```bash
cd backend
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
# Edit backend/.env and add your GROQ_API_KEY (or ANTHROPIC_API_KEY)
uvicorn app.main:app --reload --port 8070
```

### 3. Frontend Setup (Port `8080`)
```bash
cd frontend
npm install
cp .env.example .env.local
# Ensure frontend/.env.local contains: VITE_API_URL=http://localhost:8070
npm run dev
```

- **Frontend**: `http://localhost:8080`
- **Backend API & Swagger Docs**: `http://localhost:8070/docs`

---

## 14. Environment Variables

| Variable | Default | Description |
| --- | --- | --- |
| `LLM_PROVIDER` | `auto` | `auto`, `anthropic`, or `groq` |
| `GROQ_API_KEY` | `""` | Groq API key (used automatically when `LLM_PROVIDER=auto` and `ANTHROPIC_API_KEY` is empty) |
| `GROQ_MODEL` | `llama-3.3-70b-versatile` | Groq model name |
| `ANTHROPIC_API_KEY` | `""` | Anthropic Claude API key |
| `LLM_MODEL` | `claude-3-5-sonnet-latest` | Claude model name |
| `LLM_TIMEOUT_SECONDS` | `45.0` | Timeout per LLM request |
| `LLM_MAX_RETRIES` | `2` | Retries on transient LLM/network errors |
| `MONGODB_URI` | `mongodb://localhost:27017` | MongoDB or MongoDB Atlas connection URI |
| `MONGODB_DB_NAME` | `researchmind` | Application database name |
| `COGNEE_ENABLED` | `true` | Toggle Cognee indexing and search |
| `COGNEE_API_KEY` | `""` | Optional Cognee cloud key |
| `COGNEE_DATA_DIR` | `./data/cognee/data` | Cognee raw document directory |
| `COGNEE_SYSTEM_DIR` | `./data/cognee/system` | Cognee graph & vector storage directory |
| `CORS_ORIGINS` | `http://localhost:8080,http://localhost:3000` | Allowed frontend origins |
| `RATE_LIMIT_ENABLED` | `true` | Enable sliding-window rate limiter |
| `RATE_LIMIT_REQUESTS` | `60` | Max requests per IP per window |
| `RATE_LIMIT_WINDOW_SECONDS` | `60` | Rate limit window in seconds |
| `VITE_API_URL` | `http://localhost:8070` | Backend API base URL for Vite (use `""` behind Docker Nginx) |

---

## 15. Docker & Docker Compose Instructions

Start MongoDB, the FastAPI backend (`8070`), and the Nginx-served React frontend (`3000`) in one command:

```bash
cp .env.example .env
# Set GROQ_API_KEY or ANTHROPIC_API_KEY in .env
docker compose up --build -d
```

- **Frontend UI**: `http://localhost:3000` (Nginx proxies `/api/` and `/health` to `backend:8070` with `proxy_buffering off` for SSE)
- **Backend API**: `http://localhost:8070`
- **Persistent Volumes**: `mongodb_data` (`/data/db`) and `cognee_data` (`/app/data/cognee`)

---

## 16. Testing Instructions & Actual Test Results

Run the automated test suite inside `backend/` (uses an isolated in-memory async MongoDB test fixture and mocked LLM/arXiv/Cognee calls):

```bash
cd backend
./venv/bin/pytest -v
```

**Verified Output**:
- `18 passed, 0 failed` in `5.18s` across:
  - [`test_papers_api.py`](backend/tests/test_papers_api.py): background text/arXiv/PDF ingestion, `%PDF-` signature validation, job progress polling, deduplication, pagination, `$facet` stats, and deletion/`forget_paper`.
  - [`test_query_and_streaming.py`](backend/tests/test_query_and_streaming.py): source-grounded citations, TTL cache hit verification, unanswerable abstention without LLM call, MongoDB conversation persistence, SSE streaming event parsing, and prompt-injection validation.
  - [`test_reviews_and_feedback.py`](backend/tests/test_reviews_and_feedback.py): feedback rating updates + Cognee `improve_paper` + cache invalidation, review synthesis/persistence, and SSE review streaming.
  - [`test_reliability_and_failures.py`](backend/tests/test_reliability_and_failures.py): LLM timeout retry + API key redaction, malformed JSON fallback, graceful degradation when LLM/Cognee unavailable, sliding-window `429 Retry-After`, and `/health` `200`/`503` checks.
- **Additional Verified Checks**:
  - Live `mongod` 8.0 integration check: verified `AsyncMongoClient` connection, index creation across all 4 collections, `$facet` aggregation, and document persistence across `mongod` restart.
  - Frontend production build (`cd frontend && npm run build`): succeeded (`1794` modules bundled cleanly).

---

## 17. AI Evaluation Methodology & Actual Results

The reproducible evaluation harness in [`backend/eval/run_eval.py`](backend/eval/run_eval.py) tests the retrieval, grounding, and citation pipeline over a 6-paper corpus ([`corpus.json`](backend/eval/corpus.json)) and 18 questions ([`questions.json`](backend/eval/questions.json): 15 answerable factual/methodology/dataset/cross-paper/gap questions + 3 out-of-corpus hallucination traps).

```bash
cd backend
./venv/bin/python -m eval.run_eval          # Offline deterministic grounded synthesis
./venv/bin/python -m eval.run_eval --live   # Live LLM synthesis (requires API key)
```

**Actual Measured Results** (`offline_deterministic_grounded` mode, persisted in [`backend/eval/results.json`](backend/eval/results.json) and [`backend/eval/REPORT.md`](backend/eval/REPORT.md)):

| Metric | Measured Score |
| --- | --- |
| Retrieval Recall (overall) | **98.15%** |
| Retrieval Recall (answerable) | **97.78%** |
| Retrieval Precision (overall) | **95.37%** |
| Citation Correctness | **98.15%** |
| Answer Relevance | **98.61%** |
| Groundedness (token support) | **98.85%** |
| Unanswerable Abstention Rate | **100.00%** (3/3 traps abstained) |
| Hallucination Rate | **0.00%** |
| Fabricated Citations | **0** |

---

## 18. Deployment Instructions

- **Backend (Render / Railway / Fly.io)**: Deploy `backend/Dockerfile` using [`render.yaml`](render.yaml) (exposes port `8070`, mounts a persistent disk at `/app/data/cognee` for Cognee's local LanceDB/graph databases), and connect **MongoDB Atlas** via `MONGODB_URI`.
- **Frontend (Vercel / Netlify)**: Set root directory to `frontend/`, build command `npm run build`, output directory `dist`, and environment variable `VITE_API_URL=https://<your-backend-domain>`. Add the deployed frontend origin to `CORS_ORIGINS` on the backend.

---

## 19. Known Limitations & Future Improvements

- **Single-instance cache & rate limiter**: In-memory `TTLCache` and `SlidingWindowRateLimiter` are scoped per worker process; horizontal scaling across multiple workers would require a shared store.
- **No multi-user authentication**: Currently designed as a single-researcher workspace; adding JWT authentication and per-user `owner_id` filtering across MongoDB collections is a natural next step.
- **Live LLM evaluation**: Evaluation metrics above were generated in `offline_deterministic_grounded` mode; run `--live` with an API key to benchmark end-to-end LLM synthesis latency and phrasing.
- **Dense local chunk retrieval**: When Cognee is disabled, MongoDB chunk scoring relies on lexical overlap + light stemming; adding local dense embeddings or MongoDB Atlas Vector Search would further improve semantic recall on paraphrased queries.
