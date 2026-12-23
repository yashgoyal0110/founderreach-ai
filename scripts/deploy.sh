#!/usr/bin/env bash
set -euo pipefail

# ==============================================================================
# FounderReach AI - One-Command Idempotent Production Deployment Script
#
# Usage:
#   DOMAIN="outreach.example.com" \
#   GEMINI_API_KEY="AIza..." \
#   ADMIN_EMAIL="you@example.com" \
#   ADMIN_PASSWORD="StrongPassword123!" \
#   ADMIN_NAME="Your Name" \
#   ./scripts/deploy.sh
#
# Optional env vars:
#   FRONTEND_PORT=6060            (default: 6060)
#   BACKEND_PORT=6061             (default: 6061)
#   CONFIGURE_CADDY=true          (default: true if caddy is installed & DOMAIN != localhost)
#   GOOGLE_OAUTH_CLIENT_ID=""
#   GOOGLE_OAUTH_CLIENT_SECRET=""
#   MICROSOFT_OAUTH_CLIENT_ID=""
#   MICROSOFT_OAUTH_CLIENT_SECRET=""
# ==============================================================================

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

DOMAIN="${DOMAIN:-localhost}"
FRONTEND_PORT="${FRONTEND_PORT:-6060}"
BACKEND_PORT="${BACKEND_PORT:-6061}"
GEMINI_API_KEY="${GEMINI_API_KEY:-}"
ADMIN_EMAIL="${ADMIN_EMAIL:-admin@founderreach.app}"
ADMIN_PASSWORD="${ADMIN_PASSWORD:-ChangeMeAdmin123!}"
ADMIN_NAME="${ADMIN_NAME:-Platform Admin}"
CONFIGURE_CADDY="${CONFIGURE_CADDY:-auto}"

if [[ "$DOMAIN" == "localhost" || "$DOMAIN" == "127.0.0.1" ]]; then
  PUBLIC_URL="http://localhost:${FRONTEND_PORT}"
  API_PUBLIC_URL="http://localhost:${BACKEND_PORT}/api/v1"
  BACKEND_PUBLIC_URL="http://localhost:${BACKEND_PORT}"
  COOKIE_SECURE="false"
  USE_CADDY="false"
else
  PUBLIC_URL="https://${DOMAIN}"
  API_PUBLIC_URL="https://${DOMAIN}/api/v1"
  BACKEND_PUBLIC_URL="https://${DOMAIN}"
  COOKIE_SECURE="true"
  USE_CADDY="true"
fi

if [[ "$CONFIGURE_CADDY" == "false" ]]; then
  USE_CADDY="false"
fi

echo "==> Deploying FounderReach AI"
echo "    Public URL:    ${PUBLIC_URL}"
echo "    Frontend port: 127.0.0.1:${FRONTEND_PORT}"
echo "    Backend port:  127.0.0.1:${BACKEND_PORT}"

# Preserve existing secrets if .env already exists; generate strong ones otherwise
existing_val() {
  local key="$1"
  if [[ -f .env ]]; then
    grep -E "^${key}=" .env | head -n1 | cut -d= -f2- || true
  fi
}

gen_urlsafe() {
  python3 -c "import secrets; print(secrets.token_urlsafe($1))"
}

gen_fernet() {
  python3 -c "import base64, os; print(base64.urlsafe_b64encode(os.urandom(32)).decode())"
}

JWT_SECRET_KEY="$(existing_val JWT_SECRET_KEY)"
[[ -z "$JWT_SECRET_KEY" ]] && JWT_SECRET_KEY="$(gen_urlsafe 48)"

ENCRYPTION_MASTER_KEY="$(existing_val ENCRYPTION_MASTER_KEY)"
[[ -z "$ENCRYPTION_MASTER_KEY" ]] && ENCRYPTION_MASTER_KEY="$(gen_fernet)"

POSTGRES_PASSWORD="$(existing_val POSTGRES_PASSWORD)"
[[ -z "$POSTGRES_PASSWORD" ]] && POSTGRES_PASSWORD="$(gen_urlsafe 18)"

if [[ -z "$GEMINI_API_KEY" ]]; then
  GEMINI_API_KEY="$(existing_val GEMINI_API_KEY)"
fi

cat > .env <<EOF
APP_NAME="Kestrel"
ENVIRONMENT=production
DEBUG=false
ALLOW_PUBLIC_REGISTRATION=false
API_V1_PREFIX=/api/v1
BACKEND_URL=${BACKEND_PUBLIC_URL}
FRONTEND_URL=${PUBLIC_URL}
CORS_ORIGINS=${PUBLIC_URL},http://localhost:${FRONTEND_PORT},http://127.0.0.1:${FRONTEND_PORT}

FRONTEND_PORT=${FRONTEND_PORT}
BACKEND_PORT=${BACKEND_PORT}

