# Contradiction Hunter (FOR07) — Cross-Statement Fact Checker

A self-hosted, **\$0 API cost**, **100% air-gapped** investigative assistant built for law enforcement and analysts. It extracts structured facts (**Dates**, **Locations**, **Quantities**, **Sequences**) from multiple statements and reports, verifies them with deterministic symbolic tools + a locally fine-tuned LLM (`for07-v2`), and presents **verbatim side-by-side highlighted excerpts** with mandatory human review.

> **ADVISORY TOOL ONLY:** Flagged inconsistencies highlight excerpts that merit human verification and are **not** proof of wrongdoing, deception, or intent.

---

## Architecture (Hybrid RAG + Deterministic Symbolic Tools + Fine-Tuned Local Agent)

1. **Evidence-Grade Ingestion (`backend/app/ingestion/parser.py`)**
   - Parses `.txt`, `.md`, `.pdf`, and `.docx` files with **SHA-256 chain-of-custody hashing**.
   - Sentence-aligned chunking guarantees `raw_text[char_start:char_end] == chunk.text` for every chunk.
   - Verbatim quote aligner snaps excerpts to exact character offsets and rejects ungrounded/hallucinated quotes.
2. **Offline Hybrid RAG + NLI Pre-Filter (`backend/app/rag/hybrid.py`)**
   - Local `BAAI/bge-small-en-v1.5` dense search (**ChromaDB**, telemetry disabled) + **BM25** lexical search fused via **Reciprocal Rank Fusion (RRF)** with cross-statement filtering.
   - Local `cross-encoder/nli-deberta-v3-small` pre-scores candidate pairs for contradiction probability in milliseconds.
3. **4 Deterministic Symbolic Checkers (`backend/app/tools/symbolic.py`)**
   - **Date/Time Checker:** 12h/24h normalization, day/hour deltas, AM/PM slips, rounding tolerance, vague-vs-specific compatibility.
   - **Quantity/Unit Checker:** Counts, number words, currencies, `kg` ↔ `lbs` unit-confusion detection, approximate rounding tolerance.
   - **Sequence DAG Checker:** `networkx` directed timeline graph with fuzzy event canonicalization and mathematical cycle detection.
   - **Location-Time Checker:** Dual-presence overlap detection and broad-area vs. specific compatibility.
4. **5-Node LangGraph Agent & Non-Accusatory Guardrails (`backend/app/agent/`)**
   - Orchestrates `ingest_and_index → extract_facts → retrieve_candidates → symbolic_and_llm_verify → guardrail_and_persist`.
   - Enforces neutral forensic language (automatically rewrites prohibited accusatory words), benign alternative explanations, model/adapter provenance stamping, and grounded Investigator RAG Q&A with clickable citations.
5. **Security, RBAC & Court-Safe Briefs (`backend/app/auth.py`, `backend/app/brief.py`)**
   - JWT authentication (`bcrypt` + `PyJWT`) with roles: `detective`, `supervisor`, `auditor`, `admin`.
   - Immutable append-only `AuditLog` restricted to `supervisor`/`auditor`/`admin`.
   - Court-safe JSON/Markdown brief exporter automatically excludes unreviewed AI flags until signed off by a detective.

---

## Local Fine-Tuning Results (`for07-v2` LoRA on Apple M5 Pro, \$0 Cost)

Trained locally via Apple MLX (`mlx-lm`) on 2,400 privacy-safe synthetic police documents across 5 report styles (`WITNESS_STATEMENT`, `OFFICER_INCIDENT_REPORT`, `DISPATCH_CAD_LOG`, `CCTV_ACCESS_LOG`, `EVIDENCE_PROPERTY_RECEIPT`). Full metrics: `training/eval_report_v2.json`.

| Held-Out Diverse Prose Metric | Base (`Qwen2.5-7B-4bit`) | Fine-Tuned (`for07-v2`) |
| :--- | :---: | :---: |
| **Task A — JSON Schema Valid** | 0.0% | **100.0%** |
| **Task A — Verbatim Quote Rate** | 0.0% | **99.1%** |
| **Task A — Category F1** | 0.000 | **1.000** |
| **Task B — Status Accuracy** | 63.3% | **83.3%** |
| **Task B — Conflict Detection F1** | 0.905 | **0.933** |
| **Task B — Hard-Negative False Positive Rate** *(lower better)* | 33.3% | **4.8%** |
| **Task B — Verbatim Quote Rate** | 95.2% | **100.0%** |
| **Task B — Neutrality / Non-Accusatory Pass Rate** | 100.0% | **100.0%** |
| **Per-Category F1 (`DATE` / `LOCATION` / `QUANTITY` / `SEQUENCE`)** | 0.75 / 0.83 / 0.86 / 0.81 | **0.87 / 0.87 / 0.95 / 1.00** |

---

## Quickstart (Local Apple Silicon Mac — \$0 API Cost)

```bash
# 1. Install Python 3.12 dependencies & frontend packages
uv sync --python 3.12
(cd frontend && npm install)

# 2. Download local open-source models once (~4.7 GB)
uv run python scripts/download_models.py

# 3. (Optional) Regenerate synthetic dataset & train for07-v2 LoRA locally
uv run --offline python training/prepare_dataset.py
./training/train_mlx.sh training/lora_config_v2.yaml

# 4. Launch all 3 services offline with one command
./scripts/run_local.sh
```

Open **http://localhost:3000** and sign in with local dev accounts:
- `detective1` / `detective123` (Case workbench, analysis, detective sign-off, brief export)
- `supervisor1` / `supervisor123` or `auditor1` / `auditor123` (Includes immutable Forensic Audit Trail)

---

## Production On-Premise / Air-Gapped Police Deployment (Docker)

1. Generate a strong secret in `.env`:
   ```bash
   cp .env.example .env
   # Set ENVIRONMENT=production, POSTGRES_PASSWORD, and JWT_SECRET=$(openssl rand -hex 32)
   ```
2. Export your fine-tuned adapter for Ollama or vLLM:
   ```bash
   ./training/export_model.sh training/adapters/for07-v2 training/fused/for07-v2
   ```
3. Start the on-premise stack (PostgreSQL + `pgvector`, Ollama or vLLM, FastAPI, Next.js):
   ```bash
   # Small police station (Ollama):
   docker compose up -d

   # Agency GPU server (vLLM):
   docker compose --profile vllm up -d postgres llm-vllm backend frontend
   ```

---

## Swapping Models in the Future

All AI models are decoupled via `.env`:
- **Main LLM:** Change `LLM_BASE_URL` and `LLM_MODEL` to any OpenAI-compatible runtime (`mlx_lm.server`, Ollama, vLLM). Retrain a fresh LoRA on any newer open-weights model using the model-agnostic `training/` pipeline.
- **Embeddings / NLI:** Update `EMBED_MODEL` or `NLI_MODEL` in `.env` (re-index existing cases if changing embedding dimensions).
- Every flag records `model_id` and `adapter_version` so historical cases remain auditable across upgrades.

---

## Running Tests & Quality Checks

```bash
HF_HUB_OFFLINE=1 .venv/bin/python -m pytest -v
.venv/bin/python -m ruff check backend data training tests scripts
(cd frontend && npm run typecheck && npm run build)
```
