from __future__ import annotations

from fastapi import APIRouter

from app.api.v1 import (
    admin,
    admin_compose,
    analytics,
    auth,
    campaigns,
    drafts,
    integrations,
    leads,
    outreach,
    resumes,
)

api_router = APIRouter()
api_router.include_router(auth.router)
api_router.include_router(resumes.router)
api_router.include_router(integrations.router)
api_router.include_router(campaigns.router)
api_router.include_router(leads.router)
api_router.include_router(drafts.router)
api_router.include_router(outreach.router)
api_router.include_router(analytics.router)
api_router.include_router(admin.router)
api_router.include_router(admin_compose.router)
