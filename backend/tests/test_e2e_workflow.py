from __future__ import annotations

from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock, patch

from app.models.job import BackgroundJob
from app.schemas.ai import (
    CandidateMatchOutputSchema,
    CompanyResearchOutputSchema,
    ContactDiscoveryOutputSchema,
    DecisionMakerSchema,
    DiscoveredCompanySchema,
    DiscoveryOutputSchema,
    EmailAuditOutputSchema,
    EvidenceItemSchema,
    GeneratedEmailSchema,
)
from app.schemas.resume import CandidateProfileSchema
from app.services.campaign_engine import execute_campaign_pipeline
from app.services.email_providers.base import SendEmailResult
from tests.conftest import auth_headers, make_synthetic_docx_bytes, register_user


def _run_user_flow(client, db, *, email: str, name: str, company: str, domain: str, contact_email: str):
    hdr = auth_headers(register_user(client, email, full_name=name)["access_token"])
    prof = CandidateProfileSchema(name=name, email=email, location="Remote", skills=["Python", "PostgreSQL"], explicit_skills=["Python", "PostgreSQL"])
    docx = make_synthetic_docx_bytes([name, email, "Skills: Python, PostgreSQL"])
    with patch("app.services.resume_parser.gemini_service.generate_structured", return_value=(prof, [])):
        up = client.post("/api/v1/resumes/upload", files={"file": ("cv.docx", docx, "application/vnd.openxmlformats-officedocument.wordprocessingml.document")}, headers=hdr)
    assert up.status_code == 201
    integ = client.post("/api/v1/integrations/smtp", json={"email_address": email, "smtp_host": "smtp.example.com", "smtp_port": 587, "smtp_username": email, "smtp_password": "pw"}, headers=hdr)
    camp = client.post("/api/v1/campaigns", json={"name": f"{name} Outreach", "natural_language_prompt": f"Find startups for {name}", "resume_id": up.json()["id"], "email_integration_id": integ.json()["id"], "config": {"target_roles": ["Software Engineer"], "industries": ["AI"]}, "target_company_count": 1}, headers=hdr)
    cid = camp.json()["id"]

    src = f"https://{domain}/blog"
    body = (
        f"Hi Founder,\n\nI read {company}'s engineering post on building scalable cloud systems at {domain}. "
        f"My background in Python and PostgreSQL aligns directly with the backend infrastructure work your team described. "
        f"I have shipped reliable backend APIs and data pipelines and am looking for an engineering role where I can "
        f"contribute to core product velocity immediately.\n\n"
        f"Would you have ten minutes this week for a brief conversation?\n\nBest,\n{name}"
    )
    disc = DiscoveryOutputSchema(companies=[DiscoveredCompanySchema(name=company, website=f"https://{domain}", industry="AI", discovery_source_url=src)])
    res = CompanyResearchOutputSchema(summary=f"{company} cloud systems", verified_facts=[EvidenceItemSchema(source_url=src, extracted_claim="Scalable cloud systems")])
    contacts = ContactDiscoveryOutputSchema(contacts=[DecisionMakerSchema(full_name="Founder Lead", role_title="CTO", email=contact_email, email_verification_status="verified", identity_verification_status="verified", evidence=[EvidenceItemSchema(source_url=src, extracted_claim="CTO")])])
    match = CandidateMatchOutputSchema(fit_score=88, matching_skills=["Python", "PostgreSQL"], experience_evidence=["Backend APIs"], reasoning="Overlap")
    gen = GeneratedEmailSchema(subject=f"Engineering role at {company}", body=body, personalization_evidence=[EvidenceItemSchema(source_url=src, extracted_claim="Scalable cloud systems")], candidate_experience_references=["Python and PostgreSQL experience"], suggested_cta="10 min call")
    aud = EmailAuditOutputSchema(approved=True, accuracy_score=92, personalization_score=88, relevance_score=90, style_score=91)

    agent_outputs = {
        "company_discovery_agent": (disc, []),
        "company_research_agent": (res, []),
        "decision_maker_agent": (contacts, []),
        "candidate_matching_agent": (match, []),
        "email_writing_agent": (gen, []),
        "email_quality_auditor": (aud, []),
    }
    def dispatch(db, *, agent_name, **kwargs):
        return agent_outputs[agent_name]

    with patch("app.services.gemini_service.gemini_service.generate_structured", side_effect=dispatch), \
         patch("app.services.agents.contact_agent.scrape_public_emails_from_site", return_value=[]), \
         patch("app.services.agents.research_agent.fetch_public_webpage_text", return_value={"url": src, "title": company, "text": "Cloud systems", "error": ""}):
        assert execute_campaign_pipeline(db, cid)["status"] == "AWAITING_APPROVAL"

    drafts = client.get(f"/api/v1/drafts?campaign_id={cid}", headers=hdr).json()
    did = drafts[0]["id"]
    assert drafts[0]["audit_passed"] is True
    assert client.post(f"/api/v1/drafts/{did}/approve", headers=hdr).status_code == 200
    fake = MagicMock()
    fake.send_email.return_value = SendEmailResult(provider_message_id=f"msg-{domain}", provider_thread_id=f"thr-{domain}")
    with patch("app.services.sending_service.get_email_provider_client", return_value=fake):
        assert client.post(f"/api/v1/drafts/{did}/send", headers=hdr).status_code == 200
    assert client.get("/api/v1/analytics/overview", headers=hdr).json()["emails_sent"] == 1
    return hdr, cid


