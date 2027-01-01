from __future__ import annotations

from datetime import datetime, timedelta, timezone
from email.utils import parseaddr
import re
import uuid
from typing import Any, Literal

from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.rate_limit import rate_limiter
from app.core.security import sha256_hex
from app.models.auth import User, Workspace
from app.models.campaign import Campaign
from app.models.delivery import EmailReply, Followup, SentEmail, SuppressionEntry
from app.models.email_integration import EmailIntegration
from app.services.agents.deterministic_validator import EM_DASH_PATTERN, count_words
from app.services.agents.email_formatter import (
    NEXT_WEEK_RE,
    ensure_resume_tracking_in_body,
    replace_resume_link_in_body,
    validate_email_layout,
)
from app.services.audit_service import record_audit_log
from app.services.email_enrichment import check_domain_has_mx
from app.services.email_providers.base import EmailProviderError
from app.services.email_providers.factory import get_email_provider_client
from app.services.email_providers.smtp import CONSUMER_DOMAINS
from app.services.gmail_limits import (
    BOUNCE_GUARD_MAX_RATE,
    BOUNCE_GUARD_MIN_BOUNCES_24H,
    SAFE_HOURLY_SEND_CAP,
    SAFE_PER_MINUTE_SEND_CAP,
    check_mailbox_send_safety,
    count_mailbox_attempts_in_window,
    effective_mailbox_24h_cap,
    trip_smtp_quota_cooldown,
)
from app.services.prior_outreach import build_workspace_prior_sent_lookup, compute_prior_sent_flags
from app.services.settings_service import get_active_writing_policy

EMAIL_REGEX = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,24}$")
ROLE_LOCALS = {
    "careers", "hiring", "jobs", "talent", "recruiting", "hr", "people",
    "info", "hello", "contact", "team", "support",
}
MAX_ENVELOPE_RECIPIENTS = 25
DIRECT_CAMPAIGN_NAME = "Direct & Custom Emails"


class CustomEmailPreflightRequest(BaseModel):
    integration_id: str
    to_emails: list[str] = Field(default_factory=list)
    cc_emails: list[str] = Field(default_factory=list)
    bcc_emails: list[str] = Field(default_factory=list)
    subject: str = ""
    body: str = ""
    delivery_mode: Literal["single_message", "individual_1_to_1"] = "single_message"
    include_resume_link: bool = False
    resume_link_url: str | None = None
    resume_link_params: str | None = None
    override_suppression: bool = False


class CustomEmailSendRequest(CustomEmailPreflightRequest):
    sender_display_name: str | None = None
    reply_to_email: str | None = None
    reply_to_sent_email_id: str | None = None
    in_reply_to_message_id: str | None = None
    references_header: str | None = None
    thread_id: str | None = None
    schedule_followups: bool = False
    followup_delay_days: int = Field(default=4, ge=1, le=21)
    max_followups: int = Field(default=1, ge=1, le=3)


def parse_recipient_tokens(raw_items: list[str]) -> list[dict[str, str]]:
    out: list[dict[str, str]] = []
    seen: set[str] = set()
    for raw in raw_items or []:
        for chunk in re.split(r"[,;\n]+", raw or ""):
            token = chunk.strip()
            if not token:
                continue
            disp, addr = parseaddr(token)
            clean_addr = (addr or token).strip().lower()
            key = clean_addr or token.lower()
            if key in seen:
                continue
            seen.add(key)
            out.append({"raw": token, "display_name": (disp or "").strip(), "email": clean_addr})
    return out


