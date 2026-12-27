from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import AuthContext, get_auth_context
from app.core.database import get_db
from app.models.campaign import Campaign
from app.models.contact import CandidateMatch, Contact
from app.models.delivery import SentEmail
from app.models.draft import EmailApproval, EmailDraft
from app.models.research import Company, CompanyEvidence, CompanyResearch
from app.models.resume import CandidateProfileVersion
from app.schemas.ai import DraftDecisionRequest, DraftMultiSendRequest, DraftSwitchContactRequest, DraftUpdateRequest
from app.services.agents.deterministic_validator import (
    compute_email_content_hash,
    count_words,
    run_deterministic_email_checks,
)
from app.services.agents.email_formatter import normalize_email_layout, swap_email_salutation
from app.services.audit_service import record_audit_log
from app.services.campaign_engine import serialize_campaign_config
from app.services.contact_ranking import compute_draft_conversion_score, is_role_inbox, rank_contacts_for_outreach
from app.services.draft_pipeline import generate_and_audit_draft_for_contact
from app.services.gemini_service import GeminiNotConfiguredError, GeminiServiceError
from app.services.multi_sending_service import send_draft_to_multiple_contacts
from app.services.prior_outreach import build_workspace_prior_sent_lookup, compute_prior_sent_flags
from app.services.sending_service import SendingGuardError, send_approved_draft
from app.services.settings_service import get_active_writing_policy

router = APIRouter(prefix="/drafts", tags=["drafts"])


def _build_drafts_bulk_context(db: Session, ws_id: str, drafts: list[EmailDraft]) -> dict:
    if not drafts:
        return {"companies": {}, "contacts_by_co": {}, "contacts_by_id": {}, "matches": {}, "research": {}, "prior": {}, "sent_in_campaign": set()}
    company_ids = {d.company_id for d in drafts if d.company_id}
    campaign_ids = {d.campaign_id for d in drafts if d.campaign_id}
    companies = {
        c.id: c
        for c in db.execute(select(Company).where(Company.id.in_(company_ids))).scalars().all()
    }
    contacts_by_co: dict[str, list[Contact]] = {}
    contacts_by_id: dict[str, Contact] = {}
    for ct in db.execute(
        select(Contact).where(Contact.workspace_id == ws_id, Contact.company_id.in_(company_ids), Contact.deleted_at.is_(None))
    ).scalars().all():
        contacts_by_id[ct.id] = ct
        contacts_by_co.setdefault(ct.company_id, []).append(ct)
    for cid, clist in contacts_by_co.items():
        comp_obj = companies.get(cid)
        contacts_by_co[cid] = rank_contacts_for_outreach(clist, comp_obj.website if comp_obj else "")

    matches = {
        (m.campaign_id, m.company_id): m
        for m in db.execute(
            select(CandidateMatch).where(
                CandidateMatch.workspace_id == ws_id,
                CandidateMatch.campaign_id.in_(campaign_ids),
                CandidateMatch.company_id.in_(company_ids),
            )
        ).scalars().all()
    }
    research = {
        r.company_id: r
        for r in db.execute(
            select(CompanyResearch).where(CompanyResearch.workspace_id == ws_id, CompanyResearch.company_id.in_(company_ids))
        ).scalars().all()
    }
    sent_in_campaign = {
        (cid, (rec or "").strip().lower())
        for cid, rec in db.execute(
            select(SentEmail.campaign_id, SentEmail.recipient_email).where(
                SentEmail.workspace_id == ws_id,
                SentEmail.campaign_id.in_(campaign_ids),
                SentEmail.sequence_step == 0,
                SentEmail.delivery_status == "sent",
            )
        ).all()
        if rec
    }
    return {
        "companies": companies,
        "contacts_by_co": contacts_by_co,
        "contacts_by_id": contacts_by_id,
        "matches": matches,
        "research": research,
        "prior": build_workspace_prior_sent_lookup(db, ws_id),
        "sent_in_campaign": sent_in_campaign,
    }


