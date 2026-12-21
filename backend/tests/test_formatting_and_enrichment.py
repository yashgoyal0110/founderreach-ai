from __future__ import annotations

from unittest.mock import patch

from app.services.agents.email_formatter import assemble_formatted_email, normalize_email_layout, validate_email_layout
from app.services.email_enrichment import enrich_contact_email


def test_email_formatter_builds_and_normalizes_salutation_body_closing():
    flat = (
        "Hi Edward, I saw that Machenta builds foundation models for robot learning. "
        "At Synthetic Labs I built MuJoCo runtime pipelines for articulated scenes. "
        "Would you have ten minutes next week to connect? Best, Yash Goyal"
    )
    formatted = normalize_email_layout(flat, recipient_name="Edward Johns", candidate_name="Yash Goyal")
    blocks = [b for b in formatted.split("\n\n") if b.strip()]
    assert len(blocks) >= 4
    assert blocks[0] == "Hi Edward,"
    assert blocks[-1] == "Best,\nYash Goyal"
    assert validate_email_layout(formatted) == []
    assert len(validate_email_layout(flat)) >= 1

    assembled = assemble_formatted_email(
        salutation="Hi Maya",
        body_paragraphs=["Opening about verified product.", "Relevant backend experience.", "Open to a 10-min chat?"],
        closing="Best regards",
        signature="Alex Rivera",
    )
    assert assembled.startswith("Hi Maya,\n\nOpening about verified product.")
    assert assembled.endswith("\n\nBest regards,\nAlex Rivera")
    assert validate_email_layout(assembled) == []


def test_email_enrichment_prefers_verified_site_email_and_marks_mx_pattern_unverified(db_session):
    # Stage 1: direct scraped personal email -> verified
    site_emails = [
        {"email": "edward@machenta.example.com", "source_url": "https://machenta.example.com/team", "source_title": "Team"},
        {"email": "hello@machenta.example.com", "source_url": "https://machenta.example.com/contact", "source_title": "Contact"},
    ]
    res1 = enrich_contact_email(
        db_session, full_name="Edward Johns", role_title="CEO", company_name="Machenta",
        company_website="https://machenta.example.com", site_emails=site_emails,
        workspace_id="w1", user_id="u1", campaign_id="c1",
    )
    assert res1["email"] == "edward@machenta.example.com"
    assert res1["status"] == "verified"

    # Stage 3: verified official company inbox when personal email not found
    with patch("app.services.email_enrichment.gemini_service.generate_structured", side_effect=RuntimeError("no key")):
        res2 = enrich_contact_email(
            db_session, full_name="Vitalis Vosylius", role_title="CTO", company_name="Machenta",
            company_website="https://machenta.example.com",
            site_emails=[{"email": "founders@machenta.example.com", "source_url": "https://machenta.example.com/contact", "source_title": "Contact"}],
            workspace_id="w1", user_id="u1", campaign_id="c1",
        )
    assert res2["email"] == "founders@machenta.example.com"
    assert res2["status"] == "verified"

    # Stage 4: MX-valid domain with no published email -> strictly 'unverified', NEVER 'verified'
    with patch("app.services.email_enrichment.gemini_service.generate_structured", side_effect=RuntimeError("no key")), \
         patch("app.services.email_enrichment.check_domain_has_mx", return_value=True):
        res3 = enrich_contact_email(
            db_session, full_name="Evan Wineland", role_title="CEO", company_name="Weave Robotics",
            company_website="https://weaverobotics.com", site_emails=[],
            workspace_id="w1", user_id="u1", campaign_id="c1",
        )
    assert res3["email"] == "evan@weaverobotics.com"
    assert res3["status"] == "unverified"


def test_resume_link_included_in_assembled_email_and_campaign_api(client):
    from tests.conftest import auth_headers, register_user

    body = assemble_formatted_email(
        salutation="Hi Maya,",
        body_paragraphs=["Saw your robotics work.", "I built MuJoCo pipelines.", "Open to a quick chat?"],
        closing="Best,",
        signature="Alex Rivera",
        resume_link_url="https://drive.google.com/file/d/example/view",
    )
    assert "Resume: https://drive.google.com/file/d/example/view" in body
    assert validate_email_layout(body) == []

    hdr = auth_headers(register_user(client, "rlink@example.com")["access_token"])
    bad = client.post(
        "/api/v1/campaigns",
        json={
            "name": "Bad Link Campaign",
            "natural_language_prompt": "Find seed AI startups in US",
            "config": {"target_roles": ["Backend"]},
            "include_resume_link": True,
            "resume_link_url": "",
        },
        headers=hdr,
    )
    assert bad.status_code == 400

    ok = client.post(
        "/api/v1/campaigns",
        json={
            "name": "Resume Link Campaign",
            "natural_language_prompt": "Find seed AI startups in US",
            "config": {"target_roles": ["Backend"]},
            "include_resume_link": True,
            "resume_link_url": "https://drive.google.com/file/d/example/view",
        },
        headers=hdr,
    )
    assert ok.status_code == 201
    assert ok.json()["include_resume_link"] is True
    assert ok.json()["resume_link_url"] == "https://drive.google.com/file/d/example/view"