def mailbox_health_snapshot(db: Session, integration: EmailIntegration, owner: User | None) -> dict[str, Any]:
    sender = (integration.email_address or "").strip().lower()
    user_limit = owner.daily_send_limit if owner else 45
    cap_24h = effective_mailbox_24h_cap(integration, user_limit, None)
    used_24h, bounced_24h = count_mailbox_attempts_in_window(
        db,
        workspace_id=integration.workspace_id,
        sender_email=sender,
        user_id=integration.user_id,
        window=timedelta(hours=24),
    )
    used_1h, _ = count_mailbox_attempts_in_window(
        db, workspace_id=integration.workspace_id, sender_email=sender, window=timedelta(hours=1)
    )
    used_1m, _ = count_mailbox_attempts_in_window(
        db, workspace_id=integration.workspace_id, sender_email=sender, window=timedelta(minutes=1)
    )
    cooldown_active = rate_limiter.is_locked(f"smtp_quota_cd:{sender}")
    bounce_guard_active = (
        bounced_24h >= BOUNCE_GUARD_MIN_BOUNCES_24H
        and used_24h > 0
        and (bounced_24h / used_24h) >= BOUNCE_GUARD_MAX_RATE
    )
    return {
        "used_24h": used_24h,
        "cap_24h": cap_24h,
        "remaining_24h": max(0, cap_24h - used_24h),
        "bounced_24h": bounced_24h,
        "used_1h": used_1h,
        "cap_1h": SAFE_HOURLY_SEND_CAP,
        "remaining_1h": max(0, SAFE_HOURLY_SEND_CAP - used_1h),
        "used_1m": used_1m,
        "cap_1m": SAFE_PER_MINUTE_SEND_CAP,
        "cooldown_active": cooldown_active,
        "bounce_guard_active": bounce_guard_active,
    }


def list_compose_accounts_data(db: Session) -> dict[str, Any]:
    rows = db.execute(
        select(EmailIntegration)
        .where(EmailIntegration.deleted_at.is_(None))
        .order_by(EmailIntegration.is_default.desc(), EmailIntegration.created_at.asc())
    ).scalars().all()

    accounts: list[dict[str, Any]] = []
    for integ in rows:
        owner = db.get(User, integ.user_id)
        ws = db.get(Workspace, integ.workspace_id)
        health = mailbox_health_snapshot(db, integ, owner)
        accounts.append({
            "id": integ.id,
            "workspace_id": integ.workspace_id,
            "workspace_name": ws.name if ws else "",
            "user_id": integ.user_id,
            "owner_name": owner.full_name if owner else "",
            "owner_email": owner.email if owner else "",
            "email_address": integ.email_address,
            "provider": integ.provider,
            "status": integ.status,
            "is_default": integ.is_default,
            **health,
        })

    recent_replies = db.execute(
        select(EmailReply).order_by(EmailReply.received_at.desc()).limit(25)
    ).scalars().all()
    recent_threads: list[dict[str, Any]] = []
    seen_sent_ids: set[str] = set()
    for rep in recent_replies:
        orig = db.get(SentEmail, rep.sent_email_id)
        if not orig or orig.id in seen_sent_ids:
            continue
        seen_sent_ids.add(orig.id)
        subj = orig.subject if orig.subject.lower().startswith("re:") else f"Re: {orig.subject}"
        refs_parts = [p for p in [orig.provider_message_id, rep.provider_message_id] if p]
        recent_threads.append({
            "sent_email_id": orig.id,
            "integration_id": orig.email_integration_id,
            "sender_email": orig.sender_email,
            "recipient_email": rep.sender_email or orig.recipient_email,
            "subject": subj,
            "in_reply_to_message_id": rep.provider_message_id or orig.provider_message_id,
            "references_header": " ".join(dict.fromkeys(refs_parts)),
            "thread_id": rep.provider_thread_id or orig.provider_thread_id,
            "last_snippet": (rep.body_snippet or "")[:160],
            "sentiment": rep.sentiment,
            "updated_at": rep.received_at,
        })

    recent_sends = db.execute(
        select(SentEmail)
        .where(SentEmail.delivery_status == "sent")
        .order_by(SentEmail.sent_at.desc())
        .limit(20)
    ).scalars().all()
    for s in recent_sends:
        if s.id in seen_sent_ids:
            continue
        seen_sent_ids.add(s.id)
        subj = s.subject if s.subject.lower().startswith("re:") else f"Re: {s.subject}"
        recent_threads.append({
            "sent_email_id": s.id,
            "integration_id": s.email_integration_id,
            "sender_email": s.sender_email,
            "recipient_email": s.recipient_email,
            "subject": subj,
            "in_reply_to_message_id": s.provider_message_id,
            "references_header": s.provider_message_id or "",
            "thread_id": s.provider_thread_id,
            "last_snippet": (s.body or "")[:140],
            "sentiment": "sent",
            "updated_at": s.sent_at,
        })

    direct_camp_ids = set(
        db.execute(select(Campaign.id).where(Campaign.name == DIRECT_CAMPAIGN_NAME)).scalars().all()
    )
    custom_rows = (
        db.execute(
            select(SentEmail)
            .where(SentEmail.campaign_id.in_(direct_camp_ids))
            .order_by(SentEmail.sent_at.desc())
            .limit(15)
        ).scalars().all()
        if direct_camp_ids
        else []
    )
    recent_custom_sends = [
        {
            "id": r.id,
            "sender_email": r.sender_email,
            "recipient_email": r.recipient_email,
            "subject": r.subject,
            "delivery_status": r.delivery_status,
            "provider_message_id": r.provider_message_id,
            "sent_at": r.sent_at,
        }
        for r in custom_rows
    ]
    return {
        "accounts": accounts,
        "recent_threads": recent_threads[:30],
        "recent_custom_sends": recent_custom_sends,
    }