def _serialize_draft(db: Session, d: EmailDraft, bulk_ctx: dict | None = None) -> dict:
    bctx = bulk_ctx if bulk_ctx is not None else _build_drafts_bulk_context(db, d.workspace_id, [d])
    comp = bctx["companies"].get(d.company_id) or db.get(Company, d.company_id)
    contact = bctx["contacts_by_id"].get(d.contact_id) or db.get(Contact, d.contact_id)
    co_contacts = bctx["contacts_by_co"].get(d.company_id, [contact] if contact else [])
    match = bctx["matches"].get((d.campaign_id, d.company_id))
    research = bctx["research"].get(d.company_id)

    fit_score = round(float(match.fit_score), 1) if match and match.fit_score is not None else None
    hiring_signals = list(research.hiring_signals or []) if research else []
    has_active_hiring = bool((research and research.careers_url) or len(hiring_signals) > 0)
    c_email = contact.email if contact else None
    c_status = contact.email_verification_status if contact else "unknown"
    c_role = contact.role_title if contact else ""
    role_box = is_role_inbox(c_email)
    conv_score = compute_draft_conversion_score(
        fit_score=fit_score,
        has_active_hiring=has_active_hiring,
        contact_email=c_email,
        contact_email_status=c_status,
        contact_role=c_role,
    )

    prior_flags = compute_prior_sent_flags(
        bctx["prior"],
        company_domain=comp.normalized_domain if comp else None,
        contact_email=c_email,
        contact_name=contact.full_name if contact else None,
        exclude_draft_id=d.id,
    )
    return {
        "id": d.id, "campaign_id": d.campaign_id, "company_id": d.company_id, "contact_id": d.contact_id,
        "company_name": comp.name if comp else "", "company_website": comp.website if comp else "",
        "contact_name": contact.full_name if contact else "", "contact_role": c_role,
        "contact_email": c_email,
        "contact_email_status": c_status,
        "fit_score": fit_score,
        "hiring_signals_count": len(hiring_signals),
        "has_active_hiring": has_active_hiring,
        "is_role_inbox": role_box,
        "conversion_score": conv_score,
        "alternate_contacts": [
            {
                "id": ct.id,
                "full_name": ct.full_name,
                "role_title": ct.role_title,
                "email": ct.email,
                "email_verification_status": ct.email_verification_status,
                "is_role_inbox": is_role_inbox(ct.email),
                "is_current": ct.id == d.contact_id,
                "already_sent": bool(ct.email and (d.campaign_id, ct.email.strip().lower()) in bctx["sent_in_campaign"]),
            }
            for ct in co_contacts if ct is not None
        ],
        "subject": d.subject, "body": d.body, "word_count": d.word_count, "suggested_cta": d.suggested_cta,
        "personalization_evidence": d.personalization_evidence, "candidate_evidence_refs": d.candidate_evidence_refs,
        "source_urls": d.source_urls, "audit_passed": d.audit_passed,
        "accuracy_score": d.accuracy_score, "personalization_score": d.personalization_score,
        "relevance_score": d.relevance_score, "style_score": d.style_score,
        "audit_report": d.audit_report, "regeneration_count": d.regeneration_count,
        "status": d.status, "created_at": d.created_at, "updated_at": d.updated_at,
        **prior_flags,
    }


def _get_owned(db: Session, ws_id: str, draft_id: str) -> EmailDraft:
    d = db.execute(select(EmailDraft).where(EmailDraft.id == draft_id, EmailDraft.workspace_id == ws_id, EmailDraft.deleted_at.is_(None))).scalar_one_or_none()
    if not d:
        raise HTTPException(status_code=404, detail="Email draft not found.")
    return d


@router.get("")
def list_drafts(
    campaign_id: str | None = Query(default=None),
    status_filter: str | None = Query(default=None, alias="status"),
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
):
    q = select(EmailDraft).where(EmailDraft.workspace_id == ctx.workspace.id, EmailDraft.deleted_at.is_(None))
    if campaign_id:
        q = q.where(EmailDraft.campaign_id == campaign_id)
    if status_filter:
        q = q.where(EmailDraft.status == status_filter)
    rows = db.execute(q.order_by(EmailDraft.created_at.desc())).scalars().all()
    bulk_ctx = _build_drafts_bulk_context(db, ctx.workspace.id, list(rows))
    return [_serialize_draft(db, d, bulk_ctx) for d in rows]


@router.get("/{draft_id}")
def get_draft(draft_id: str, ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_db)):
    return _serialize_draft(db, _get_owned(db, ctx.workspace.id, draft_id))