JWT_SECRET_KEY=${JWT_SECRET_KEY}
JWT_ALGORITHM=HS256
ACCESS_TOKEN_EXPIRE_MINUTES=10080
REFRESH_TOKEN_EXPIRE_DAYS=30
COOKIE_SECURE=${COOKIE_SECURE}
COOKIE_SAMESITE=lax
ENCRYPTION_MASTER_KEY=${ENCRYPTION_MASTER_KEY}

POSTGRES_USER=outreach
POSTGRES_PASSWORD=${POSTGRES_PASSWORD}
POSTGRES_DB=outreach_platform
DATABASE_URL=postgresql+psycopg://outreach:${POSTGRES_PASSWORD}@postgres:5432/outreach_platform

REDIS_URL=redis://redis:6379/0
CELERY_BROKER_URL=redis://redis:6379/0
CELERY_RESULT_BACKEND=redis://redis:6379/1

STORAGE_BACKEND=local
LOCAL_STORAGE_PATH=/data/resumes
MAX_RESUME_UPLOAD_MB=10

GEMINI_API_KEY=${GEMINI_API_KEY}
GEMINI_DEFAULT_MODEL=gemini-3.8-flash
GEMINI_GENERATION_MODEL=gemini-3.8-flash
GEMINI_EVALUATION_MODEL=gemini-3.5-flash
GEMINI_RESEARCH_MODEL=deep-research-preview-04-2026
GEMINI_FALLBACK_MODEL=gemini-2.5-flash
GEMINI_TIMEOUT_SECONDS=60
GEMINI_MAX_RETRIES=3

GOOGLE_OAUTH_CLIENT_ID=${GOOGLE_OAUTH_CLIENT_ID:-}
GOOGLE_OAUTH_CLIENT_SECRET=${GOOGLE_OAUTH_CLIENT_SECRET:-}
GOOGLE_OAUTH_REDIRECT_URI=${BACKEND_PUBLIC_URL}/api/v1/integrations/gmail/callback

MICROSOFT_OAUTH_CLIENT_ID=${MICROSOFT_OAUTH_CLIENT_ID:-}
MICROSOFT_OAUTH_CLIENT_SECRET=${MICROSOFT_OAUTH_CLIENT_SECRET:-}
MICROSOFT_OAUTH_TENANT_ID=${MICROSOFT_OAUTH_TENANT_ID:-common}
MICROSOFT_OAUTH_REDIRECT_URI=${BACKEND_PUBLIC_URL}/api/v1/integrations/outlook/callback

SEED_ADMIN_EMAIL=${ADMIN_EMAIL}
SEED_ADMIN_PASSWORD=${ADMIN_PASSWORD}
SEED_ADMIN_NAME=${ADMIN_NAME}

RATE_LIMIT_REQUESTS_PER_MINUTE=180
DEFAULT_DAILY_OUTREACH_LIMIT=20
MAX_DAILY_OUTREACH_LIMIT=100
MAX_CONCURRENT_CAMPAIGNS_PER_USER=3
MAX_EMAIL_REGENERATION_ATTEMPTS=2

NEXT_PUBLIC_API_URL=${API_PUBLIC_URL}
EOF
chmod 600 .env
echo "==> Wrote .env (chmod 600)"

echo "==> Building and starting Docker Compose stack..."
docker compose up -d --build

if [[ "$USE_CADDY" == "true" ]] && command -v caddy >/dev/null 2>&1 && [[ -f /etc/caddy/Caddyfile ]]; then
  echo "==> Configuring Caddy reverse proxy for ${DOMAIN}..."
  if ! grep -q "${DOMAIN}" /etc/caddy/Caddyfile; then
    sudo tee -a /etc/caddy/Caddyfile >/dev/null <<CADDYEOF

${DOMAIN} {
	encode zstd gzip

	@backend path /api/* /health /docs /docs/* /redoc /openapi.json
	handle @backend {
		reverse_proxy 127.0.0.1:${BACKEND_PORT}
	}

	handle {
		reverse_proxy 127.0.0.1:${FRONTEND_PORT}
	}
}
CADDYEOF
    sudo caddy validate --config /etc/caddy/Caddyfile
    sudo systemctl reload caddy
  else
    echo "    Caddy block for ${DOMAIN} already present."
  fi
fi

echo "==> Waiting for backend health check..."
for i in $(seq 1 30); do
  if curl -sf "http://127.0.0.1:${BACKEND_PORT}/health" >/dev/null 2>&1; then
    break
  fi
  sleep 2
done

echo "==> Health response:"
curl -sf "http://127.0.0.1:${BACKEND_PORT}/health" && echo ""
echo "==> Container status:"
docker compose ps
echo "==> Deployment complete! Open: ${PUBLIC_URL}"
