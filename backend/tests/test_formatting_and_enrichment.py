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
    assert "next week" not in formatted.lower()
    assert "this week or as per your availability" in formatted.lower()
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

    # Generic support inboxes (info@/hello@/contact@) and academic/ex-employer domains are rejected as verified contacts
    from app.services.email_enrichment import _PersonEmailLookupSchema, is_domain_aligned_with_company
    from app.services.contact_ranking import rank_contacts_for_outreach
    from types import SimpleNamespace

    assert is_domain_aligned_with_company("cto@machenta.example.com", "https://machenta.example.com") is True
    assert is_domain_aligned_with_company("aekblaw@media.mit.edu", "https://rendezvousrobotics.com") is False
    assert is_domain_aligned_with_company("zehanw@twitter.com", "https://startup.example.com") is False

    stale_lookup = _PersonEmailLookupSchema(
        email="aekblaw@media.mit.edu",
        source_url="https://media.mit.edu/people/aekblaw",
        is_direct_public_match=True,
    )
    with patch("app.services.email_enrichment.gemini_service.generate_structured", return_value=(stale_lookup, [])), \
         patch("app.services.email_enrichment.check_domain_has_mx", return_value=True):
        res4 = enrich_contact_email(
            db_session, full_name="Ariel Ekblaw", role_title="Co-Founder",
            company_name="Rendezvous", company_website="https://rendezvous.example.com",
            site_emails=[{"email": "info@rendezvous.example.com", "source_url": "https://rendezvous.example.com", "source_title": "Home"}],
            workspace_id="w1", user_id="u1", campaign_id="c1",
        )
    assert res4["email"] == "ariel@rendezvous.example.com"
    assert res4["status"] == "unverified"

    # Technical decision-makers with personal emails outrank CEO, founders@ role inbox, and Board Chair
    c_board = SimpleNamespace(full_name="Board Person", role_title="Co-Founder & Board Chair", email="board@co.example.com", email_verification_status="verified")
    c_role = SimpleNamespace(full_name="CEO Person", role_title="Co-Founder & CEO", email="founders@co.example.com", email_verification_status="verified")
    c_ceo = SimpleNamespace(full_name="CEO Personal", role_title="Co-Founder & CEO", email="ceo@co.example.com", email_verification_status="verified")
    c_cto = SimpleNamespace(full_name="CTO Personal", role_title="Co-Founder & CTO", email="cto@co.example.com", email_verification_status="verified")
    ranked = rank_contacts_for_outreach([c_board, c_role, c_ceo, c_cto], "https://co.example.com")
    assert [c.full_name for c in ranked] == ["CTO Personal", "CEO Personal", "CEO Person", "Board Person"]

    # Company-domain work email beats legacy academic (.edu) or ex-employer off-domain email even on a CTO
    c_ceo_work = SimpleNamespace(full_name="Jerry Zhang", role_title="Co-Founder & CEO", email="jerry@uselemma.example.com", email_verification_status="verified")
    c_cto_edu = SimpleNamespace(full_name="Cole Gawin", role_title="Co-Founder & CTO", email="gawin@usc.edu", email_verification_status="verified")
    assert [c.full_name for c in rank_contacts_for_outreach([c_cto_edu, c_ceo_work], "https://uselemma.example.com")] == ["Jerry Zhang", "Cole Gawin"]

    # Verified Talent Acquisition / Technical Recruiter beats missing-email Founder, while verified CTO/Founder stays #1
    c_founder_no_email = SimpleNamespace(full_name="NoEmail Founder", role_title="Founder & CEO", email="", email_verification_status="missing")
    c_talent_verified = SimpleNamespace(full_name="Maya Talent", role_title="Lead Talent Acquisition & HR", email="maya@co.example.com", email_verification_status="verified")
    c_cto_verified = SimpleNamespace(full_name="Liam CTO", role_title="CTO", email="liam@co.example.com", email_verification_status="verified")
    assert [c.full_name for c in rank_contacts_for_outreach([c_founder_no_email, c_talent_verified, c_cto_verified], "https://co.example.com")] == [
        "Liam CTO", "Maya Talent", "NoEmail Founder",
    ]

    # Honorific stripping (never 'dr@...') and brand-aligned mail domain inference (micro-agi.com on microagi.ai)
    from app.services.email_enrichment import suggest_unverified_pattern
    assert suggest_unverified_pattern("Dr. Christian Piechnick", "wandelbots.example.com") == "christian@wandelbots.example.com"
    assert suggest_unverified_pattern("Dr. Christian Piechnick", "wandelbots.example.com", prefer_dot=True) == "christian.piechnick@wandelbots.example.com"

    with patch("app.services.email_enrichment.gemini_service.generate_structured", side_effect=RuntimeError("no key")), \
         patch("app.services.email_enrichment.check_domain_has_mx", return_value=True):
        res_brand = enrich_contact_email(
            db_session, full_name="Bercan Kilic", role_title="CEO",
            company_name="microagi", company_website="https://www.microagi.ai",
            site_emails=[{"email": "info@micro-agi.com", "source_url": "https://www.microagi.ai", "source_title": "Home", "domain_hint_only": "1"}],
            workspace_id="w1", user_id="u1", campaign_id="c1",
        )
    assert res_brand["email"] == "bercan@micro-agi.com"
    assert res_brand["status"] == "unverified"


