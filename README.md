<div align="center">

<img src="frontend/public/images/crossmind-logo.jpg" alt="Crossmind AI Logo" width="110" />

# Crossmind AI — Contradiction Hunter (FOR07)

**A 100% Air-Gapped, $0 API-Cost Neuro-Symbolic Cross-Statement Fact Checker for Law Enforcement & Forensic Analysts**

[![Python 3.12](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![Next.js 15](https://img.shields.io/badge/Next.js-15-000000?logo=nextdotjs&logoColor=white)](https://nextjs.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115+-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![LangGraph](https://img.shields.io/badge/Orchestration-LangGraph-1C3C3C)](https://www.langchain.com/langgraph)
[![Inference](https://img.shields.io/badge/Local%20LLM-MLX%20%7C%20Ollama%20%7C%20vLLM-6E40C9)](#option-2-docker-deployment--local-to-docker-migration)
[![Zero API Cost](https://img.shields.io/badge/Cloud%20API%20Cost-%240%20Air--Gapped-2EA043)](#-architecture)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

[Live Demo](#-live-demo) •
[Architecture](#-architecture) •
[Fine-Tuning Benchmarks](#-local-fine-tuning-benchmarks-for07-v2) •
[Local Quickstart](#option-1-local-quickstart-apple-silicon--mlx) •
[Docker & Migration Guide](#option-2-docker-deployment--local-to-docker-migration) •
[Security & RBAC](#-security-rbac--court-safe-governance)

</div>

---

> [!IMPORTANT]
> **ADVISORY TOOL ONLY:** Flagged inconsistencies highlight verbatim excerpts that merit human verification and are **not** proof of wrongdoing, deception, or intent. Unreviewed AI flags are automatically excluded from exported court-safe briefs until signed off by a detective.

---

## 🌐 Live Demo (For Judges)

Try the live self-hosted instance proxied directly from local Apple Silicon hardware via a permanent **ngrok Static Domain** (zero cloud LLM APIs):

- **Permanent Live Web App:** **https://oversweet-oxidize-uncle.ngrok-free.dev**

### Demo Credentials

| Role | Username | Password | Access Level |
| :--- | :--- | :--- | :--- |
| **Detective** | `detective1` | `detective123` | Case workbench, statement upload, AI analysis, flag sign-off, RAG Q&A, brief export |
| **Supervisor** | `supervisor1` | `supervisor123` | All detective permissions + immutable **Forensic Audit Trail** |
| **Auditor** | `auditor1` | `auditor123` | Read-only cases & flags, RAG Q&A, brief export, full **Forensic Audit Trail** |
| **Admin** | `admin1` | `admin123` | Full system access + account & user management |

> [!NOTE]
> Hosted directly from local Apple Silicon hardware at $0 API cost using `./scripts/share_permanent.sh` (fixed ngrok static domain) or `./scripts/share_demo.sh` (ephemeral Cloudflare Quick Tunnel), exposing only Next.js port `3000` with same-origin `/api` proxying.

---

## ✨ Key Capabilities

- **100% Air-Gapped & $0 API Cost:** Every model—embeddings (`bge-small-en-v1.5`), NLI cross-encoder (`nli-deberta-v3-small`), and our fine-tuned forensic LLM (`for07-v2`)—runs strictly on local/on-premise hardware with telemetry disabled.
- **Evidence-Grade Verbatim Grounding:** `.txt`, `.md`, `.pdf`, and `.docx` files are hashed with **SHA-256** chain-of-custody digests and chunked with exact character offsets (`raw_text[char_start:char_end] == chunk.text`), rejecting any ungrounded or hallucinated quote.
- **Neuro-Symbolic Verification:** Combines **4 deterministic symbolic checkers** (Dates/Times, Quantities/Units, Timeline Sequence DAGs, Location-Time overlaps) with a locally fine-tuned Qwen2.5-7B LoRA adapter (`for07-v2`).
- **Non-Accusatory Forensic Guardrails:** Automatically rewrites prohibited accusatory language into neutral phrasing, surfaces benign alternative explanations, and stamps `model_id` + `adapter_version` provenance on every flag.
- **Investigator RAG Q&A & Court-Safe Briefs:** Grounded case chat with clickable citations and JSON/Markdown brief export gated on mandatory detective sign-off.

---

## 🏗 Architecture

Crossmind AI is orchestrated by a **5-node LangGraph neuro-symbolic pipeline**:

```mermaid
flowchart LR
    A["1. Evidence Ingestion<br/>(.txt/.md/.pdf/.docx + SHA-256)"] --> B["2. Fact Extraction<br/>(Dates, Locations, Quantities, Sequences)"]
    B --> C["3. Offline Hybrid RAG + NLI<br/>(bge-small + BM25 RRF → DeBERTa NLI)"]
    C --> D["4. Neuro-Symbolic Verification<br/>(4 Symbolic Checkers + for07-v2 LoRA)"]
    D --> E["5. Guardrails & Persistence<br/>(Neutral Language + Provenance + Audit Log)"]
    E --> F["Detective Review & Sign-Off<br/>(Side-by-Side Highlights → Court-Safe Brief)"]
```

### Core Modules

| Layer | Module | Responsibility |
| :--- | :--- | :--- |
| **Ingestion** | `backend/app/ingestion/parser.py` | Multi-format document parsing (`pypdf`, `python-docx`), SHA-256 chain-of-custody hashing, sentence-aligned character spans, verbatim quote aligner |
| **Retrieval & NLI** | `backend/app/rag/hybrid.py` | Local `BAAI/bge-small-en-v1.5` (ChromaDB, telemetry off) + `rank-bm25` fused via Reciprocal Rank Fusion (RRF) + `cross-encoder/nli-deberta-v3-small` pre-filter |
| **Symbolic Tools** | `backend/app/tools/symbolic.py` | Deterministic **Date/Time** (`dateparser`), **Quantity/Unit** (`kg`↔`lbs`, currencies, rounding), **Sequence DAG** (`networkx` cycle detection + `rapidfuzz`), and **Location-Time** overlap checkers |
| **Agent & Guardrails** | `backend/app/agent/` | 5-node LangGraph workflow, non-accusatory phrasing guardrails, benign explanation generator, model provenance stamping, grounded Investigator Q&A |
| **Auth & Briefs** | `backend/app/auth.py`, `backend/app/brief.py` | JWT + `bcrypt` RBAC (dedicated Auth DB), append-only `AuditLog`, sign-off-gated JSON/Markdown court-safe brief exporter |
| **Frontend** | `frontend/` | Next.js 15, React 19, Tailwind CSS v4 Forensic Command Hub with side-by-side verbatim highlights and same-origin `/api` proxy |

---

## 📊 Local Fine-Tuning Benchmarks (`for07-v2`)

Trained locally via **Apple MLX (`mlx-lm`)** at **$0 cost** on **2,400 privacy-safe synthetic forensic documents** spanning 5 report styles (`WITNESS_STATEMENT`, `OFFICER_INCIDENT_REPORT`, `DISPATCH_CAD_LOG`, `CCTV_ACCESS_LOG`, `EVIDENCE_PROPERTY_RECEIPT`). Full evaluation report: [`training/eval_report_v2.json`](training/eval_report_v2.json).

| Held-Out Diverse Prose Metric | Base (`Qwen2.5-7B-4bit`) | Fine-Tuned (`for07-v2`) | Improvement |
| :--- | :---: | :---: | :---: |
| **Task A — JSON Schema Valid** | 0.0% | **100.0%** | +100.0% |
| **Task A — Verbatim Quote Rate** | 0.0% | **99.1%** | +99.1% |
| **Task A — Category F1** | 0.000 | **1.000** | +1.000 |
| **Task B — Status Accuracy** | 63.3% | **83.3%** | +20.0% |
| **Task B — Conflict Detection F1** | 0.905 | **0.933** | +0.028 |
| **Task B — Hard-Negative False Positive Rate** *(lower is better)* | 33.3% | **4.8%** | **-28.5% (7× fewer FPs)** |
| **Task B — Verbatim Quote Rate** | 95.2% | **100.0%** | +4.8% |
| **Task B — Neutrality / Non-Accusatory Pass Rate** | 100.0% | **100.0%** | Maintained |
| **Per-Category F1 (`DATE` / `LOCATION` / `QUANTITY` / `SEQUENCE`)** | `0.75 / 0.83 / 0.86 / 0.81` | **`0.87 / 0.87 / 0.95 / 1.00`** | Higher across all 4 |

---

## 🚀 Deployment Options

### Option 1: Local Quickstart (Apple Silicon + MLX)

Run the entire stack natively on an Apple Silicon Mac using SQLite + ChromaDB + Apple MLX at **$0 API cost**:

```bash
# 1. Clone the repository
git clone <your-repo-url>
cd hackathon-project-

# 2. Install Python 3.12 dependencies & frontend packages
uv sync --python 3.12
(cd frontend && npm install)

# 3. Copy environment template
cp .env.example .env

# 4. Download local open-source models once (~4.7 GB)
uv run python scripts/download_models.py

# 5. (Optional) Regenerate synthetic dataset & train for07-v2 LoRA locally
uv run --offline python training/prepare_dataset.py
./training/train_mlx.sh training/lora_config_v2.yaml

# 6. Launch all 3 services offline (MLX :8080 + FastAPI :8000 + Next.js :3000)
./scripts/run_local.sh
```

- **Local Workbench:** `http://localhost:3000`
- **FastAPI Swagger Docs:** `http://127.0.0.1:8000/docs`
- **Local MLX OpenAI-Compatible API:** `http://127.0.0.1:8080/v1`

#### Sharing Your Local Instance on a Permanent URL (ngrok) or Quick Tunnel (Cloudflare)

- **Permanent URL (never changes across restarts):** Set `NGROK_DOMAIN` and `NGROK_AUTHTOKEN` in `.env`, then run:
  ```bash
  ./scripts/share_permanent.sh
  ```
- **One-off temporary link (Cloudflare Quick Tunnel, no account needed):**
  ```bash
  ./scripts/share_demo.sh
  ```

Both scripts keep your Mac awake (`caffeinate`), launch the full local stack, and expose strictly Next.js (`127.0.0.1:3000`), keeping FastAPI and MLX private on localhost.

---

### Option 2: Docker Deployment & Local-to-Docker Migration

If you want to run a **self-contained local Docker version** (Linux, macOS, Windows/WSL2) or **migrate from local SQLite + MLX to production PostgreSQL (`pgvector`) + Ollama / vLLM**, follow the steps below.

#### Step 1: Configure `.env` for Docker

```bash
cp .env.example .env
```

Update `.env` with secure values:

```env
# Use "development" if you want default dev accounts (detective1/supervisor1/auditor1/admin1)
# auto-seeded on first boot, or "production" for strict production mode (no default dev accounts).
ENVIRONMENT=production

# Required: strong 32+ character secret (generate via: openssl rand -hex 32)
JWT_SECRET=<paste-output-of-openssl-rand-hex-32>

# PostgreSQL + pgvector credentials
POSTGRES_USER=hunter
POSTGRES_PASSWORD=<choose-strong-postgres-password>
POSTGRES_DB=hunter

# Local LLM runtime inside Docker:
# For Ollama (default):
LLM_BASE_URL=http://llm-ollama:11434/v1
LLM_MODEL=contradiction-hunter:for07-v2
# For vLLM (--profile vllm), instead use:
# LLM_BASE_URL=http://llm-vllm:8080/v1
# LLM_MODEL=contradiction-hunter-for07-v2

ADAPTER_VERSION=for07-v2
NEXT_PUBLIC_API_URL=/api
```

#### Step 2: Prepare Offline Models (One-Time)

Download the local embedding (`BAAI/bge-small-en-v1.5`) and NLI (`cross-encoder/nli-deberta-v3-small`) models into `./models/` (mounted read-only into the backend container at `/app/models`):

```bash
uv run python scripts/download_models.py
```

#### Step 3: Export & Load the Fine-Tuned `for07-v2` Model

Fuse the LoRA adapter into standalone weights:

```bash
./training/export_model.sh training/adapters/for07-v2 training/fused/for07-v2
```

- **For Ollama (Local / Small Station):**
  1. Start Ollama first (`docker compose up -d llm-ollama`) or use a base Qwen2.5-7B GGUF / converted `for07-v2.gguf`:
     ```bash
     # Option A: Load your converted GGUF Modelfile into the Ollama container
     docker compose exec llm-ollama ollama create contradiction-hunter:for07-v2 -f /path/to/Modelfile

     # Option B: Quick local test with base Qwen2.5-7B inside Ollama (requires internet once)
     docker compose exec llm-ollama ollama pull qwen2.5:7b-instruct
     # Then set LLM_MODEL=qwen2.5:7b-instruct in .env
     ```
- **For vLLM (Agency GPU Server):**
  Place the fused FP16 weights at `./training/fused/for07-v2-fp16` (mounted into `llm-vllm` at `/models/for07-v2-fp16`).

#### Step 4: Launch the Docker Stack

```bash
# Local / Small Station (PostgreSQL + pgvector + Ollama + FastAPI + Next.js)
docker compose up -d --build

# Agency GPU Server (PostgreSQL + pgvector + vLLM + FastAPI + Next.js)
docker compose --profile vllm up -d --build postgres llm-vllm backend frontend
```

#### Step 5: Database Schema Migration & Local → Docker Notes

| Migration Aspect | Local Dev Mode (`run_local.sh`) | Docker Mode (`docker-compose.yml`) |
| :--- | :--- | :--- |
| **Case Evidence DB** | SQLite (`storage/hunter.db`) | PostgreSQL 16 + `pgvector` (`pg_data` volume) |
| **Auth / RBAC DB** | SQLite (`storage/auth.db`) | PostgreSQL 16 (`AUTH_DATABASE_URL`, shares `postgres` service or point to a dedicated Postgres instance) |
| **Vector Store** | Local ChromaDB (`storage/chroma`) | Persistent Docker volume (`chroma_data:/app/storage/chroma`) |
| **Schema Initialization** | Automatic on FastAPI startup (`init_db()` & `init_auth_db()`) | Automatic on `backend` container startup (`lifespan` runs SQLAlchemy `create_all` after `postgres` healthcheck passes) |

**Verify Docker Migration & Health:**

```bash
# 1. Check all containers are healthy and running
docker compose ps

# 2. Verify PostgreSQL tables were initialized automatically
docker compose exec postgres psql -U hunter -d hunter -c "\dt"

# 3. Inspect backend startup logs
docker compose logs -f backend
```

**Migrating Existing Local Data / Creating First Production User:**
- **Production User Bootstrap:** When `ENVIRONMENT=production`, default dev accounts are intentionally **not** seeded. Register your initial user via `POST http://127.0.0.1:8000/api/auth/register` or temporarily start with `ENVIRONMENT=development` for local evaluation.
- **Re-Indexing Case Documents:** Because document ingestion is deterministic (SHA-256 + exact span alignment), migrating existing local cases into a fresh Docker PostgreSQL + `chroma_data` environment is cleanest by re-uploading the original evidence files through the Workbench UI or API so `pg_data` and `chroma_data` stay 100% in sync.
- **Backups & Clean Reset:**
  ```bash
  # Backup PostgreSQL database from Docker
  docker compose exec postgres pg_dump -U hunter hunter > backup_hunter.sql

  # Full reset of Docker volumes (WARNING: deletes local Docker DB, Chroma, and Ollama data)
  docker compose down -v
  ```

---

## 🔒 Security, RBAC & Court-Safe Governance

- **Dedicated Auth & RBAC (`backend/app/auth.py`):** Password hashing with `bcrypt` and signed `HS256` JWTs (`PyJWT`). Production startup refuses weak or default `JWT_SECRET` values (< 32 chars).
- **Role Permissions:**
  - `detective`: `cases:write`, `statements:write`, `analyze:run`, `flags:review`, `chat:ask`, `brief:export`
  - `supervisor`: All detective permissions + `audit:read`
  - `auditor`: `cases:read`, `flags:read`, `chat:ask`, `brief:export`, `audit:read`
  - `admin`: All permissions + `users:manage`
- **Immutable Audit Trail:** Every ingestion, analysis run, review decision, and export appends an immutable record to `AuditLog` restricted to `supervisor`, `auditor`, and `admin`.
- **Court-Safe Brief Export (`backend/app/brief.py`):** Excludes unreviewed AI flags until a human detective explicitly marks and signs off on them.

---

## 🔄 Swapping Models in the Future

All AI components are decoupled through `.env` with zero code changes:

- **Main LLM:** Point `LLM_BASE_URL` and `LLM_MODEL` to any OpenAI-compatible server (`mlx_lm.server`, `Ollama`, `vLLM`). Train a new LoRA on any newer open-weights model using the model-agnostic `training/` pipeline.
- **Embeddings / NLI:** Update `EMBED_MODEL` or `NLI_MODEL` in `.env` (re-index existing cases if embedding dimensions change).
- **Auditability:** Every persisted flag stores `model_id` and `adapter_version` so historical cases remain fully traceable across model upgrades.

---

## 📁 Project Structure

```text
hackathon-project-/
├── backend/                # FastAPI API, LangGraph agent, Hybrid RAG, symbolic checkers, RBAC, DB
├── frontend/               # Next.js 15 + React 19 + Tailwind CSS v4 Forensic Command Hub
├── training/               # Synthetic dataset generator, MLX LoRA configs, eval reports, export script
├── docker/                 # Dockerfile.backend & Dockerfile.frontend for air-gapped builds
├── scripts/                # download_models.py, run_local.sh, share_demo.sh, verify_setup.py
├── tests/                  # Pytest suite (ingestion, symbolic checkers, agent, auth, briefs)
├── docker-compose.yml      # On-premise Postgres+pgvector, Ollama / vLLM, Backend & Frontend stack
└── .env.example            # Configuration template for local dev & Docker production
```

---

## 🧪 Running Tests & Quality Checks

```bash
# Backend unit & integration tests (offline)
HF_HUB_OFFLINE=1 .venv/bin/python -m pytest -v

# Python linting
.venv/bin/python -m ruff check backend data training tests scripts

# Frontend TypeScript check & production build
(cd frontend && npm run typecheck && npm run build)
```

---

## 📄 License

Distributed under the **MIT License**. See [`LICENSE`](LICENSE) for details.
