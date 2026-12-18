# One-Prompt & Automated Deployment Guide (`DEPLOY.md`)

This guide allows any AI coding agent or engineer to deploy **FounderReach AI** from scratch in a single prompt or a single command.

---

## Option A: One-Prompt Deployment (For Any AI Coding Agent)

Paste this prompt into any coding agent on your target Linux VM (with Docker + Docker Compose installed):

> Clone `https://github.com/yashgoyal0110/founderreach-ai.git` into `~/founderreach-ai`, then deploy it using `./scripts/deploy.sh` with:
> - `DOMAIN="<your-domain-or-localhost>"` (e.g. `outreach.<server-ip>.sslip.io` or `outreach.yourdomain.com`)
> - `GEMINI_API_KEY="<your-gemini-api-key>"`
> - `ADMIN_EMAIL="<your-email>"`
> - `ADMIN_PASSWORD="<your-password>"`
> - `ADMIN_NAME="<your-name>"`
> - `FRONTEND_PORT=6060` and `BACKEND_PORT=6061` (adjust if already in use)
> Verify `/health`, login as the admin user, confirm Celery worker is connected to Redis, and report the live URL.

---

## Option B: One-Command Shell Deployment

### Prerequisites
- Docker Engine + Docker Compose v2 (`docker compose version`)
- Python 3 (for secure secret generation in `scripts/deploy.sh`)
- Optional: **Caddy** reverse proxy for automatic HTTPS (`apt install caddy`)

### 1. Clone & Deploy
```bash
git clone https://github.com/yashgoyal0110/founderreach-ai.git
cd founderreach-ai

DOMAIN="outreach.yourdomain.com" \
GEMINI_API_KEY="YOUR_GEMINI_API_KEY" \
ADMIN_EMAIL="you@example.com" \
ADMIN_PASSWORD="StrongPassword123!" \
ADMIN_NAME="Your Name" \
FRONTEND_PORT=6060 \
BACKEND_PORT=6061 \
./scripts/deploy.sh
```

For local-only deployment without a domain (HTTP on localhost):
```bash
DOMAIN="localhost" \
GEMINI_API_KEY="YOUR_GEMINI_API_KEY" \
ADMIN_EMAIL="you@example.com" \
ADMIN_PASSWORD="StrongPassword123!" \
./scripts/deploy.sh
```

What `scripts/deploy.sh` automatically performs:
1. Generates cryptographically secure `JWT_SECRET_KEY`, `ENCRYPTION_MASTER_KEY` (Fernet), and `POSTGRES_PASSWORD` (preserving existing secrets on re-runs).
2. Writes `.env` with `chmod 600`.
3. Builds and starts all 6 services (`postgres`, `redis`, `backend`, `worker`, `beat`, `frontend`).
4. Runs `alembic upgrade head` (creates all 28 PostgreSQL tables).
5. Runs `python -m app.scripts.seed` (idempotently creates default Gemini settings, global writing policy v1, and the Super Admin + personal workspace account).
6. Appends & validates a same-origin Caddy reverse-proxy block (if Caddy is installed and `DOMAIN != localhost`), routing `/api/*`, `/health`, `/docs`, `/redoc`, `/openapi.json` to the backend and all other paths to Next.js.

---

## Manual Reverse Proxy Templates (If Not Using Caddy)

### Nginx
```nginx
server {
    listen 443 ssl http2;
    server_name outreach.yourdomain.com;

    location ~ ^/(api|health|docs|redoc|openapi\.json) {
        proxy_pass http://127.0.0.1:6061;
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }

    location / {
        proxy_pass http://127.0.0.1:6060;
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
}
```

---

## Optional Integrations Configuration

### Gmail OAuth 2.0
1. Create Web OAuth credentials in Google Cloud Console and enable the **Gmail API**.
2. Add Authorized Redirect URI: `https://<DOMAIN>/api/v1/integrations/gmail/callback`.
3. Set `GOOGLE_OAUTH_CLIENT_ID` and `GOOGLE_OAUTH_CLIENT_SECRET` in `.env` and run `docker compose up -d backend worker`.

### Microsoft Outlook (Microsoft Graph OAuth 2.0)
1. Register an app in Microsoft Entra ID with delegated permissions: `offline_access`, `User.Read`, `Mail.Send`, `Mail.ReadWrite`.
2. Add Redirect URI: `https://<DOMAIN>/api/v1/integrations/outlook/callback`.
3. Set `MICROSOFT_OAUTH_CLIENT_ID`, `MICROSOFT_OAUTH_CLIENT_SECRET`, and `MICROSOFT_OAUTH_TENANT_ID` in `.env` and run `docker compose up -d backend worker`.

### AWS S3 / Cloudflare R2 Resume Storage
By default, resumes persist on the shared Docker volume `outreach_resumes:/data/resumes`. To switch to S3/R2:
```env
STORAGE_BACKEND=s3
S3_ENDPOINT_URL=https://<account>.r2.cloudflarestorage.com
S3_ACCESS_KEY=...
S3_SECRET_KEY=...
S3_BUCKET_NAME=outreach-resumes
S3_REGION=auto
```
Then run `docker compose up -d backend worker`.

---

## Post-Deployment Verification Checklist

```bash
# 1. All 6 containers healthy / running
docker compose ps

# 2. Backend & DB + Gemini key check
curl -sf https://<DOMAIN>/health

# 3. Celery worker connected to Redis
docker compose logs --tail=20 worker

# 4. Login check
curl -sf -X POST https://<DOMAIN>/api/v1/auth/login \
  -H "Content-Type: application/json" \
  -d '{"email":"<ADMIN_EMAIL>","password":"<ADMIN_PASSWORD>"}'
```