def _check_single_recipient(
    db: Session,
    *,
    field_name: str,
    item: dict[str, str],
    integration: EmailIntegration | None,
    prior_lookup: dict[str, Any],
    mx_cache: dict[str, bool],
    override_suppression: bool,
    blockers: list[str],
    warnings: list[str],
) -> dict[str, Any]:
    addr = item["email"]
    notes: list[str] = []
    syntax_valid = bool(EMAIL_REGEX.match(addr))
    domain = addr.split("@")[-1] if "@" in addr else ""
    local = addr.split("@")[0].split("+")[0] if "@" in addr else ""

    if not syntax_valid:
        mx_valid = False
        notes.append("Invalid email address format.")
        blockers.append(f"Invalid email syntax in {field_name.upper()}: '{item['raw']}'.")
    else:
        if domain not in mx_cache:
            mx_cache[domain] = bool(check_domain_has_mx(domain))
        mx_valid = mx_cache[domain]
        if not mx_valid:
            notes.append(f"Domain '{domain}' has no valid mail server (MX record).")
            blockers.append(f"Domain '{domain}' ({addr}) has no valid MX mail server.")

    suppressed_row = None
    if syntax_valid and integration is not None:
        suppressed_row = db.execute(
            select(SuppressionEntry).where(
                SuppressionEntry.workspace_id == integration.workspace_id,
                func.lower(SuppressionEntry.email) == addr,
            )
        ).scalar_one_or_none()
    if suppressed_row is None and syntax_valid:
        suppressed_row = db.execute(
            select(SuppressionEntry).where(func.lower(SuppressionEntry.email) == addr)
        ).scalars().first()

    bounce_row = (
        db.execute(
            select(SentEmail)
            .where(func.lower(SentEmail.recipient_email) == addr, SentEmail.delivery_status == "bounced")
            .order_by(SentEmail.sent_at.desc())
        ).scalars().first()
        if syntax_valid
        else None
    )
    suppressed = suppressed_row is not None
    suppression_reason = suppressed_row.reason if suppressed_row else None
    previously_bounced = bounce_row is not None
    bounce_diag = (bounce_row.error_message or "")[:160] if bounce_row else None

    if (suppressed or previously_bounced) and not override_suppression:
        why = f"suppressed ({suppression_reason})" if suppressed else "previously hard-bounced"
        notes.append(f"Blocked: {why}. Enable 'Override suppression' only if verified.")
        blockers.append(f"Recipient {addr} is {why}.")
    elif suppressed or previously_bounced:
        notes.append("Suppression override enabled by Super Admin.")
        warnings.append(f"Sending to previously suppressed/bounced recipient {addr} via explicit override.")

    prior = compute_prior_sent_flags(
        prior_lookup,
        company_domain=domain if domain and domain not in CONSUMER_DOMAINS else None,
        contact_email=addr if syntax_valid else None,
        contact_name=item["display_name"] or None,
    )
    if prior["previously_sent_to_person"]:
        cnt = prior["previously_sent_to_person_count"]
        notes.append(f"Previously emailed {cnt}x in this workspace.")
        warnings.append(f"{addr} was previously emailed ({cnt}x) in this workspace.")
    elif prior["previously_sent_to_company"]:
        notes.append(f"Another contact at {domain} was emailed ({prior['previously_sent_to_company_count']}x).")

    is_role_inbox = local in ROLE_LOCALS
    if is_role_inbox:
        notes.append("Role/shared inbox address.")

    status_label = (
        "blocked"
        if (not syntax_valid or not mx_valid or ((suppressed or previously_bounced) and not override_suppression))
        else "warning"
        if (suppressed or previously_bounced or prior["previously_sent_to_person"] or is_role_inbox)
        else "ok"
    )
    return {
        "field": field_name, "raw": item["raw"], "display_name": item["display_name"],
        "email": addr, "domain": domain, "syntax_valid": syntax_valid, "mx_valid": mx_valid,
        "suppressed": suppressed, "suppression_reason": suppression_reason,
        "previously_bounced": previously_bounced, "bounce_diagnostic": bounce_diag,
        "previously_sent_to_person": prior["previously_sent_to_person"],
        "previously_sent_to_person_count": prior["previously_sent_to_person_count"],
        "previously_sent_to_company": prior["previously_sent_to_company"],
        "previously_sent_to_company_count": prior["previously_sent_to_company_count"],
        "is_role_inbox": is_role_inbox, "status": status_label, "notes": notes,
    }


