from __future__ import annotations

from unittest.mock import patch

from app.models.campaign import Campaign
from app.models.contact import Contact
from app.models.research import Company, CompanyEvidence, CompanyResearch
from app.schemas.ai import EmailAuditOutputSchema, EvidenceItemSchema, GeneratedEmailSchema
from app.services.agents.deterministic_validator import run_deterministic_email_checks
from app.services.draft_pipeline import generate_and_audit_draft_for_contact
from app.services.policy_defaults import DEFAULT_WRITING_POLICY
from tests.conftest import register_user

VALID_BODY = (
    "Hi Maya,\n\n"
    "I read your engineering post on building low latency retrieval pipelines for medical documents at SynthMed. "
    "Last summer at Synthetic Labs I built a FastAPI ingestion service and a hybrid FAISS retriever over 200k records, "
    "cutting p95 query latency by 42 percent.\n\n"
    "I am looking for a backend engineering internship starting this summer and would be glad to help benchmark your "
    "indexing pipeline or build evaluation tooling for retrieval accuracy.\n\n"
    "Would you have ten minutes next week to discuss if there is a fit?\n\n"
    "Best,\nJordan Synthetic"
)


def test_deterministic_writing_policy_regression_suite():
    base = dict(
        subject="Backend engineering internship and retrieval indexing",
        body=VALID_BODY,
        personalization_evidence=[{"source_url": "https://synthmed.example.com/blog", "extracted_claim": "Low latency retrieval"}],
        candidate_experience_references=["FastAPI ingestion service at Synthetic Labs"],
        verified_company_urls={"https://synthmed.example.com/blog"},
        contact_email_status="verified",
        existing_content_hashes=set(),
        policy=DEFAULT_WRITING_POLICY,
    )
    ok = run_deterministic_email_checks(**base)
    assert ok["passed"] is True and 70 <= ok["word_count"] <= 130

    assert run_deterministic_email_checks(**{**base, "body": VALID_BODY.replace("pipelines for", "pipelines — for")})["passed"] is False
    assert run_deterministic_email_checks(**{**base, "subject": "Backend internship -- retrieval"})["passed"] is False

    for banned in ("I came across your profile", "I am passionate about innovation", "cutting-edge", "thrilled to reach out"):
        assert run_deterministic_email_checks(**{**base, "body": f"{banned}. {VALID_BODY}"})["passed"] is False

    assert run_deterministic_email_checks(**{**base, "body": "Hi Maya, looking for a backend internship. Best, Jordan"})["passed"] is False
    assert run_deterministic_email_checks(**{**base, "body": VALID_BODY + (" extra words" * 50)})["passed"] is False
    assert run_deterministic_email_checks(**{**base, "personalization_evidence": []})["passed"] is False
    assert run_deterministic_email_checks(**{**base, "personalization_evidence": [{"source_url": "https://hallucinated.example.com"}]})["passed"] is False
    assert run_deterministic_email_checks(**{**base, "candidate_experience_references": []})["passed"] is False
    assert run_deterministic_email_checks(**{**base, "existing_content_hashes": {ok["content_hash"]}})["passed"] is False


def test_bounded_regeneration_routes_to_manual_review(client, db_session):
    reg = register_user(client, "auditor@example.com")
    uid, wid = reg["user"]["id"], reg["user"]["workspace_id"]

    camp = Campaign(workspace_id=wid, user_id=uid, name="Audit Test", natural_language_prompt="Find AI startups")
    db_session.add(camp)
    db_session.flush()
    comp = Company(workspace_id=wid, user_id=uid, campaign_id=camp.id, name="SynthMed", website="https://synthmed.example.com", normalized_domain="synthmed.example.com")
    db_session.add(comp)
    db_session.flush()
    db_session.add(CompanyResearch(workspace_id=wid, company_id=comp.id, summary="Medical retrieval pipelines"))
    db_session.add(CompanyEvidence(workspace_id=wid, company_id=comp.id, source_url="https://synthmed.example.com/blog", extracted_claim="Low latency retrieval", verification_status="verified"))
    contact = Contact(workspace_id=wid, user_id=uid, campaign_id=camp.id, company_id=comp.id, full_name="Maya CTO", role_title="CTO", email="maya@synthmed.example.com", email_verification_status="verified")
    db_session.add(contact)
    db_session.commit()

    bad_email = GeneratedEmailSchema(
        subject="Quick note",
        body=VALID_BODY.replace("pipelines for", "pipelines — for"),
        personalization_evidence=[EvidenceItemSchema(source_url="https://synthmed.example.com/blog", extracted_claim="Low latency retrieval")],
        candidate_experience_references=["FastAPI service"],
        suggested_cta="10 min chat",
    )
    llm_ok = EmailAuditOutputSchema(approved=True, accuracy_score=95, personalization_score=90, relevance_score=90, style_score=90)
    calls = {"n": 0}

    def fake_writer(*a, **kw):
        calls["n"] += 1
        return bad_email

    with patch("app.services.draft_pipeline.generate_personalized_email", side_effect=fake_writer), \
         patch("app.services.agents.email_auditor_agent.gemini_service.generate_structured", return_value=(llm_ok, [])):
        draft = generate_and_audit_draft_for_contact(
            db_session, campaign=camp, company=comp, contact=contact,
            candidate_profile={"name": "Jordan Synthetic"}, campaign_config={},
        )
    assert calls["n"] == 3 and draft.audit_passed is False and draft.status == "MANUAL_REVIEW"
