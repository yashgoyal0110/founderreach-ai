from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from app.schemas.ai import (
    CompanyResearchOutputSchema,
    ContactDiscoveryOutputSchema,
    DecisionMakerSchema,
    DiscoveredCompanySchema,
    DiscoveryOutputSchema,
    EvidenceItemSchema,
)
from app.services.agents.contact_agent import identify_decision_makers
from app.services.agents.discovery_agent import discover_companies
from app.services.agents.research_agent import research_company
from app.services.gemini_service import GeminiNotConfiguredError, GeminiService
from app.services.settings_service import upsert_setting
from app.services.web_research import is_safe_public_url


def test_gemini_raises_explicit_error_when_unconfigured(db_session):
    with pytest.raises(GeminiNotConfiguredError):
        GeminiService().generate_structured(
            db_session, agent_name="t", operation_type="interpret",
            system_instruction="s", user_prompt="u", response_schema=DiscoveryOutputSchema,
        )


def test_gemini_retries_rate_limit_invalid_json_and_fallback(db_session):
    upsert_setting(db_session, key="gemini_api_key", category="gemini", is_secret=True, secret_plaintext="AIzaTestKey1234567890")
    upsert_setting(db_session, key="gemini_config", category="gemini", value_json={
        "default_model": "gemini-primary-test", "fallback_model": "gemini-fallback-test",
        "temperature": 0.1, "max_output_tokens": 1024, "timeout_seconds": 15,
        "requests_per_minute_limit": 100, "enable_search_grounding": False, "enable_url_context": False,
    })
    db_session.commit()

    valid_json = '{"companies": [{"name": "SynthAI", "website": "https://synthai.example.com", "industry": "AI"}]}'
    calls = []

    def fake_gen(model, contents, config):
        calls.append(model)
        if model == "gemini-primary-test":
            raise RuntimeError("429 RESOURCE_EXHAUSTED")
        if len(calls) == 4:
            return SimpleNamespace(text="INVALID JSON {{{", candidates=[], usage_metadata=None)
        return SimpleNamespace(text=valid_json, candidates=[], usage_metadata=SimpleNamespace(prompt_token_count=100, candidates_token_count=40, total_token_count=140))

    fake_client = MagicMock()
    fake_client.models.generate_content.side_effect = fake_gen
    svc = GeminiService()
    with patch.object(svc, "_build_client", return_value=fake_client):
        result, _ = svc.generate_structured(db_session, agent_name="disc", operation_type="research", system_instruction="s", user_prompt="u", response_schema=DiscoveryOutputSchema)
    assert len(result.companies) == 1 and result.companies[0].name == "SynthAI"
    assert calls.count("gemini-primary-test") == 3 and calls.count("gemini-fallback-test") == 2


def test_discovery_dedupe_and_research_evidence_enforcement(db_session):
    raw_disc = DiscoveryOutputSchema(companies=[
        DiscoveredCompanySchema(name="Alpha Robotics", website="https://www.alpharobotics.example.com"),
        DiscoveredCompanySchema(name="Alpha Dup", website="https://alpharobotics.example.com/about"),
        DiscoveredCompanySchema(name="Beta Vision", website="https://betavision.example.com"),
    ])
    with patch("app.services.agents.discovery_agent.gemini_service.generate_structured", return_value=(raw_disc, [{"url": "https://dir.example.com", "title": "Dir"}])):
        found, _ = discover_companies(db_session, campaign_config={}, candidate_profile={}, target_count=5, workspace_id="w1", user_id="u1", campaign_id="c1")
    assert len(found) == 2

    raw_res = CompanyResearchOutputSchema(
        summary="Warehouse robots",
        verified_facts=[
            EvidenceItemSchema(source_url="https://alpharobotics.example.com", extracted_claim="Ships arm SDK", verification_status="verified"),
            EvidenceItemSchema(source_url="", extracted_claim="Rumored round", verification_status="verified"),
        ],
        unknown_fields=["funding_stage"],
    )
    with patch("app.services.agents.research_agent.fetch_public_webpage_text", return_value={"url": "https://alpharobotics.example.com", "title": "", "text": "", "error": "timeout"}), \
         patch("app.services.agents.research_agent.gemini_service.generate_structured", return_value=(raw_res, [])):
        res, _ = research_company(db_session, company_name="Alpha", company_website="https://alpharobotics.example.com", campaign_config={}, workspace_id="w1", user_id="u1", campaign_id="c1")
    assert len(res.verified_facts) == 1 and len(res.unverified_claims) == 1


def test_contact_verification_and_ssrf_guard(db_session):
    raw_c = ContactDiscoveryOutputSchema(contacts=[
        DecisionMakerSchema(full_name="Sam", role_title="CTO", email="guess@alpha.example.com", email_verification_status="verified", identity_verification_status="verified", evidence=[]),
        DecisionMakerSchema(full_name="Dana", role_title="VP Eng", email="", email_verification_status="unknown", identity_verification_status="verified", evidence=[EvidenceItemSchema(source_url="https://alpha.example.com/team", extracted_claim="VP Eng")]),
    ])
    with patch("app.services.agents.contact_agent.scrape_public_emails_from_site", return_value=[]), \
         patch("app.services.agents.contact_agent.enrich_contact_email", return_value={"email": "", "status": "missing", "source_url": "", "source_title": "", "claim": ""}), \
         patch("app.services.agents.contact_agent.gemini_service.generate_structured", return_value=(raw_c, [])):
        out, _ = identify_decision_makers(db_session, company_name="Alpha", company_website="https://alpha.example.com", company_research_summary="Robotics", target_contacts=["CTO"], workspace_id="w1", user_id="u1", campaign_id="c1")
    assert out.contacts[0].email_verification_status == "unverified"
    assert out.contacts[1].email_verification_status == "missing"
    assert is_safe_public_url("http://127.0.0.1:8000/admin") is False
    assert is_safe_public_url("http://169.254.169.254/latest/meta-data/") is False