def evaluate_custom_email_preflight(
    db: Session, payload: CustomEmailPreflightRequest
) -> tuple[EmailIntegration | None, User | None, dict[str, Any]]:
    integration = db.execute(
        select(EmailIntegration).where(
            EmailIntegration.id == payload.integration_id,
            EmailIntegration.deleted_at.is_(None),
        )
    ).scalar_one_or_none()

    blockers: list[str] = []
    warnings: list[str] = []
    owner: User | None = db.get(User, integration.user_id) if integration else None

    if integration is None:
        blockers.append("Select a valid From email account.")
        mailbox_info: dict[str, Any] = {"quota_ok": False, "quota_error": "Missing sender account."}
    else:
        if integration.status != "connected":
            blockers.append(f"Mailbox {integration.email_address} is '{integration.status}'. Reconnect before sending.")
        mailbox_info = {
            "integration_id": integration.id,
            "email_address": integration.email_address,
            "owner_name": owner.full_name if owner else "",
            "provider": integration.provider,
            "status": integration.status,
            **mailbox_health_snapshot(db, integration, owner),
        }

    to_parsed = parse_recipient_tokens(payload.to_emails)
    cc_parsed = parse_recipient_tokens(payload.cc_emails)
    bcc_parsed = parse_recipient_tokens(payload.bcc_emails)

    if not to_parsed:
        blockers.append("Add at least one 'To' recipient email address.")
    if payload.delivery_mode == "individual_1_to_1" and (cc_parsed or bcc_parsed) and len(to_parsed) > 1:
        warnings.append("Cc/Bcc will be copied on each individual 1-to-1 message.")

    total_envelope = len(to_parsed) + len(cc_parsed) + len(bcc_parsed)
    if total_envelope > MAX_ENVELOPE_RECIPIENTS:
        blockers.append(
            f"Too many recipients ({total_envelope}); keep total To/Cc/Bcc at {MAX_ENVELOPE_RECIPIENTS} or fewer."
        )

    prior_lookup = (
        build_workspace_prior_sent_lookup(db, integration.workspace_id)
        if integration is not None
        else {"by_email": {}, "by_domain": {}, "by_person_domain": {}}
    )
    mx_cache: dict[str, bool] = {}
    tagged = (
        [("to", item) for item in to_parsed]
        + [("cc", item) for item in cc_parsed]
        + [("bcc", item) for item in bcc_parsed]
    )
    recipient_checks = [
        _check_single_recipient(
            db,
            field_name=f_name,
            item=it,
            integration=integration,
            prior_lookup=prior_lookup,
            mx_cache=mx_cache,
            override_suppression=payload.override_suppression,
            blockers=blockers,
            warnings=warnings,
        )
        for f_name, it in tagged
    ]

    required_sends = max(1, len(to_parsed)) if payload.delivery_mode == "individual_1_to_1" else 1
    if integration is not None and integration.status == "connected":
        try:
            check_mailbox_send_safety(
                db,
                workspace_id=integration.workspace_id,
                user_id=integration.user_id,
                integration=integration,
                user_daily_limit=owner.daily_send_limit if owner else 45,
                campaign_daily_limit=None,
                batch_size=required_sends,
                recipient_verification_status="verified",
            )
            mailbox_info["quota_ok"] = True
            mailbox_info["quota_error"] = None
        except ValueError as exc:
            mailbox_info["quota_ok"] = False
            mailbox_info["quota_error"] = str(exc)
            blockers.append(str(exc))
        mailbox_info["required_sends"] = required_sends

    subj = (payload.subject or "").strip()
    body = (payload.body or "").strip()
    if not subj:
        blockers.append("Subject line is required.")
    if not body:
        blockers.append("Email body cannot be empty.")
    if payload.include_resume_link and not (payload.resume_link_url or "").strip():
        blockers.append("Provide a valid Resume URL or uncheck 'Append tracked resume link'.")

    policy = get_active_writing_policy(db)
    full_text = f"{subj}\n{body}"
    has_em_dash = bool(EM_DASH_PATTERN.search(full_text))
    has_next_week = bool(NEXT_WEEK_RE.search(full_text))
    wc = count_words(body)
    layout_notes = validate_email_layout(body) if body else []
    forbidden_found = [p for p in (policy.get("forbidden_phrases") or []) if p and p.lower() in full_text.lower()]
    links = re.findall(r"https?://\S+", body)

    if has_em_dash:
        warnings.append("Contains an em-dash or double-hyphen (click Auto-Format or edit if unwanted).")
    if has_next_week:
        warnings.append("Contains 'next week' scheduling phrasing (Auto-Format can soften phrasing).")
    for ph in forbidden_found:
        warnings.append(f"Contains cold-email cliché phrase: '{ph}'.")
    if len(links) > 3:
        warnings.append(f"Contains {len(links)} links; >2-3 links can increase Gmail spam filtering.")

    report = {
        "can_send": len(blockers) == 0,
        "blockers": blockers,
        "warnings": warnings,
        "mailbox": mailbox_info,
        "recipients": recipient_checks,
        "content": {
            "word_count": wc,
            "char_count": len(body),
            "subject_ok": bool(subj),
            "body_ok": bool(body),
            "has_em_dash": has_em_dash,
            "has_next_week": has_next_week,
            "forbidden_phrases_found": forbidden_found,
            "layout_notes": layout_notes,
            "links_count": len(links),
            "has_resume_tracking": bool(re.search(r"[?&]v=cm-[a-z0-9]{4,8}\b", body, re.IGNORECASE)),
        },
    }
    return integration, owner, report


