from __future__ import annotations

import uuid
from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app.api.router import api_router
from app.core.config import get_settings
from app.core.database import SessionLocal
from app.core.logging import configure_logging, get_logger, request_id_ctx
from app.core.rate_limit import rate_limiter
from app.services.email_providers.gmail import is_gmail_configured
from app.services.email_providers.outlook import is_outlook_configured
from app.services.settings_service import get_gemini_runtime_config

configure_logging()
logger = get_logger(__name__)
settings = get_settings()

app = FastAPI(
    title=settings.APP_NAME,
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-Request-ID"],
)


@app.middleware("http")
async def security_and_request_context_middleware(request: Request, call_next):
    req_id = request.headers.get("X-Request-ID") or uuid.uuid4().hex
    tok = request_id_ctx.set(req_id)
    try:
        # Global IP rate limit
        client_ip = request.client.host if request.client else "unknown"
        if request.url.path.startswith(settings.API_V1_PREFIX):
            allowed, remaining = rate_limiter.allow(
                f"ip:{client_ip}",
                limit=settings.RATE_LIMIT_REQUESTS_PER_MINUTE,
                window_seconds=60,
            )
            if not allowed:
                return JSONResponse(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    content={"detail": "Rate limit exceeded. Please slow down."},
                    headers={"X-Request-ID": req_id},
                )
        response = await call_next(request)
        response.headers["X-Request-ID"] = req_id
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        return response
    finally:
        request_id_ctx.reset(tok)


app.include_router(api_router, prefix=settings.API_V1_PREFIX)


@app.get("/health")
def health_check():
    db_ok = False
    gemini_configured = False
    try:
        db = SessionLocal()
        try:
            db.execute(text("SELECT 1"))
            db_ok = True
            gemini_configured = get_gemini_runtime_config(db)["api_key_configured"]
        finally:
            db.close()
    except Exception:
        db_ok = False
    return {
        "status": "ok" if db_ok else "degraded",
        "database": "connected" if db_ok else "unavailable",
        "integrations": {
            "gemini_configured": gemini_configured,
            "gmail_oauth_configured": is_gmail_configured(),
            "outlook_oauth_configured": is_outlook_configured(),
        },
    }
