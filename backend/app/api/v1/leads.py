from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import AuthContext, get_auth_context
from app.core.database import get_db
from app.models.contact import CandidateMatch, Contact, ContactEvidence
from app.models.draft import EmailDraft
from app.models.research import Company, CompanyEvidence, CompanyResearch
from app.schemas.ai import ContactEmailUpdateRequest
from app.services.email_enrichment import enrich_contact_email
from app.services.prior_outreach import build_workspace_prior_sent_lookup, compute_prior_sent_flags

router = APIRouter(prefix="/leads", tags=["leads"])
EMAIL_RANK = {"verified": 0, "unverified": 1, "unknown": 2, "missing": 3}


@router.get("")
def list_leads(
    campaign_id: str | None = Query(default=None),
    search: str | None = Query(default=None),
    research_status: str | None = Query(default=None),
    min_fit_score: float | None = Query(default=None, ge=0, le=100),
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
):
    q = select(Company).where(Company.workspace_id == ctx.workspace.id, Company.deleted_at.is_(None))
    if campaign_id:
        q = q.where(Company.campaign_id == campaign_id)
    if research_status:
        q = q.where(Company.research_status == research_status)
    companies = db.execute(q.order_by(Company.created_at.desc())).scalars().all()
    prior_lookup = build_workspace_prior_sent_lookup(db, ctx.workspace.id)

    results = []
    s_low = (search or "").strip().lower()
    for comp in companies:
        match = db.execute(select(CandidateMatch).where(CandidateMatch.company_id == comp.id, CandidateMatch.workspace_id == ctx.workspace.id)).scalar_one_or_none()
        fit = match.fit_score if match else None
        if min_fit_score is not None and (fit is None or fit < min_fit_score):
            continue
        contacts = db.execute(select(Contact).where(Contact.company_id == comp.id, Contact.workspace_id == ctx.workspace.id, Contact.deleted_at.is_(None))).scalars().all()
        contacts.sort(key=lambda c: (EMAIL_RANK.get(c.email_verification_status, 3), 0 if c.email else 1))
        evidence = db.execute(select(CompanyEvidence).where(CompanyEvidence.company_id == comp.id, CompanyEvidence.workspace_id == ctx.workspace.id)).scalars().all()
        drafts = db.execute(select(EmailDraft).where(EmailDraft.company_id == comp.id, EmailDraft.workspace_id == ctx.workspace.id, EmailDraft.deleted_at.is_(None))).scalars().all()
        if s_low and s_low not in " ".join([comp.name, comp.industry, comp.description, comp.website, *(c.full_name for c in contacts)]).lower():
            continue
        p = contacts[0] if contacts else None
        prior_flags = compute_prior_sent_flags(
            prior_lookup,
            company_domain=comp.normalized_domain,
            contact_email=p.email if p else None,
            contact_name=p.full_name if p else None,
            exclude_campaign_id=comp.campaign_id,
        )
        results.append({
            "id": comp.id, "campaign_id": comp.campaign_id, "company_name": comp.name, "website": comp.website,
            "industry": comp.industry, "stage": comp.stage, "location": comp.location, "description": comp.description,
            "research_status": comp.research_status, "fit_score": fit,
            "email_status": drafts[0].status if drafts else "none",
            "primary_contact": {"id": p.id, "full_name": p.full_name, "role_title": p.role_title, "linkedin_url": p.linkedin_url, "email": p.email, "email_verification_status": p.email_verification_status, "identity_verification_status": p.identity_verification_status} if p else None,
            "contacts_count": len(contacts),
            "sources": list(dict.fromkeys([e.source_url for e in evidence if e.source_url]))[:8],
            "created_at": comp.created_at,
            **prior_flags,
        })
    return results


