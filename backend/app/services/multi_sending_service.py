from __future__ import annotations

import time
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import sha256_hex
from app.models.auth import User
from app.models.campaign import Campaign
from app.models.contact import CandidateMatch, Contact
from app.models.delivery import SentEmail
from app.models.draft import EmailApproval, EmailDraft
from app.models.research import Company, CompanyEvidence, CompanyResearch
from app.models.resume import CandidateProfileVersion
from app.services.agents.email_formatter import (
    ensure_resume_tracking_in_body,
    replace_resume_link_in_body,
    swap_email_salutation,
)
from app.services.agents.email_writer_agent import generate_personalized_email
from app.services.audit_service import record_audit_log
from app.services.campaign_engine import serialize_campaign_config
from app.services.email_enrichment import check_domain_has_mx
from app.services.email_providers.base import EmailProviderError
from app.services.email_providers.factory import get_email_provider_client
from app.services.gmail_limits import check_mailbox_send_safety, is_offline_test_host, trip_smtp_quota_cooldown
from app.services.sending_service import (
    SendingGuardError,
    _resolve_integration,
    is_email_suppressed,
    schedule_followups_for_sent_email,
)


def _load_ai_personalization_context(db: Session, campaign: Campaign, company: Company | None, draft: EmailDraft) -> dict | None:
    if not company or not draft.candidate_profile_version_id:
        return None
    pv = db.get(CandidateProfileVersion, draft.candidate_profile_version_id)
    if not pv or not pv.profile_data:
        return None
    res_row = db.execute(select(CompanyResearch).where(CompanyResearch.company_id == company.id)).scalar_one_or_none()
    ev_rows = db.execute(select(CompanyEvidence).where(CompanyEvidence.company_id == company.id)).scalars().all()
    m_row = db.execute(
        select(CandidateMatch).where(CandidateMatch.campaign_id == campaign.id, CandidateMatch.company_id == company.id)
    ).scalar_one_or_none()
    return {
        "profile": pv.profile_data,
        "cfg": serialize_campaign_config(campaign.config),
        "research": (
            {"summary": res_row.summary, "products": res_row.products, "technical_direction": res_row.technical_direction, "engineering_challenges": res_row.engineering_challenges}
            if res_row else {"summary": company.description}
        ),
        "evidence": [
            {"source_url": e.source_url, "source_title": e.source_title, "extracted_claim": e.extracted_claim, "category": e.category, "verification_status": e.verification_status}
            for e in ev_rows if e.verification_status == "verified"
        ],
        "match": (
            {"fit_score": m_row.fit_score, "matching_skills": m_row.matching_skills, "relevant_projects": m_row.relevant_projects, "experience_evidence": m_row.experience_evidence}
            if m_row else {}
        ),
    }



def _select_eligible_multi_recipients(
    db: Session, *, draft: EmailDraft, ordered_contacts: list[Contact],
) -> tuple[list[tuple[Contact, str]], list[dict[str, str]]]:
    already_sent_addrs = {
        (e or "").strip().lower()
        for e in db.execute(
            select(SentEmail.recipient_email).where(
                SentEmail.workspace_id == draft.workspace_id,
                SentEmail.campaign_id == draft.campaign_id,
                SentEmail.sequence_step == 0,
                SentEmail.delivery_status == "sent",
            )
        ).scalars().all()
    }
    eligible: list[tuple[Contact, str]] = []
    skipped: list[dict[str, str]] = []
    seen_emails: set[str] = set()
    for ct in ordered_contacts:
        rec = (ct.email or "").strip().lower()
        if not rec or "@" not in rec:
            skipped.append({"contact_id": ct.id, "contact_name": ct.full_name, "reason": "Missing email"})
        elif rec in seen_emails:
            skipped.append({"contact_id": ct.id, "contact_name": ct.full_name, "reason": f"Shares inbox {rec}"})
        elif rec in already_sent_addrs:
            skipped.append({"contact_id": ct.id, "contact_name": ct.full_name, "reason": "Already sent in this campaign"})
        elif is_email_suppressed(db, draft.workspace_id, rec):
            skipped.append({"contact_id": ct.id, "contact_name": ct.full_name, "reason": "Suppressed address"})
        elif not check_domain_has_mx(rec.split("@")[-1]):
            skipped.append({"contact_id": ct.id, "contact_name": ct.full_name, "reason": "Domain has no MX record"})
        else:
            seen_emails.add(rec)
            eligible.append((ct, rec))
    return eligible, skipped



