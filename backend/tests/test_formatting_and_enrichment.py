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