@router.get("/{company_id}")
def get_lead_detail(company_id: str, ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_db)):
    comp = db.execute(select(Company).where(Company.id == company_id, Company.workspace_id == ctx.workspace.id, Company.deleted_at.is_(None))).scalar_one_or_none()
    if not comp:
        raise HTTPException(status_code=404, detail="Lead not found.")
    research = db.execute(select(CompanyResearch).where(CompanyResearch.company_id == comp.id, CompanyResearch.workspace_id == ctx.workspace.id)).scalar_one_or_none()
    evidence = db.execute(select(CompanyEvidence).where(CompanyEvidence.company_id == comp.id, CompanyEvidence.workspace_id == ctx.workspace.id)).scalars().all()
    contacts = db.execute(select(Contact).where(Contact.company_id == comp.id, Contact.workspace_id == ctx.workspace.id, Contact.deleted_at.is_(None))).scalars().all()
    match = db.execute(select(CandidateMatch).where(CandidateMatch.company_id == comp.id, CandidateMatch.workspace_id == ctx.workspace.id)).scalar_one_or_none()
    contacts_out = [
        {
            "id": c.id, "full_name": c.full_name, "role_title": c.role_title, "linkedin_url": c.linkedin_url,
            "public_profile_url": c.public_profile_url, "email": c.email,
            "email_verification_status": c.email_verification_status, "identity_verification_status": c.identity_verification_status,
            "evidence": [
                {"id": e.id, "source_url": e.source_url, "source_title": e.source_title, "extracted_claim": e.extracted_claim, "verification_status": e.verification_status, "retrieved_at": e.retrieved_at}
                for e in db.execute(select(ContactEvidence).where(ContactEvidence.contact_id == c.id, ContactEvidence.workspace_id == ctx.workspace.id)).scalars().all()
            ],
        }
        for c in contacts
    ]
    return {
        "company": {"id": comp.id, "campaign_id": comp.campaign_id, "name": comp.name, "website": comp.website, "industry": comp.industry, "stage": comp.stage, "location": comp.location, "description": comp.description, "research_status": comp.research_status, "discovery_source_url": comp.discovery_source_url},
        "research": {"summary": research.summary, "products": research.products, "technical_direction": research.technical_direction, "founding_team": research.founding_team, "recent_developments": research.recent_developments, "careers_url": research.careers_url, "hiring_signals": research.hiring_signals, "engineering_challenges": research.engineering_challenges, "verified_facts": research.verified_facts, "unverified_claims": research.unverified_claims, "unknown_fields": research.unknown_fields, "researched_at": research.researched_at} if research else None,
        "evidence": [{"id": e.id, "source_url": e.source_url, "source_title": e.source_title, "extracted_claim": e.extracted_claim, "category": e.category, "verification_status": e.verification_status, "retrieved_at": e.retrieved_at} for e in evidence],
        "contacts": contacts_out,
        "match": {"fit_score": match.fit_score, "matching_skills": match.matching_skills, "relevant_projects": match.relevant_projects, "experience_evidence": match.experience_evidence, "potential_contributions": match.potential_contributions, "gaps": match.gaps, "reasoning": match.reasoning} if match else None,
    }


@router.patch("/contacts/{contact_id}")
def update_contact_email(
    contact_id: str,
    payload: ContactEmailUpdateRequest,
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
):
    c = db.execute(
        select(Contact).where(Contact.id == contact_id, Contact.workspace_id == ctx.workspace.id, Contact.deleted_at.is_(None))
    ).scalar_one_or_none()
    if not c:
        raise HTTPException(status_code=404, detail="Contact not found.")
    email = payload.email.strip().lower()
    if "@" not in email or "." not in email.split("@")[-1]:
        raise HTTPException(status_code=400, detail="Enter a valid email address.")
    c.email = email
    c.email_verification_status = payload.email_verification_status
    db.commit()
    return {"id": c.id, "email": c.email, "email_verification_status": c.email_verification_status}


@router.post("/contacts/{contact_id}/enrich-email")
def enrich_single_contact_email(
    contact_id: str,
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
):
    c = db.execute(
        select(Contact).where(Contact.id == contact_id, Contact.workspace_id == ctx.workspace.id, Contact.deleted_at.is_(None))
    ).scalar_one_or_none()
    if not c:
        raise HTTPException(status_code=404, detail="Contact not found.")
    comp = db.get(Company, c.company_id)
    if not comp:
        raise HTTPException(status_code=404, detail="Company not found.")
    res = enrich_contact_email(
        db, full_name=c.full_name, role_title=c.role_title,
        company_name=comp.name, company_website=comp.website,
        workspace_id=ctx.workspace.id, user_id=ctx.user.id, campaign_id=c.campaign_id,
    )
    if res["email"]:
        c.email = res["email"]
        c.email_verification_status = res["status"]
        if res["source_url"]:
            db.add(ContactEvidence(
                workspace_id=ctx.workspace.id, contact_id=c.id,
                source_url=res["source_url"][:1024], source_title=res["source_title"][:500],
                extracted_claim=res["claim"], verification_status=res["status"],
            ))
    db.commit()
    return {"id": c.id, "email": c.email, "email_verification_status": c.email_verification_status, "detail": res["claim"]}