def test_resume_link_included_in_assembled_email_and_campaign_api(client):
    from tests.conftest import auth_headers, register_user

    body = assemble_formatted_email(
        salutation="Hi Maya,",
        body_paragraphs=["Saw your robotics work.", "I built MuJoCo pipelines.", "Open to a quick chat?"],
        closing="Best,",
        signature="Alex Rivera",
        resume_link_url="https://drive.google.com/file/d/example/view",
    )
    import re
    assert "Resume: https://drive.google.com/file/d/example/view?v=cm-" in body
    assert re.search(r"Resume: https://drive\.google\.com/file/d/example/view\?v=cm-[a-z0-9]{5}\b", body)
    assert validate_email_layout(body) == []

    # Existing query params preserve prior params and append &v=cm-XXXXX
    from app.services.agents.email_formatter import append_resume_tracking_param
    u1 = append_resume_tracking_param("https://drive.google.com/file/d/123/view?usp=sharing")
    u2 = append_resume_tracking_param("https://cv.yashgoyal.site/", extra_params="ref=robotics&src=kestrel")
    assert re.search(r"\?usp=sharing&v=cm-[a-z0-9]{5}$", u1)
    assert re.search(r"\?ref=robotics&src=kestrel&v=cm-[a-z0-9]{5}$", u2)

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


def test_previously_sent_tags_across_campaigns_without_blocking(client, db_session):
    from datetime import datetime, timezone
    from tests.conftest import auth_headers, register_user
    from app.models.campaign import Campaign
    from app.models.contact import Contact
    from app.models.delivery import SentEmail
    from app.models.draft import EmailDraft
    from app.models.research import Company

    reg = register_user(client, "priorsent@example.com", full_name="Prior Tester")
    hdr = auth_headers(reg["access_token"])
    ws_id = reg["user"]["workspace_id"]
    uid = reg["user"]["id"]

    # Campaign 1: already sent to Hannah at onetriangle.ai
    c1 = Campaign(workspace_id=ws_id, user_id=uid, name="Camp 1", natural_language_prompt="Find AI startups in US")
    c2 = Campaign(workspace_id=ws_id, user_id=uid, name="Camp 2", natural_language_prompt="Find AI startups in US again")
    db_session.add_all([c1, c2])
    db_session.flush()

    co1 = Company(workspace_id=ws_id, user_id=uid, campaign_id=c1.id, name="OneTriangle", website="https://onetriangle.ai", normalized_domain="onetriangle.ai")
    co2 = Company(workspace_id=ws_id, user_id=uid, campaign_id=c2.id, name="OneTriangle", website="https://onetriangle.ai", normalized_domain="onetriangle.ai")
    db_session.add_all([co1, co2])
    db_session.flush()

    ct1 = Contact(workspace_id=ws_id, user_id=uid, campaign_id=c1.id, company_id=co1.id, full_name="Hannah Chung", role_title="CEO", email="hannah@onetriangle.ai", email_verification_status="verified")
    ct2 = Contact(workspace_id=ws_id, user_id=uid, campaign_id=c2.id, company_id=co2.id, full_name="Hannah Chung", role_title="CEO", email="hannah@onetriangle.ai", email_verification_status="verified")
    db_session.add_all([ct1, ct2])
    db_session.flush()

    d1 = EmailDraft(workspace_id=ws_id, user_id=uid, campaign_id=c1.id, company_id=co1.id, contact_id=ct1.id, subject="Subj 1", body="Hi Hannah,\n\nNote 1.\n\nBest,\nPrior", content_hash="h1", word_count=10, status="SENT")
    d2 = EmailDraft(workspace_id=ws_id, user_id=uid, campaign_id=c2.id, company_id=co2.id, contact_id=ct2.id, subject="Subj 2", body="Hi Hannah,\n\nNote 2.\n\nBest,\nPrior", content_hash="h2", word_count=10, status="AWAITING_APPROVAL")
    db_session.add_all([d1, d2])
    db_session.flush()

    db_session.add(SentEmail(
        workspace_id=ws_id, user_id=uid, campaign_id=c1.id, email_draft_id=d1.id, contact_id=ct1.id,
        sender_email="me@example.com", recipient_email="hannah@onetriangle.ai",
        subject="Subj 1", body="Hi Hannah", idempotency_key="prior-test-1", provider="smtp",
        delivery_status="sent", sent_at=datetime.now(timezone.utc),
    ))
    db_session.commit()

    # Draft in Campaign 2 is tagged as previously sent to both company and person, while Campaign 1 draft doesn't self-tag
    drafts = {d["id"]: d for d in client.get("/api/v1/drafts", headers=hdr).json()}
    assert drafts[d1.id]["previously_sent_to_company"] is False
    assert drafts[d1.id]["previously_sent_to_person"] is False
    assert drafts[d2.id]["previously_sent_to_company"] is True
    assert drafts[d2.id]["previously_sent_to_person"] is True

    # Lead in Campaign 2 also shows both previously-sent flags
    leads = {l["id"]: l for l in client.get(f"/api/v1/leads?campaign_id={c2.id}", headers=hdr).json()}
    assert leads[co2.id]["previously_sent_to_company"] is True
    assert leads[co2.id]["previously_sent_to_person"] is True


