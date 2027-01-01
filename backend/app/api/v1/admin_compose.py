from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import AuthContext, require_super_admin
from app.core.database import get_db
from app.services.agents.email_formatter import normalize_email_layout
from app.services.custom_email_service import (
    CustomEmailPreflightRequest,
    CustomEmailSendRequest,
    evaluate_custom_email_preflight,
    execute_custom_email_send,
    list_compose_accounts_data,
)
from app.services.email_providers.base import EmailProviderError
from app.services.gemini_service import GeminiServiceError, gemini_service

router = APIRouter(prefix="/admin/compose", tags=["admin-compose"])


class CustomEmailAIAssistRequest(BaseModel):
    prompt: str = Field(..., min_length=3, max_length=1500)
    current_subject: str = ""
    current_body: str = ""
    recipient_name: str = ""
    sender_name: str = ""
    tone: str = "warm, concise, human"


class CustomEmailAIDraftSchema(BaseModel):
    subject: str
    body: str


class CustomEmailFormatRequest(BaseModel):
    body: str = ""
    recipient_name: str = ""
    sender_name: str = ""


@router.get("/accounts")
def list_compose_accounts(
    ctx: AuthContext = Depends(require_super_admin),
    db: Session = Depends(get_db),
):
    return list_compose_accounts_data(db)


@router.post("/preflight")
def preflight_custom_email(
    payload: CustomEmailPreflightRequest,
    ctx: AuthContext = Depends(require_super_admin),
    db: Session = Depends(get_db),
):
    _, _, report = evaluate_custom_email_preflight(db, payload)
    return report


@router.post("/format")
def format_custom_email(
    payload: CustomEmailFormatRequest,
    ctx: AuthContext = Depends(require_super_admin),
):
    cleaned = payload.body.replace("\u2014", ",").replace("\u2013", "-").replace("--", ",")
    formatted = normalize_email_layout(
        cleaned,
        recipient_name=payload.recipient_name,
        candidate_name=payload.sender_name or ctx.user.full_name,
    )
    return {"body": formatted}


@router.post("/ai-assist")
def ai_assist_custom_email(
    payload: CustomEmailAIAssistRequest,
    ctx: AuthContext = Depends(require_super_admin),
    db: Session = Depends(get_db),
):
    sys_inst = (
        "You are an executive technical email assistant helping draft or polish a 1-to-1 email.\n"
        "Rules: (1) Write naturally, warmly, and concisely like a real human engineer or founder. "
        "(2) Never use em dashes (—) or double hyphens (--), and never invent fake metrics. "
        "(3) Separate Salutation, Body paragraphs, and Closing signature with blank lines. "
        f"(4) Desired tone: {payload.tone}."
    )
    user_prompt = (
        f"Instruction: {payload.prompt.strip()}\n"
        f"Sender Name: {payload.sender_name or ctx.user.full_name}\n"
        f"Recipient Name: {payload.recipient_name or 'there'}\n"
        f"Current Subject (optional): {payload.current_subject}\n"
        f"Current Body (optional):\n{payload.current_body}\n"
    )
    try:
        drafted, _ = gemini_service.generate_structured(
            db,
            agent_name="admin_custom_email_assist",
            operation_type="generation",
            system_instruction=sys_inst,
            user_prompt=user_prompt,
            response_schema=CustomEmailAIDraftSchema,
            workspace_id=ctx.workspace.id,
            user_id=ctx.user.id,
            temperature=0.35,
            use_search_grounding=False,
        )
        clean_body = normalize_email_layout(
            drafted.body.replace("\u2014", ",").replace("\u2013", "-").replace("--", ","),
            recipient_name=payload.recipient_name,
            candidate_name=payload.sender_name or ctx.user.full_name,
        )
        db.commit()
        return {"subject": drafted.subject.strip(), "body": clean_body}
    except GeminiServiceError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.post("/send")
def send_custom_email(
    payload: CustomEmailSendRequest,
    ctx: AuthContext = Depends(require_super_admin),
    db: Session = Depends(get_db),
):
    try:
        return execute_custom_email_send(db, payload=payload, actor_user_id=ctx.user.id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except EmailProviderError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