def _build_personalized_copy_for_recipient(
    db: Session,
    *,
    idx: int,
    ct: Contact,
    recipient: str,
    draft: EmailDraft,
    campaign: Campaign,
    company_name: str,
    base_subject: str,
    base_body: str,
    ai_ctx: dict | None,
    actor_user_id: str,
) -> tuple[str, str]:
    person_subj = base_subject
    person_body = ""
    if ai_ctx and (ct.id != draft.contact_id or idx > 0):
        try:
            gen = generate_personalized_email(
                db, candidate_profile=ai_ctx["profile"], company_name=company_name,
                company_research=ai_ctx["research"], verified_evidence=ai_ctx["evidence"],
                decision_maker={"full_name": ct.full_name, "role_title": ct.role_title, "email": recipient, "email_verification_status": ct.email_verification_status},
                match_result=ai_ctx["match"], campaign_config=ai_ctx["cfg"],
                workspace_id=draft.workspace_id, user_id=actor_user_id, campaign_id=draft.campaign_id,
                resume_link_url=campaign.resume_link_url if campaign.include_resume_link else None,
                resume_link_params=campaign.resume_link_params if campaign.include_resume_link else None,
                campaign_prompt=campaign.natural_language_prompt or "",
            )
            person_subj = (gen.subject or base_subject).strip()[:300]
            person_body = gen.body.strip()
        except Exception:
            person_body = ""

    if not person_body:
        person_body = swap_email_salutation(base_body, recipient_name=ct.full_name, company_name=company_name, recipient_email=recipient)
        if campaign.include_resume_link and campaign.resume_link_url:
            person_body = (
                ensure_resume_tracking_in_body(person_body, campaign.resume_link_url, extra_params=campaign.resume_link_params)
                if idx == 0
                else replace_resume_link_in_body(person_body, campaign.resume_link_url, extra_params=campaign.resume_link_params)
            )
    return person_subj, person_body


