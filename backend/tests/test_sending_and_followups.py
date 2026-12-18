from __future__ import annotations

from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock, patch

from app.models.campaign import Campaign
from app.models.contact import Contact
from app.models.delivery import Followup, SentEmail
from app.models.draft import EmailDraft
from app.models.email_integration import EmailIntegration
from app.models.research import Company
from app.services.email_providers.base import EmailProviderError, SendEmailResult
from app.services.followup_service import process_due_followups_batch
from tests.conftest import auth_headers, register_user


def _seed(db, uid: str, wid: str, recipient: str = "founder@startup.example.com", sender: str = "candidate@example.com"):
    integ = EmailIntegration(workspace_id=wid, user_id=uid, provider="smtp", email_address=sender, status="connected", is_default=True, smtp_host="smtp.example.com", smtp_port=587, smtp_username="u")
    db.add(integ)
    camp = Campaign(workspace_id=wid, user_id=uid, name="Sending Test", natural_language_prompt="Find startups", followups_enabled=True, followup_delay_days=3, max_followups=2, daily_limit=5)
    db.add(camp)
    db.flush()
    comp = Company(workspace_id=wid, user_id=uid, campaign_id=camp.id, name="StartupOne", website="https://startup.example.com", normalized_domain="startup.example.com")
    db.add(comp)
    db.flush()
    contact = Contact(workspace_id=wid, user_id=uid, campaign_id=camp.id, company_id=comp.id, full_name="Alex Founder", role_title="Founder", email=recipient, email_verification_status="verified")
    db.add(contact)
    db.flush()
    draft = EmailDraft(workspace_id=wid, user_id=uid, campaign_id=camp.id, company_id=comp.id, contact_id=contact.id, subject="Backend internship", body="Hello Alex, concise personalized note.", content_hash=f"h-{recipient}", word_count=85, audit_passed=True, status="AWAITING_APPROVAL")
    db.add(draft)
    db.commit()
    return integ, camp, comp, contact, draft


def test_approval_duplicate_prevention_and_reply_cancels_followups(client, db_session):
    reg = register_user(client, "sender@example.com")
    hdr = auth_headers(reg["access_token"])
    integ, camp, comp, contact, draft = _seed(db_session, reg["user"]["id"], reg["user"]["workspace_id"])

    # Unapproved send blocked
    blocked = client.post(f"/api/v1/drafts/{draft.id}/send", headers=hdr)
    assert blocked.status_code == 400 and "approval" in blocked.json()["detail"].lower()

    # Approve and send
    assert client.post(f"/api/v1/drafts/{draft.id}/approve", headers=hdr).status_code == 200
    fake = MagicMock()
    fake.send_email.return_value = SendEmailResult(provider_message_id="msg-001", provider_thread_id="thr-001")
    with patch("app.services.sending_service.get_email_provider_client", return_value=fake):
        sent = client.post(f"/api/v1/drafts/{draft.id}/send", headers=hdr)
    assert sent.status_code == 200 and sent.json()["provider_message_id"] == "msg-001"
    sent_id = sent.json()["sent_email_id"]

    # Duplicate prevented
    with patch("app.services.sending_service.get_email_provider_client", return_value=fake):
        assert client.post(f"/api/v1/drafts/{draft.id}/send", headers=hdr).status_code == 400

    # Followups scheduled and cancelled on reply
    assert len(client.get("/api/v1/outreach/followups", headers=hdr).json()) == 2
    rep = client.post("/api/v1/outreach/replies", json={"sent_email_id": sent_id, "sender_email": "founder@startup.example.com", "subject": "Re: Backend", "body_snippet": "Happy to chat next Tuesday!"}, headers=hdr)
    assert rep.status_code == 201 and rep.json()["sentiment"] == "positive"
    assert all(f["status"] == "cancelled_reply" for f in client.get("/api/v1/outreach/followups", headers=hdr).json())


def test_suppression_expired_oauth_and_due_followup_worker(client, db_session):
    reg = register_user(client, "optout@example.com")
    hdr = auth_headers(reg["access_token"])
    uid, wid = reg["user"]["id"], reg["user"]["workspace_id"]
    integ, camp, comp, contact, draft = _seed(db_session, uid, wid, recipient="blocked@startup.example.com")

    client.post("/api/v1/outreach/suppression", json={"email": "blocked@startup.example.com", "reason": "opt_out"}, headers=hdr)
    client.post(f"/api/v1/drafts/{draft.id}/approve", headers=hdr)
    assert client.post(f"/api/v1/drafts/{draft.id}/send", headers=hdr).status_code == 400

    # Expired OAuth
    _, _, _, _, draft2 = _seed(db_session, uid, wid, recipient="active@other.example.com", sender="candidate2@example.com")
    client.post(f"/api/v1/drafts/{draft2.id}/approve", headers=hdr)
    with patch("app.services.sending_service.get_email_provider_client", side_effect=EmailProviderError("Gmail token expired", is_auth_error=True)):
        assert client.post(f"/api/v1/drafts/{draft2.id}/send", headers=hdr).status_code == 400

    # Due followup executes cleanly
    sent = SentEmail(workspace_id=wid, user_id=uid, campaign_id=camp.id, email_draft_id=draft.id, contact_id=contact.id, email_integration_id=integ.id, sender_email=integ.email_address, recipient_email="ok@startup.example.com", subject="Init", body="Init body", sequence_step=0, idempotency_key="idem-fu-1", provider="smtp", provider_message_id="m0", provider_thread_id="t0", delivery_status="sent")
    db_session.add(sent)
    db_session.flush()
    fu = Followup(workspace_id=wid, user_id=uid, campaign_id=camp.id, sent_email_id=sent.id, step_number=1, subject="Re: Init", body="Following up.", scheduled_for=datetime.now(timezone.utc) - timedelta(hours=1), status="scheduled")
    db_session.add(fu)
    db_session.commit()

    fake = MagicMock()
    fake.send_email.return_value = SendEmailResult(provider_message_id="m1", provider_thread_id="t0")
    with patch("app.services.followup_service.get_email_provider_client", return_value=fake):
        assert process_due_followups_batch(db_session)["sent"] == 1
    db_session.refresh(fu)
    assert fu.status == "sent"