def test_two_independent_users_end_to_end_isolated(client, db_session):
    hdr1, cid1 = _run_user_flow(client, db_session, email="u1@example.com", name="User One", company="AlphaCorp", domain="alphacorp.example.com", contact_email="cto@alphacorp.example.com")
    hdr2, cid2 = _run_user_flow(client, db_session, email="u2@example.com", name="User Two", company="BetaLabs", domain="betalabs.example.com", contact_email="cto@betalabs.example.com")
    assert [l["company_name"] for l in client.get("/api/v1/leads", headers=hdr1).json()] == ["AlphaCorp"]
    assert [l["company_name"] for l in client.get("/api/v1/leads", headers=hdr2).json()] == ["BetaLabs"]
    assert client.get(f"/api/v1/campaigns/{cid2}", headers=hdr1).status_code == 404
    assert client.get(f"/api/v1/campaigns/{cid1}", headers=hdr2).status_code == 404


def test_stalled_background_job_recovery(client, db_session):
    from app.workers import tasks
    reg = register_user(client, "recover@example.com")
    job = BackgroundJob(workspace_id=reg["user"]["workspace_id"], job_type="campaign_pipeline", stage="RESEARCH", status="running", attempts=1, max_attempts=3, updated_at=datetime.now(timezone.utc) - timedelta(hours=1))
    db_session.add(job)
    db_session.commit()
    db_session.close = lambda: None
    with patch.object(tasks, "SessionLocal", return_value=db_session):
        tasks.recover_stalled_jobs_task(stale_minutes=30)
    db_session.refresh(job)
    assert job.status == "failed"


def test_campaign_lock_and_no_duplicate_drafts(client, db_session):
    from app.core.rate_limit import rate_limiter

    hdr, cid = _run_user_flow(client, db_session, email="dedupe@example.com", name="Dedupe Tester", company="UniqueCo", domain="uniqueco.example.com", contact_email="cto@uniqueco.example.com")
    assert len(client.get("/api/v1/drafts", headers=hdr).json()) == 1

    # While a lock is held for this campaign, a concurrent worker skips immediately
    assert rate_limiter.acquire_lock(f"campaign_run:{cid}", "worker-1", ttl_seconds=60)
    try:
        res = execute_campaign_pipeline(db_session, cid)
        assert res["status"] == "skipped_locked"
    finally:
        rate_limiter.release_lock(f"campaign_run:{cid}", "worker-1")

    # Re-running the pipeline after lock release produces 0 duplicate drafts and 0 duplicate contacts
    rerun = execute_campaign_pipeline(db_session, cid)
    assert rerun["status"] == "AWAITING_APPROVAL"
    assert rerun["drafts_created"] == 0
    assert len(client.get("/api/v1/drafts", headers=hdr).json()) == 1