def send_draft_to_multiple_contacts(
    db: Session,
    *,
    draft: EmailDraft,
    contact_ids: list[str],
    actor_user: User,
    override_subject: str | None = None,
    override_body: str | None = None,
    ai_personalize_per_person: bool = False,
) -> dict:
    campaign = db.execute(
        select(Campaign).where(Campaign.id == draft.campaign_id, Campaign.workspace_id == draft.workspace_id)
    ).scalar_one_or_none()
    if campaign is None:
        raise SendingGuardError("Associated campaign not found.")

    company = db.get(Company, draft.company_id)
    company_name = company.name if company else ""
    unique_ids = list(dict.fromkeys([cid.strip() for cid in contact_ids if cid and cid.strip()]))
    contacts_map = {
        c.id: c
        for c in db.execute(
            select(Contact).where(
                Contact.id.in_(unique_ids),
                Contact.workspace_id == draft.workspace_id,
                Contact.company_id == draft.company_id,
                Contact.deleted_at.is_(None),
            )
        ).scalars().all()
    }
    ordered = [contacts_map[cid] for cid in unique_ids if cid in contacts_map]
    if not ordered:
        raise SendingGuardError("No valid contacts selected for this company.")

    eligible, skipped = _select_eligible_multi_recipients(db, draft=draft, ordered_contacts=ordered)
    if not eligible:
        reasons = ", ".join(f"{s['contact_name']} ({s['reason']})" for s in skipped) or "no valid recipients"
        raise SendingGuardError(f"Cannot send: {reasons}.")

    integration = _resolve_integration(db, draft.workspace_id, campaign.email_integration_id)
    worst_ver = "unverified" if any(ct.email_verification_status != "verified" for ct, _ in eligible) else "verified"
    try:
        check_mailbox_send_safety(
            db,
            workspace_id=draft.workspace_id,
            user_id=actor_user.id,
            integration=integration,
            user_daily_limit=actor_user.daily_send_limit,
            campaign_daily_limit=campaign.daily_limit,
            batch_size=len(eligible),
            recipient_verification_status=worst_ver,
        )
    except ValueError as exc:
        raise SendingGuardError(str(exc)) from exc
    provider = get_email_provider_client(db, integration)

    base_subject = (override_subject or draft.subject).strip()
    base_body = (override_body or draft.body).strip()
    if draft.status != "SENT":
        draft.subject, draft.body = base_subject, base_body

    db.add(EmailApproval(
        workspace_id=draft.workspace_id, email_draft_id=draft.id,
        approved_by_user_id=actor_user.id, decision="approved",
        notes=f"Approved multi-person outreach ({len(eligible)} recipients)",
    ))
    db.flush()

    ai_ctx = _load_ai_personalization_context(db, campaign, company, draft) if ai_personalize_per_person else None
    sent_results: list[dict[str, str]] = []
    errors: list[str] = []

    for idx, (ct, recipient) in enumerate(eligible):
        if idx > 0 and not is_offline_test_host(integration.smtp_host):
            time.sleep(2.5)
        person_subj, person_body = _build_personalized_copy_for_recipient(
            db, idx=idx, ct=ct, recipient=recipient, draft=draft, campaign=campaign,
            company_name=company_name, base_subject=base_subject, base_body=base_body,
            ai_ctx=ai_ctx, actor_user_id=actor_user.id,
        )
        idem_key = sha256_hex(f"{draft.workspace_id}:{draft.campaign_id}:{recipient}:0")
        try:
            res = provider.send_email(sender_email=integration.email_address, recipient_email=recipient, subject=person_subj, body=person_body)
            sent_row = SentEmail(
                workspace_id=draft.workspace_id, user_id=actor_user.id, campaign_id=draft.campaign_id,
                email_draft_id=draft.id, contact_id=ct.id, email_integration_id=integration.id,
                sender_email=integration.email_address, recipient_email=recipient,
                subject=person_subj, body=person_body, sequence_step=0, idempotency_key=idem_key,
                provider=integration.provider, provider_message_id=res.provider_message_id,
                provider_thread_id=res.provider_thread_id, delivery_status="sent",
            )
            db.add(sent_row)
            db.flush()
            schedule_followups_for_sent_email(db, campaign, sent_row)
            record_audit_log(
                db, action="email.sent", resource_type="sent_email", resource_id=sent_row.id,
                workspace_id=draft.workspace_id, actor_user_id=actor_user.id,
                details={"provider": integration.provider, "campaign_id": draft.campaign_id, "multi_send": True, "contact_id": ct.id},
            )
            sent_results.append({
                "contact_id": ct.id, "contact_name": ct.full_name,
                "contact_role": ct.role_title, "recipient_email": recipient, "sent_email_id": sent_row.id,
            })
        except EmailProviderError as exc:
            if exc.is_auth_error:
                integration.status, integration.last_error = "expired", str(exc)
            elif exc.is_quota_error:
                trip_smtp_quota_cooldown(integration.email_address)
                integration.last_error = str(exc)[:400]
                errors.append(f"{ct.full_name} ({recipient}): {str(exc)[:140]}")
                break
            errors.append(f"{ct.full_name} ({recipient}): {str(exc)[:140]}")

    if not sent_results:
        draft.status = "FAILED"
        db.flush()
        raise SendingGuardError("; ".join(errors) or "Failed to send emails.")

    draft.contact_id = eligible[0][0].id
    draft.status = "SENT"
    db.flush()
    return {"status": "sent", "sent_count": len(sent_results), "recipients": sent_results, "skipped": skipped, "errors": errors}