def _get_or_create_direct_campaign(db: Session, *, workspace_id: str, user_id: str, integration_id: str) -> Campaign:
    camp = db.execute(
        select(Campaign).where(
            Campaign.workspace_id == workspace_id,
            Campaign.name == DIRECT_CAMPAIGN_NAME,
            Campaign.deleted_at.is_(None),
        )
    ).scalars().first()
    if camp is not None:
        return camp
    now = datetime.now(timezone.utc)
    camp = Campaign(
        workspace_id=workspace_id,
        user_id=user_id,
        name=DIRECT_CAMPAIGN_NAME,
        natural_language_prompt="Direct & custom 1-to-1 emails sent via Super Admin Composer.",
        email_integration_id=integration_id,
        status="COMPLETED",
        progress_percent=100,
        followups_enabled=False,
        max_followups=0,
        daily_limit=45,
        target_company_count=1,
        started_at=now,
        completed_at=now,
    )
    db.add(camp)
    db.flush()
    return camp


def _next_sequence_step(db: Session, *, workspace_id: str, campaign_id: str, recipient_email: str) -> int:
    max_step = db.execute(
        select(func.max(SentEmail.sequence_step)).where(
            SentEmail.workspace_id == workspace_id,
            SentEmail.campaign_id == campaign_id,
            func.lower(SentEmail.recipient_email) == recipient_email.strip().lower(),
        )
    ).scalar()
    return int(max_step) + 1 if max_step is not None else 0


