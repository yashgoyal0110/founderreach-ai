# FounderReach AI — Multi-Tenant AI Founder Outreach Platform

A production-ready, multi-tenant, resume-agnostic, user-agnostic SaaS platform that discovers startups, researches them with verifiable source URLs, identifies decision-makers, evaluates candidate fit, writes natural personalized emails, audits them with deterministic + AI rules, and sends through each user's own email account only after explicit authorization.

See [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) for the complete technical architecture and [`DEPLOY.md`](DEPLOY.md) for one-prompt / one-command production deployment.

---

## Core Capabilities

- **Strict Multi-Tenant Isolation & RBAC**: Every user gets an isolated `Workspace`. Session-derived identity (`JWT` HTTP-only cookies + Bearer) enforces workspace scoping on every query. Super Admins manage Gemini config, versioned writing policies, and platform health without accessing private user resumes, emails, or OAuth tokens.
- **Universal Resume Intelligence**: Accepts PDF and DOCX uploads, validates magic bytes & scans active scripts, stores originals in S3/MinIO, parses structured `CandidateProfile` versions via Gemini (distinguishing explicit vs inferred skills), and supports manual edits.
- **Natural-Language Campaign Interpreter**: Converts a single natural-language prompt into a validated `CampaignConfig` without silently inventing preferences.
- **Centralized Gemini Orchestration & 6-Agent Pipeline**:
  1. Company Discovery Agent (Google Search grounding + domain deduplication)
  2. Company Research Agent (SSRF-safe web fetching + untrusted-data prompt-injection isolation + `company_evidence` source URLs)
  3. Founder & Decision-Maker Agent (verifiable contacts; never marks guessed emails as verified)
  4. Candidate Matching Agent (evidence-backed `fit_score` + skill/project overlap + gaps)
  5. Email Writing Agent (70–130 words, natural tone, zero em dashes, zero generic filler)
  6. Hybrid Deterministic + LLM Quality Auditor (bounded retries, then routes to `MANUAL_REVIEW`)
- **Real Email Integrations & Safeguards**: Gmail OAuth 2.0, Microsoft Graph Outlook OAuth 2.0, and custom SMTP/IMAP with Fernet encryption at rest, explicit approval enforcement, daily sending limits, duplicate-send prevention, reply tracking, and automatic follow-up cancellation upon reply or opt-out.

---

## Quick Start (Docker Compose)

1. **Configure environment variables**:
   ```bash
   cp .env.example .env
   ```
   Set at minimum:
   - `JWT_SECRET_KEY` and `ENCRYPTION_MASTER_KEY` (strong random secrets)
   - `GEMINI_API_KEY` (or configure it later in the Super Admin dashboard at `/admin`)
   - Optional OAuth credentials for Gmail (`GOOGLE_OAUTH_CLIENT_ID`, `GOOGLE_OAUTH_CLIENT_SECRET`) and Outlook (`MICROSOFT_OAUTH_CLIENT_ID`, `MICROSOFT_OAUTH_CLIENT_SECRET`). When omitted, the UI displays an explicit **Config Required** banner instead of faking connections.

2. **Start the full stack**:
   ```bash
   docker compose up --build
   ```
   Services started:
   - **Frontend**: `http://localhost:3000`
   - **Backend API & OpenAPI Docs**: `http://localhost:8000` (`/docs`, `/health`)
   - **PostgreSQL 16**: `localhost:5432`
   - **Redis 7**: `localhost:6379`
   - **MinIO Console**: `http://localhost:9001`
   - **Celery Worker & Beat**: background campaign execution, reply polling, follow-ups, stalled-job recovery

3. **Default Bootstrap Super Admin** (configured via `.env` `SEED_ADMIN_*`):
   - Email: `admin@founderreach.app`
   - Password: `ChangeMeAdmin123!` (change immediately in production)

---

## Local Development (Without Docker)

### Backend
```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
alembic upgrade head
python -m app.scripts.seed
uvicorn app.main:app --reload --port 8000
# In separate terminals (with Redis running):
celery -A app.workers.celery_app:celery_app worker --loglevel=info
celery -A app.workers.celery_app:celery_app beat --loglevel=info
```

### Frontend
```bash
cd frontend
npm install
npm run dev
```

---

## Running Tests

### Backend (Pytest + AI Evaluation Suite)
```bash
cd backend
.venv/bin/pytest -v
```
Covers authentication, multi-tenant isolation, RBAC privacy boundary, resume upload/security/versioning, campaign interpretation, Gemini retries/fallback, evidence enforcement, deterministic writing-policy regression tests (em dashes, banned phrases, word counts, duplicates), approval-gated sending, follow-up cancellation on reply/opt-out, stalled job recovery, and 2-user isolated E2E workflows.

### Frontend (Vitest + TypeScript Build)
```bash
cd frontend
npm test
npm run build
```

---

## Production Deployment Checklist

- Generate cryptographically strong `JWT_SECRET_KEY` and `ENCRYPTION_MASTER_KEY` and store them in your secret manager.
- Set `ENVIRONMENT=production`, `COOKIE_SECURE=true`, and exact `CORS_ORIGINS` / `FRONTEND_URL` / `BACKEND_URL` HTTPS URLs.
- Point `DATABASE_URL` to managed PostgreSQL with automated backups and run `alembic upgrade head` in release hooks.
- Point `STORAGE_BACKEND=s3` to AWS S3 / Cloudflare R2 with server-side encryption and attach ClamAV/ICAP scanning if required by compliance.
- Configure verified OAuth redirect URIs in Google Cloud Console and Microsoft Entra ID.