def test_refine_prompt_endpoint_and_admin_full_ops(client, db_session):
    from app.schemas.campaign import RefinePromptResponse
    from tests.conftest import auth_headers, create_super_admin, register_user

    hdr = auth_headers(register_user(client, "refine@example.com")["access_token"])
    mocked = RefinePromptResponse(
        original_prompt="find robotics startups in us and india",
        refined_prompt="Find seed to Series A robotics startups in the US and India targeting founders and CTOs for robotics software roles.",
        improvements=["Clarified target decision-makers and role focus"],
    )
    with patch("app.api.v1.campaigns.refine_campaign_prompt", return_value=mocked):
        r = client.post("/api/v1/campaigns/refine-prompt", json={"prompt": "find robotics startups in us and india"}, headers=hdr)
    assert r.status_code == 200
    assert "robotics startups" in r.json()["refined_prompt"].lower()

    admin_hdr = auth_headers(create_super_admin(db_session, client)["access_token"])
    assert client.get("/api/v1/admin/campaigns", headers=admin_hdr).status_code == 200
    assert client.get("/api/v1/admin/jobs", headers=admin_hdr).status_code == 200
    assert client.get("/api/v1/admin/ai-requests", headers=admin_hdr).status_code == 200
    assert client.get("/api/v1/admin/models", headers=admin_hdr).status_code == 200


def test_deep_research_routing_and_markdown_structuring(db_session):
    from types import SimpleNamespace
    from unittest.mock import MagicMock
    from app.schemas.ai import DiscoveryOutputSchema
    from app.services.gemini_service import GeminiService
    from app.services.settings_service import upsert_setting

    upsert_setting(db_session, key="gemini_api_key", category="gemini", is_secret=True, secret_plaintext="AIzaTestKey1234567890")
    upsert_setting(db_session, key="gemini_config", category="gemini", value_json={
        "default_model": "gemini-3.8-flash",
        "generation_model": "gemini-3.8-flash",
        "evaluation_model": "gemini-3.5-flash",
        "research_model": "deep-research-preview-04-2026",
        "fallback_model": "gemini-2.5-flash",
        "temperature": 0.2,
        "max_output_tokens": 2048,
        "timeout_seconds": 30,
        "requests_per_minute_limit": 100,
        "enable_search_grounding": True,
        "enable_url_context": True,
    })
    db_session.commit()

    dr_markdown = "## Discovered Robotics Startups\n1. **SynthBot** (https://synthbot.example.com) - Seed robotics startup."
    structured_json = '{"companies": [{"name": "SynthBot", "website": "https://synthbot.example.com", "industry": "Robotics", "stage": "Seed"}]}'

    fake_client = MagicMock()
    fake_client.models.generate_content.return_value = SimpleNamespace(text=structured_json, candidates=[], usage_metadata=None)
    svc = GeminiService()

    with patch.object(svc, "_build_client", return_value=fake_client), \
         patch("app.services.gemini_service.execute_deep_research_interaction", return_value=(dr_markdown, [{"url": "https://synthbot.example.com", "title": "SynthBot"}], {"prompt_tokens": 200, "completion_tokens": 500, "total_tokens": 700})) as dr_mock:
        out, sources = svc.generate_structured(
            db_session, agent_name="company_discovery_agent", operation_type="research",
            system_instruction="find startups", user_prompt="robotics startups", response_schema=DiscoveryOutputSchema,
        )
    assert dr_mock.called
    assert out.companies[0].name == "SynthBot"
    assert sources[0]["url"] == "https://synthbot.example.com"
    # Verify evaluation_model (gemini-3.5-flash) structured the markdown report
    assert fake_client.models.generate_content.call_args.kwargs["model"] == "gemini-3.5-flash"


def test_configurable_max_companies_per_campaign(client, db_session):
    from tests.conftest import auth_headers, create_super_admin, register_user

    admin = create_super_admin(db_session, client)
    admin_hdr = auth_headers(admin["access_token"])
    user = register_user(client, "limits@example.com", full_name="Limits Tester")
    user_hdr = auth_headers(user["access_token"])

    # Admin increases limit to 120 companies per campaign
    upd = client.put(
        "/api/v1/admin/settings/research",
        json={"search_provider": "gemini_google_search", "daily_search_quota": 1000, "max_companies_per_campaign": 120},
        headers=admin_hdr,
    )
    assert upd.status_code == 200
    assert upd.json()["max_companies_per_campaign"] == 120

    # User endpoint reflects live configured cap
    limits = client.get("/api/v1/campaigns/limits", headers=user_hdr)
    assert limits.status_code == 200
    assert limits.json()["max_companies_per_campaign"] == 120

    # Creating a campaign with 75 companies (above old 50 cap) now succeeds
    ok = client.post(
        "/api/v1/campaigns",
        json={
            "name": "High Volume AI Outreach",
            "natural_language_prompt": "Find 75 seed AI startups in US & Europe for full-stack roles",
            "target_company_count": 75,
            "config": {"target_roles": ["Full-Stack Engineer"], "industries": ["AI"], "geographies": ["US"]},
        },
        headers=user_hdr,
    )
    assert ok.status_code == 201, ok.text
    assert ok.json()["target_company_count"] == 75

    # Exceeding configured cap (125 > 120) returns 400
    over = client.post(
        "/api/v1/campaigns",
        json={
            "name": "Over Limit Campaign",
            "natural_language_prompt": "Find 125 seed AI startups in US & Europe for full-stack roles",
            "target_company_count": 125,
            "config": {"target_roles": ["Full-Stack Engineer"], "industries": ["AI"], "geographies": ["US"]},
        },
        headers=user_hdr,
    )
    assert over.status_code == 400

