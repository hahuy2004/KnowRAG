# KnowRAG

### A full-stack document workspace with local semantic search

[![CI](https://github.com/hahuy2004/KnowRAG/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/hahuy2004/KnowRAG/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![React](https://img.shields.io/badge/React-19-149ECA?logo=react&logoColor=white)
![TypeScript](https://img.shields.io/badge/TypeScript-3178C6?logo=typescript&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)

KnowRAG turns uploaded documents into searchable, source-linked passages. Users organize
documents in private notebooks, monitor background processing, and compare keyword,
semantic, and hybrid retrieval without sending document content to an external embedding API.

The project focuses on the engineering behind a RAG application: document ingestion,
asynchronous jobs, embedding-space versioning, authorization-aware retrieval, and repeatable testing.

**Status:** In development. Document ingestion and retrieval are implemented.
Conversational answers, streaming, and an interactive citation viewer are planned.
This is a local development project, not a production release.

[Features](#features) · [Architecture](#architecture) · [Getting started](#getting-started) · [Testing](#testing) · [Documentation](#documentation)

## Features

- **Private workspaces:** authenticated accounts, owner-scoped notebooks, session management,
  and admin-provisioned users. Administrators do not have access to other users' private documents.
- **Document ingestion:** upload text-based PDF, UTF-8 TXT, and Markdown files with validation,
  checksums, quotas, and idempotent upload requests.
- **Background processing:** extract text and provenance, create chunks, inspect processing
  status, cancel or retry ingestion, and preview extracted content.
- **Local embeddings:** run Qwen3-Embedding 0.6B through Ollama with a pinned model digest
  and versioned embedding spaces.
- **Hybrid search:** use Elasticsearch BM25, dense vector search, or Reciprocal Rank Fusion
  (RRF), with source selection and bounded neighboring context.
- **Evidence inspection:** inspect passage text, source names, version/chunk identifiers,
  page or section metadata when available, and lexical/dense ranks.
- **Document lifecycle:** rename, download, delete, and reindex sources. Extraction status
  and search-index status are tracked separately.

The current search workflow returns evidence, **not an AI-generated answer**.
Scanned-document OCR, Office formats, notebook sharing, and summaries are not yet implemented.

## Architecture

```mermaid
flowchart LR
    UI["React + TypeScript"] --> API["FastAPI"]
    API --> DB[("PostgreSQL")]
    API --> Storage[("Private S3-compatible storage")]
    DB --> Dispatcher["Job dispatcher"]
    Dispatcher --> Queue["Valkey / Celery"]
    Queue --> Worker["Parsing and indexing worker"]
    Worker --> DB
    Worker --> Storage
    Worker --> Model["Ollama / Qwen3-Embedding"]
    Worker --> Search[("Elasticsearch")]
    API --> Model
    API --> Search
```

**Ingestion:** upload → private object storage → durable job → extraction/chunking → embedding/indexing.

**Retrieval:** query + selected sources → authorized scope → BM25/dense search → RRF →
database revalidation → evidence.

### Engineering decisions

| Decision | Purpose |
|---|---|
| **Database-backed job state** | PostgreSQL stores ingestion/indexing state; Celery and Valkey transport tasks rather than act as the source of truth. |
| **Outbox, leases, and build generations** | Support at-least-once delivery, interrupted-worker recovery, resumable indexing, and fencing of stale publications. |
| **Separate storage responsibilities** | PostgreSQL holds metadata and chunks; private object storage holds originals/artifacts; Elasticsearch holds derived search data. |
| **Authorization before and after retrieval** | Filter candidates using trusted scope, then validate source/version/build and text spans against the database. |
| **Explicit embedding spaces** | Model revision, dimensions, preprocessing, and index configuration identify compatible vectors; equal dimensions alone are not enough. |
| **Explicit degraded mode** | Embedding failures can produce BM25-only results with warnings; the application does not substitute synthetic vectors. |
| **Bounded processing** | Upload quotas, parser subprocess limits, embedding batches, candidate limits, and text budgets constrain individual operations. |

These mechanisms are covered by tests, but do not constitute a production security,
availability, or data-deletion guarantee.

## Tech stack

| Layer | Technologies |
|---|---|
| Frontend | React, TypeScript, Vite, React Router, Zod |
| API | Python, FastAPI, Pydantic, SQLAlchemy, Alembic |
| Identity | Argon2id password hashing, opaque HttpOnly sessions, session-bound CSRF, trusted Origin checks |
| Background jobs | Celery, Valkey, database outbox and lease recovery |
| Document processing | PyMuPDF, markdown-it-py, canonical text/chunk contracts |
| Retrieval | Elasticsearch, BM25, dense vectors, RRF |
| Embedding runtime | Ollama, Qwen3-Embedding 0.6B |
| Persistence | PostgreSQL, S3-compatible object storage |
| Tooling | Docker Compose, uv, npm workspaces, GitHub Actions |
| Testing | pytest, Vitest, React Testing Library, Playwright, HTTP integration harnesses |

## Getting started

### Prerequisites

- Python **3.12**
- Node.js **24** and npm
- Docker Desktop / Engine with Linux containers
- Sufficient memory and disk space for PostgreSQL, object storage, Elasticsearch, and the local model

The commands below use **PowerShell**. Infrastructure runs in Docker; the API, frontend,
worker, and dispatcher run on the host.

```powershell
git clone https://github.com/hahuy2004/KnowRAG.git
cd KnowRAG

py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install uv==0.13.10
.\.venv\Scripts\uv.exe sync --extra dev --locked
npm.cmd ci

if (!(Test-Path .env)) { Copy-Item .env.example .env }
```

Configure `.env` before starting services. Example credentials are placeholders, not
working defaults. Preserve existing database credentials and back up an existing database
before applying migrations.

Follow the setup guides in order:

1. [Accounts and initial admin setup](docs/stage2/01_local_setup.md)
2. [Private storage, ingestion infrastructure, and workers](docs/stage3/01_local_setup.md)
3. [Local embedding model, model digest, and search index](docs/stage4/01_local_setup.md)

There is no default web-admin password or public signup. Bootstrap the admin once;
existing installations should reuse their accounts.

<details>
<summary>Development process commands</summary>

After configuring infrastructure, migrating the database, and initializing storage/indexes,
open four terminals at the repository root.

**API**

```powershell
.\.venv\Scripts\python.exe -m uvicorn backend.main:create_app --factory --host 127.0.0.1 --port 8000 --reload --loop asyncio --no-access-log --no-proxy-headers
```

**Worker**

```powershell
.\.venv\Scripts\python.exe -m celery -A backend.jobs.celery_app:app worker --pool=solo --concurrency=1 --loglevel=WARNING --without-gossip --without-mingle
```

**Dispatcher**

```powershell
.\.venv\Scripts\python.exe -m backend.jobs.dispatcher
```

**Frontend**

```powershell
npm.cmd run dev:web
```

Windows uses the Celery `solo` pool for local development. Restart these processes after
changing `.env`. The optional RAG diagnostics HTTP service is not required for this workflow.

</details>

| Interface | Local URL |
|---|---|
| Web application | http://127.0.0.1:3000 |
| Backend API documentation | http://127.0.0.1:8000/docs |

Sign in → create a notebook → upload a document → wait for extraction and indexing →
select sources → search and inspect evidence.

## Testing

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\ruff.exe check .
.\.venv\Scripts\mypy.exe
npm.cmd run test:web
npm.cmd run lint:web
npm.cmd run typecheck:web
npm.cmd run build:web
```

**Local validation snapshot — December 2026:**

| Suite | Result | Scope |
|---|---|---|
| Default Python suite | 168 passed, 10 skipped | Unit, API, parser, migration, authorization, and job-state tests; external-infrastructure and PostgreSQL-only cases are skipped in the default run. |
| Frontend | 43 passed | UI behavior, contracts, request handling, and evidence inspection. |
| Separate PostgreSQL regression suite | 125 passed | Includes concurrency and publication races; overlaps with the default suite. |
| Chrome end-to-end | 6 passed | Accounts, session handling, ingestion, and retrieval workflows. |

For real-service validation, the integration harness uses isolated PostgreSQL, Valkey,
object storage, and test indexes alongside a configured local model/Elasticsearch endpoint.
With the required Docker images available and Chrome installed:

```powershell
.\.venv\Scripts\python.exe scripts/smoke_stage4.py --regression --browser --browser-channel chrome
```

CI runs static checks, unit tests, builds, and ingestion/account integration workflows.
The model-backed retrieval harness is run separately. Tests and small synthetic retrieval
benchmarks are regression evidence, not a claim of production readiness or universal retrieval accuracy.

## Project structure

```text
frontend/   React application, typed API clients, UI tests, and browser tests
backend/    Feature-based FastAPI modules, persistence, jobs, and retrieval adapters
rag/        Document parser, retrieval-unit splitting, and rank fusion
shared/     Configuration, contracts, database utilities, health checks, and logging
infra/      Docker Compose, database migrations, and reverse-proxy examples
tests/      Python unit, API, migration, security-boundary, and recovery tests
scripts/    Development utilities, integration harnesses, and retrieval evaluation
docs/       Setup guides, implementation reports, test results, and design decisions
```

See [backend module organization](backend/README.md) for the service boundaries and conventions.

## Roadmap

- [x] Accounts, sessions, and private notebooks
- [x] Text-first uploads and asynchronous document processing
- [x] Local embeddings, hybrid retrieval, and evidence inspection
- [ ] Conversational answers grounded in selected sources
- [ ] Streaming, conversation history, and an interactive citation viewer
- [ ] Office documents, OCR, notes, and source-aware summaries
- [ ] Shared notebooks and expanded document-version lifecycle
- [ ] Production hardening, load/fault testing, and deployment

## Documentation

Detailed engineering reports and setup instructions are maintained in Vietnamese.

- [Current implementation overview](docs/stage4/00_implementation_report.md)
- [Retrieval API and authorization](docs/stage4/02_api_and_security.md)
- [Indexing lifecycle and operational limits](docs/stage4/04_indexing_and_limits.md)
- [Test results and retrieval evaluation](docs/stage4/03_test_report.md)
- [Ingestion architecture and worker invariants](docs/stage3/04_jobs_and_limits.md)
- [Accounts and notebook documentation](docs/stage2/README.md)

**Security and licensing:** Keep credentials and private documents out of Git.
Local loopback settings are not a production deployment configuration. Review dependency
licenses and deployment requirements, including document-processing and storage components,
before adopting the stack beyond local development.
