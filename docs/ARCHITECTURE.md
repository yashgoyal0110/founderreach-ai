# Architecture: Multi-Tenant AI Founder Outreach Platform

## 1. System Overview

A multi-tenant, resume-agnostic, user-agnostic SaaS platform automating evidence-backed outreach to startup founders, CEOs, CTOs, engineering managers, hiring managers, and technical recruiters.

Structured as a **modular monolith** with asynchronous workers:
- **Frontend (`frontend/`)**: Next.js (App Router), TypeScript, Tailwind CSS, Lucide icons, React Hook Form + Zod. 16 authenticated and public pages with light/dark modes and explicit configuration-required banners when external credentials are absent.
- **Backend API (`backend/app/`)**: FastAPI, Pydantic v2, SQLAlchemy 2.0, Alembic. Enforces multi-tenant isolation, RBAC, deterministic validation, and `/api/v1/*` endpoints.
- **Background Workers (`backend/app/workers/`)**: Celery + Redis executing discovery, research, contact identification, matching, email generation, quality auditing, email sending, reply sync, follow-ups, and stalled-job recovery.
- **Persistence**:
  - **PostgreSQL 16**: Normalized multi-tenant relational schema (27+ tables) with UUID primary keys, foreign keys, indexes, unique deduplication constraints, and soft deletes.
  - **Redis 7**: Celery broker/result backend, rate limiting, and per-user concurrency control.
  - **S3-Compatible Storage (MinIO / AWS S3)**: Immutable raw PDF/DOCX resume storage with magic-byte validation, size bounds, malware-scan hook, and local storage fallback.
- **AI Orchestration**: Single centralized `GeminiService` using the `google-genai` SDK with admin-configured primary/fallback models, strict JSON Schema + Pydantic validation, Google Search grounding, URL Context, retries, rate-limit backoff, timeouts, and sanitized telemetry (`ai_requests`, `ai_usage`).

## 2. Multi-Tenant Isolation & Security

- Every user belongs to an isolated `Workspace` (`workspaces` + `memberships`).
- Every user-owned table carries `workspace_id` and `user_id` foreign keys.
- Identity and workspace are derived exclusively from the verified JWT session (`get_current_user`, `get_current_workspace`) — never from client-supplied user/workspace IDs.
- Cross-tenant resource lookups filter on `workspace_id == current_workspace.id` and return `404`.
- **RBAC**: `user` and `super_admin`. Admin endpoints manage Gemini settings, search settings, versioned writing policies/prompts, user account statuses, aggregate usage, job health, and audit logs. Admin endpoints never query private user resumes, email contents, or OAuth tokens.
- **Encryption at Rest**: OAuth tokens, SMTP credentials, and admin API keys are encrypted via Fernet (AES-128-CBC + HMAC-SHA256) using `ENCRYPTION_MASTER_KEY`.
- **Untrusted Input Defense**: Uploaded resumes and external web content are treated as untrusted data. `web_research.py` enforces SSRF protection (blocks private/loopback/link-local/metadata IPs), strips active markup, and wraps retrieved text in untrusted-data boundaries instructing Gemini to ignore embedded directives.

## 3. Campaign Workflow State Machine

```
PENDING -> DISCOVERY -> RESEARCH -> CONTACT_IDENTIFICATION -> MATCHING
        -> EMAIL_GENERATION -> QUALITY_CHECK -> AWAITING_APPROVAL
        -> APPROVED -> SENDING -> SENT -> REPLIED / FAILED / SUPPRESSED
```

Tasks are idempotent, pauseable, resumable, cancellable, and retryable with per-user concurrency caps.

## 4. Six-Agent Gemini Pipeline & Evidence Tracking

1. **Campaign Interpreter**: Natural-language prompt -> validated `CampaignConfig` without inventing preferences.
2. **Agent 1 — Company Discovery**: Discovers real startups via Gemini + Search grounding; deduplicates by normalized domain/name.
3. **Agent 2 — Company Research**: Extracts product, tech direction, stage, careers, and challenges. Every factual claim is persisted in `company_evidence` with `source_url`, `source_title`, `retrieved_at`, `extracted_claim`, and `verification_status` (`verified`, `unverified`, `unknown`).
4. **Agent 3 — Founder & Decision-Maker**: Finds founders/CEOs/CTOs/hiring leads with profile URLs and `contact_evidence`. Never marks guessed email patterns as `verified`.
5. **Agent 4 — Candidate Matching**: Compares locked `candidate_profile_version` against verified company research into an evidence-backed `fit_score` + skill/project/experience mapping + gaps.
6. **Agent 5 — Email Writer**: Produces concise (70–130 words), natural, specific outreach grounded strictly in verified company facts and explicit resume entries, obeying all global writing rules (zero em dashes, no generic filler).
7. **Agent 6 — Email Quality Auditor**:
   - **Deterministic Validator**: Checks em dashes (`—`, `--`), banned phrases, word count, required fields, source URLs, resume evidence refs, contact verification status, and duplicate hashes.
   - **LLM Auditor**: Scores accuracy, personalization, relevance, and style, identifying unsupported claims.
   - **Bounded Regeneration**: Retries at most 2–3 times with explicit feedback; otherwise routes to `manual_review`.

## 5. Email Sending, Replies & Follow-ups

- Real **Gmail API (OAuth 2.0)**, **Microsoft Graph Outlook (OAuth 2.0)**, and **SMTP/IMAP** providers.
- Sending requires explicit user `EmailApproval` (or explicitly authorized campaign-level auto-send with daily limits and passing audit).
- Duplicate-send prevention, `suppression_list` enforcement, thread-aware follow-ups, and automatic follow-up cancellation upon reply or opt-out.