@router.patch("/{draft_id}")
def edit_draft(draft_id: str, payload: DraftUpdateRequest, ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_db)):
    d = _get_owned(db, ctx.workspace.id, draft_id)
    if d.status == "SENT":
        raise HTTPException(status_code=400, detail="Cannot edit an already sent email.")
    d.subject, d.body = payload.subject.strip(), payload.body.strip()
    d.word_count = count_words(d.body)
    d.content_hash = compute_email_content_hash(d.subject, d.body)
    existing_hashes = set(db.execute(select(EmailDraft.content_hash).where(EmailDraft.workspace_id == ctx.workspace.id, EmailDraft.id != d.id, EmailDraft.deleted_at.is_(None))).scalars().all())
    ev_urls = set(db.execute(select(CompanyEvidence.source_url).where(CompanyEvidence.company_id == d.company_id, CompanyEvidence.verification_status == "verified")).scalars().all())
    contact = db.get(Contact, d.contact_id)
    det = run_deterministic_email_checks(
        subject=d.subject, body=d.body, personalization_evidence=d.personalization_evidence or [],
        candidate_experience_references=d.candidate_evidence_refs or [], verified_company_urls=ev_urls,
        contact_email_status=contact.email_verification_status if contact else "unknown",
        existing_content_hashes=existing_hashes, policy=get_active_writing_policy(db),
    )
    report = dict(d.audit_report or {})
    report["deterministic"] = det
    d.audit_report, d.audit_passed = report, det["passed"]
    db.commit()
    return _serialize_draft(db, d)


@router.patch("/{draft_id}/contact")
def switch_draft_contact(
    draft_id: str,
    payload: DraftSwitchContactRequest,
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
):
    d = _get_owned(db, ctx.workspace.id, draft_id)
    if d.status == "SENT":
        raise HTTPException(status_code=400, detail="Cannot change recipient on an already sent email.")
    new_contact = db.execute(
        select(Contact).where(
            Contact.id == payload.contact_id,
            Contact.workspace_id == ctx.workspace.id,
            Contact.company_id == d.company_id,
            Contact.deleted_at.is_(None),
        )
    ).scalar_one_or_none()
    if not new_contact:
        raise HTTPException(status_code=404, detail="Contact not found for this company.")

    comp = db.get(Company, d.company_id)
    d.contact_id = new_contact.id
    if payload.regenerate:
        camp = db.get(Campaign, d.campaign_id)
        pv = db.get(CandidateProfileVersion, d.candidate_profile_version_id) if d.candidate_profile_version_id else None
        if not camp or not comp or not pv:
            raise HTTPException(status_code=400, detail="Missing campaign, company, or locked profile version.")
        try:
            updated = generate_and_audit_draft_for_contact(
                db, campaign=camp, company=comp, contact=new_contact,
                candidate_profile=pv.profile_data or {}, campaign_config=serialize_campaign_config(camp.config), existing_draft=d,
            )
            db.commit()
            return _serialize_draft(db, updated)
        except GeminiNotConfiguredError as exc:
            raise HTTPException(status_code=503, detail=str(exc))
        except GeminiServiceError as exc:
            db.commit()
            raise HTTPException(status_code=502, detail=str(exc))

    d.body = swap_email_salutation(
        d.body,
        recipient_name=new_contact.full_name,
        company_name=comp.name if comp else "",
        recipient_email=new_contact.email,
    )
    d.word_count = count_words(d.body)
    d.content_hash = compute_email_content_hash(d.subject, d.body)
    existing_hashes = set(db.execute(select(EmailDraft.content_hash).where(EmailDraft.workspace_id == ctx.workspace.id, EmailDraft.id != d.id, EmailDraft.deleted_at.is_(None))).scalars().all())
    ev_urls = set(db.execute(select(CompanyEvidence.source_url).where(CompanyEvidence.company_id == d.company_id, CompanyEvidence.verification_status == "verified")).scalars().all())
    det = run_deterministic_email_checks(
        subject=d.subject, body=d.body, personalization_evidence=d.personalization_evidence or [],
        candidate_experience_references=d.candidate_evidence_refs or [], verified_company_urls=ev_urls,
        contact_email_status=new_contact.email_verification_status,
        existing_content_hashes=existing_hashes, policy=get_active_writing_policy(db),
    )
    report = dict(d.audit_report or {})
    report["deterministic"] = det
    d.audit_report, d.audit_passed = report, det["passed"]
    db.commit()
    return _serialize_draft(db, d)


@router.post("/{draft_id}/regenerate")
def regenerate_draft(draft_id: str, ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_db)):
    d = _get_owned(db, ctx.workspace.id, draft_id)
    if d.status == "SENT":
        raise HTTPException(status_code=400, detail="Cannot regenerate an already sent email.")
    camp, comp, contact = db.get(Campaign, d.campaign_id), db.get(Company, d.company_id), db.get(Contact, d.contact_id)
    pv = db.get(CandidateProfileVersion, d.candidate_profile_version_id) if d.candidate_profile_version_id else None
    if not camp or not comp or not contact or not pv:
        raise HTTPException(status_code=400, detail="Missing campaign, lead, or locked profile version.")
    try:
        updated = generate_and_audit_draft_for_contact(
            db, campaign=camp, company=comp, contact=contact,
            candidate_profile=pv.profile_data or {}, campaign_config=serialize_campaign_config(camp.config), existing_draft=d,
        )
        db.commit()
        return _serialize_draft(db, updated)
    except GeminiNotConfiguredError as exc:
        raise HTTPException(status_code=503, detail=str(exc))
    except GeminiServiceError as exc:
        db.commit()
        raise HTTPException(status_code=502, detail=str(exc))