def _schedule_custom_followups(
    db: Session,
    *,
    sent_rows: list[SentEmail],
    subject: str,
    now: datetime,
    delay_days: int,
    max_followups: int,
) -> None:
    for s_row in sent_rows:
        for step_num in range(1, max_followups + 1):
            fu_subj = subject if subject.lower().startswith("re:") else f"Re: {subject}"
            fu_body = (
                "Following up briefly on my note below in case it got buried. Happy to chat whenever convenient."
                if step_num == 1
                else "Circling back one final time on my earlier note. No worries at all if timing is not right."
            )
            db.add(
                Followup(
                    workspace_id=s_row.workspace_id,
                    user_id=s_row.user_id,
                    campaign_id=s_row.campaign_id,
                    sent_email_id=s_row.id,
                    step_number=step_num,
                    subject=fu_subj,
                    body=fu_body,
                    scheduled_for=now + timedelta(days=delay_days * step_num),
                    status="scheduled",
                )
            )


def execute_custom_email_send(
    db: Session, *, payload: CustomEmailSendRequest, actor_user_id: str
) -> dict[str, Any]:
    integration, owner, report = evaluate_custom_email_preflight(db, payload)
    if not report["can_send"] or integration is None:
        raise ValueError("; ".join(report["blockers"]) or "Pre-send safety checks failed.")

    to_parsed = parse_recipient_tokens(payload.to_emails)
    cc_list = [x["email"] for x in parse_recipient_tokens(payload.cc_emails)]
    bcc_list = [x["email"] for x in parse_recipient_tokens(payload.bcc_emails)]

    subject = payload.subject.strip()
    final_body = payload.body.strip()
    if payload.include_resume_link and payload.resume_link_url and payload.resume_link_url.strip():
        raw_url = payload.resume_link_url.strip()
        if raw_url in final_body or re.search(r"^Resume:\s*\S+\s*$", final_body, flags=re.MULTILINE):
            final_body = ensure_resume_tracking_in_body(final_body, raw_url, extra_params=payload.resume_link_params)
        else:
            final_body = replace_resume_link_in_body(final_body, raw_url, extra_params=payload.resume_link_params)

    parent_sent: SentEmail | None = db.get(SentEmail, payload.reply_to_sent_email_id) if payload.reply_to_sent_email_id else None
    if parent_sent and parent_sent.workspace_id == integration.workspace_id:
        campaign_id = parent_sent.campaign_id
    else:
        campaign_id = _get_or_create_direct_campaign(
            db, workspace_id=integration.workspace_id, user_id=integration.user_id, integration_id=integration.id
        ).id

    in_reply_to = (payload.in_reply_to_message_id or "").strip() or (parent_sent.provider_message_id if parent_sent else None)
    refs_header = (payload.references_header or "").strip() or in_reply_to
    thread_id = (payload.thread_id or "").strip() or (parent_sent.provider_thread_id if parent_sent else None)
    display_name = (
        payload.sender_display_name.strip()
        if payload.sender_display_name is not None and payload.sender_display_name.strip()
        else (owner.full_name if owner else None)
    )

    provider = get_email_provider_client(db, integration)
    sent_rows: list[SentEmail] = []
    now = datetime.now(timezone.utc)

    try:
        batches = (
            [([it["email"]], True) for it in to_parsed]
            if (payload.delivery_mode == "individual_1_to_1" and len(to_parsed) > 1)
            else ([([it["email"] for it in to_parsed], False)])
        )
        for to_addrs, regen_link in batches:
            body_out = (
                replace_resume_link_in_body(payload.body.strip(), payload.resume_link_url.strip(), extra_params=payload.resume_link_params)
                if (regen_link and payload.include_resume_link and payload.resume_link_url and payload.resume_link_url.strip())
                else final_body
            )
            res = provider.send_email(
                sender_email=integration.email_address,
                sender_display_name=display_name,
                recipient_email=", ".join(to_addrs),
                cc_emails=cc_list or None,
                bcc_emails=bcc_list or None,
                reply_to_email=payload.reply_to_email,
                subject=subject,
                body=body_out,
                thread_id=thread_id,
                in_reply_to_message_id=in_reply_to,
                references_header=refs_header,
            )
            primary_recip = to_addrs[0]
            step = _next_sequence_step(
                db, workspace_id=integration.workspace_id, campaign_id=campaign_id, recipient_email=primary_recip
            )
            row = SentEmail(
                workspace_id=integration.workspace_id, user_id=integration.user_id, campaign_id=campaign_id,
                email_integration_id=integration.id, sender_email=integration.email_address,
                recipient_email=primary_recip, subject=subject, body=body_out, sequence_step=step,
                idempotency_key=sha256_hex(f"admin-custom:{integration.id}:{primary_recip}:{uuid.uuid4().hex}"),
                provider=integration.provider, provider_message_id=res.provider_message_id,
                provider_thread_id=res.provider_thread_id or thread_id, delivery_status="sent", sent_at=now,
            )
            db.add(row)
            db.flush()
            sent_rows.append(row)

        if payload.schedule_followups:
            _schedule_custom_followups(
                db, sent_rows=sent_rows, subject=subject, now=now,
                delay_days=payload.followup_delay_days, max_followups=payload.max_followups,
            )

        record_audit_log(
            db, action="admin.custom_email_sent", resource_type="sent_email",
            resource_id=sent_rows[0].id if sent_rows else None,
            workspace_id=integration.workspace_id, actor_user_id=actor_user_id,
            details={
                "from": integration.email_address, "to": [x["email"] for x in to_parsed],
                "cc": cc_list, "bcc_count": len(bcc_list), "subject": subject[:120],
                "delivery_mode": payload.delivery_mode, "sent_count": len(sent_rows),
            },
        )
        db.commit()
    except EmailProviderError as exc:
        if exc.is_auth_error:
            integration.status = "expired"
            integration.last_error = str(exc)[:400]
        elif exc.is_quota_error:
            trip_smtp_quota_cooldown(integration.email_address)
            integration.last_error = str(exc)[:400]
        db.commit()
        raise

    return {
        "status": "sent",
        "sent_count": len(sent_rows),
        "sender_email": integration.email_address,
        "recipients": [x["email"] for x in to_parsed],
        "cc": cc_list,
        "bcc_count": len(bcc_list),
        "sent_email_ids": [r.id for r in sent_rows],
        "provider_message_ids": [r.provider_message_id for r in sent_rows],
        "warnings": report["warnings"],
    }