@router.post("/{draft_id}/approve")
def approve_draft(draft_id: str, payload: DraftDecisionRequest | None = None, ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_db)):
    d = _get_owned(db, ctx.workspace.id, draft_id)
    if d.status == "SENT":
        raise HTTPException(status_code=400, detail="Email was already sent.")
    d.status = "APPROVED"
    db.add(EmailApproval(workspace_id=ctx.workspace.id, email_draft_id=d.id, approved_by_user_id=ctx.user.id, decision="approved", notes=payload.notes if payload else None))
    record_audit_log(db, action="draft.approved", resource_type="email_draft", resource_id=d.id, workspace_id=ctx.workspace.id, actor_user_id=ctx.user.id)
    db.commit()
    return _serialize_draft(db, d)


@router.post("/{draft_id}/reject")
def reject_draft(draft_id: str, payload: DraftDecisionRequest | None = None, ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_db)):
    d = _get_owned(db, ctx.workspace.id, draft_id)
    if d.status == "SENT":
        raise HTTPException(status_code=400, detail="Cannot reject an already sent email.")
    d.status = "REJECTED"
    db.add(EmailApproval(workspace_id=ctx.workspace.id, email_draft_id=d.id, approved_by_user_id=ctx.user.id, decision="rejected", notes=payload.notes if payload else None))
    db.commit()
    return _serialize_draft(db, d)


@router.post("/{draft_id}/send")
def send_draft(draft_id: str, ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_db)):
    d = _get_owned(db, ctx.workspace.id, draft_id)
    try:
        sent = send_approved_draft(db, draft=d, actor_user=ctx.user)
        db.commit()
        return {"status": "sent", "sent_email_id": sent.id, "provider_message_id": sent.provider_message_id, "provider_thread_id": sent.provider_thread_id, "recipient_email": sent.recipient_email}
    except SendingGuardError as exc:
        db.commit()
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/{draft_id}/send-multiple")
def send_draft_multiple(
    draft_id: str,
    payload: DraftMultiSendRequest,
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
):
    d = _get_owned(db, ctx.workspace.id, draft_id)
    try:
        res = send_draft_to_multiple_contacts(
            db,
            draft=d,
            contact_ids=payload.contact_ids,
            actor_user=ctx.user,
            override_subject=payload.subject,
            override_body=payload.body,
            ai_personalize_per_person=payload.ai_personalize_per_person,
        )
        db.commit()
        return res
    except SendingGuardError as exc:
        db.commit()
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/{draft_id}/followup")
def send_draft_followup(draft_id: str, ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_db)):
    from app.models.delivery import SentEmail
    from app.services.followup_service import send_manual_followup_for_sent_email

    d = _get_owned(db, ctx.workspace.id, draft_id)
    orig = db.execute(
        select(SentEmail)
        .where(SentEmail.email_draft_id == d.id, SentEmail.workspace_id == ctx.workspace.id, SentEmail.delivery_status == "sent")
        .order_by(SentEmail.sent_at.asc())
    ).scalars().first()
    if not orig:
        raise HTTPException(status_code=400, detail="Send the initial email before triggering a follow-up.")
    try:
        fu = send_manual_followup_for_sent_email(db, sent_email_id=orig.id, workspace_id=ctx.workspace.id, actor_user=ctx.user)
        db.commit()
        return {"status": "sent", "sent_email_id": fu.id, "step_number": fu.sequence_step, "recipient_email": fu.recipient_email}
    except SendingGuardError as exc:
        db.commit()
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/{draft_id}/reformat")
def reformat_draft(draft_id: str, ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_db)):
    d = _get_owned(db, ctx.workspace.id, draft_id)
    if d.status == "SENT":
        raise HTTPException(status_code=400, detail="Cannot reformat an already sent email.")
    contact = db.get(Contact, d.contact_id)
    pv = db.get(CandidateProfileVersion, d.candidate_profile_version_id) if d.candidate_profile_version_id else None
    cand_name = (pv.profile_data or {}).get("name", "") if pv else ctx.user.full_name
    d.body = normalize_email_layout(
        d.body,
        recipient_name=contact.full_name if contact else "",
        candidate_name=cand_name,
    )
    d.word_count = count_words(d.body)
    d.content_hash = compute_email_content_hash(d.subject, d.body)
    db.commit()
    return _serialize_draft(db, d)
