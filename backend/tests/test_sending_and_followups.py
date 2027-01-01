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
from tests.conftest import auth_headers, create_super_admin, register_user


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


def test_manual_per_email_and_bulk_followup_job(client, db_session):
    from app.services.followup_service import execute_manual_bulk_followup_job

    reg = register_user(client, "manualfu@example.com")
    hdr = auth_headers(reg["access_token"])
    uid, wid = reg["user"]["id"], reg["user"]["workspace_id"]
    integ, camp, _, _, draft1 = _seed(db_session, uid, wid, recipient="f1@startup1.example.com")
    _, _, _, _, draft2 = _seed(db_session, uid, wid, recipient="f2@startup2.example.com", sender="c2@example.com")

    fake = MagicMock()
    fake.send_email.return_value = SendEmailResult(provider_message_id="msg-init", provider_thread_id="thr-init")
    client.post(f"/api/v1/drafts/{draft1.id}/approve", headers=hdr)
    client.post(f"/api/v1/drafts/{draft2.id}/approve", headers=hdr)
    with patch("app.services.sending_service.get_email_provider_client", return_value=fake):
        s1 = client.post(f"/api/v1/drafts/{draft1.id}/send", headers=hdr).json()["sent_email_id"]
        s2 = client.post(f"/api/v1/drafts/{draft2.id}/send", headers=hdr).json()["sent_email_id"]

    # 1. Per-email manual follow-up button works
    with patch("app.services.followup_service.get_email_provider_client", return_value=fake):
        fu1 = client.post(f"/api/v1/outreach/sent/{s1}/followup", json={}, headers=hdr)
    assert fu1.status_code == 200, fu1.text
    assert fu1.json()["step_number"] == 1
    assert fu1.json()["subject"].startswith("Re:")

    # 2. If f1 replies, further manual follow-up is blocked
    client.post("/api/v1/outreach/replies", json={"sent_email_id": s1, "sender_email": "f1@startup1.example.com", "subject": "Re: Hi", "body_snippet": "Let's chat!"}, headers=hdr)
    with patch("app.services.followup_service.get_email_provider_client", return_value=fake):
        blocked = client.post(f"/api/v1/outreach/sent/{s1}/followup", json={}, headers=hdr)
    assert blocked.status_code == 400 and "replied" in blocked.json()["detail"].lower()

    # 3. Start bulk follow-up job -> queues only eligible unreplied s2
    with patch("app.api.v1.outreach.run_manual_bulk_followups_task.delay") as mock_delay:
        started = client.post("/api/v1/outreach/followups/start-all", json={"min_days_since_last": 0}, headers=hdr)
    assert started.status_code == 200, started.text
    assert started.json()["queued_count"] == 1
    job_id = started.json()["job_id"]
    assert mock_delay.called

    with patch("app.services.followup_service.get_email_provider_client", return_value=fake):
        summary = execute_manual_bulk_followup_job(db_session, workspace_id=wid, user_id=uid, job_id=job_id, sent_email_ids=[s2])
    assert summary["sent"] == 1 and summary["skipped"] == 0


def test_bounce_autosuppression_ooo_triage_contact_switcher_and_proof_followup(client, db_session):
    from app.models.contact import CandidateMatch
    from app.services.bounce_service import extract_bounced_recipients_from_dsn, record_hard_bounce

    reg = register_user(client, "deliverability@example.com", full_name="Yash Builder")
    hdr = auth_headers(reg["access_token"])
    uid, wid = reg["user"]["id"], reg["user"]["workspace_id"]
    integ, camp, comp, ceo_contact, draft = _seed(db_session, uid, wid, recipient="ceo@spade.example.com")

    # Add a technical CTO contact on the same company + CandidateMatch with a secondary proof point
    cto_contact = Contact(
        workspace_id=wid, user_id=uid, campaign_id=camp.id, company_id=comp.id,
        full_name="Cooper Hart", role_title="Co-Founder & CTO",
        email="cooper@spade.example.com", email_verification_status="verified",
    )
    db_session.add(cto_contact)
    db_session.add(CandidateMatch(
        workspace_id=wid, campaign_id=camp.id, company_id=comp.id,
        fit_score=91, matching_skills=["Python", "FastAPI"],
        relevant_projects=["Built low-latency vector indexing cutting p99 from 180ms to 28ms"],
    ))
    db_session.commit()

    # 1. Draft list includes conversion_score, fit_score, and alternate_contacts
    listed = client.get(f"/api/v1/drafts?campaign_id={camp.id}", headers=hdr).json()
    assert len(listed) == 1
    assert listed[0]["fit_score"] == 91.0
    assert listed[0]["conversion_score"] >= 70
    assert len(listed[0]["alternate_contacts"]) == 2

    # 2. 1-click contact switcher updates recipient to CTO and swaps salutation with 0 duplicate drafts
    sw = client.patch(f"/api/v1/drafts/{draft.id}/contact", json={"contact_id": cto_contact.id, "regenerate": False}, headers=hdr)
    assert sw.status_code == 200, sw.text
    assert sw.json()["contact_id"] == cto_contact.id
    assert sw.json()["contact_email"] == "cooper@spade.example.com"
    assert sw.json()["body"].startswith("Hi Cooper,")
    assert len(client.get(f"/api/v1/drafts?campaign_id={camp.id}", headers=hdr).json()) == 1

    # 3. Send initial email -> receive OOO ("out of the office") -> classified as auto_reply, excluded from analytics replies, and allows later follow-up with secondary proof point
    client.post(f"/api/v1/drafts/{draft.id}/approve", headers=hdr)
    fake = MagicMock()
    fake.send_email.return_value = SendEmailResult(provider_message_id="msg-spade", provider_thread_id="thr-spade")
    with patch("app.services.sending_service.get_email_provider_client", return_value=fake):
        sent_res = client.post(f"/api/v1/drafts/{draft.id}/send", headers=hdr)
    assert sent_res.status_code == 200
    sent_id = sent_res.json()["sent_email_id"]

    ooo = client.post("/api/v1/outreach/replies", json={
        "sent_email_id": sent_id, "sender_email": "cooper@spade.example.com",
        "subject": "Re: Backend internship", "body_snippet": "Hi there, I'm out of the office for the holidays, returning Jan 4.",
    }, headers=hdr)
    assert ooo.status_code == 201 and ooo.json()["sentiment"] == "auto_reply"
    assert client.get("/api/v1/analytics/overview", headers=hdr).json()["replies_received"] == 0

    with patch("app.services.followup_service.get_email_provider_client", return_value=fake):
        fu_res = client.post(f"/api/v1/outreach/sent/{sent_id}/followup", json={}, headers=hdr)
    assert fu_res.status_code == 200
    sent_fu_body = fake.send_email.call_args.kwargs["body"]
    assert "Built low-latency vector indexing cutting p99 from 180ms to 28ms" in sent_fu_body

    # 4. DSN hard bounce parsing & auto-suppression (ignoring transient delay notices)
    delay_dsn = b"From: mailer-daemon@googlemail.com\r\nSubject: Delivery Status Notification (Delay)\r\n\r\nDelivery delayed to cooper@spade.example.com. Will retry."
    assert extract_bounced_recipients_from_dsn(delay_dsn, {"cooper@spade.example.com"}, "deliverability@example.com") == set()

    hard_dsn = b"From: mailer-daemon@googlemail.com\r\nSubject: Delivery Status Notification (Failure)\r\n\r\nFinal-Recipient: rfc822; cooper@spade.example.com\r\nStatus: 5.1.1 Address not found."
    bounced_set = extract_bounced_recipients_from_dsn(hard_dsn, {"cooper@spade.example.com"}, "deliverability@example.com")
    assert bounced_set == {"cooper@spade.example.com"}

    # Base64-encoded MIME DSN with 550 5.4.1 diagnostic is also decoded and summarized
    import base64
    from app.services.bounce_service import extract_dsn_error_summary
    b64_payload = base64.b64encode(
        b"Your message to animesh@microagi.example.com was blocked.\r\n550 5.4.1 Recipient address rejected: Access denied."
    ).decode()
    b64_dsn = (
        f"From: Mail Delivery Subsystem <mailer-daemon@googlemail.com>\r\n"
        f"Subject: Delivery Status Notification (Failure)\r\n"
        f"MIME-Version: 1.0\r\nContent-Type: text/plain; charset=utf-8\r\nContent-Transfer-Encoding: base64\r\n\r\n"
        f"{b64_payload}"
    ).encode()
    assert extract_bounced_recipients_from_dsn(b64_dsn, {"animesh@microagi.example.com"}, "deliverability@example.com") == {"animesh@microagi.example.com"}
    assert "550 5.4.1" in extract_dsn_error_summary(b64_dsn)
    assert record_hard_bounce(db_session, workspace_id=wid, bounced_email="cooper@spade.example.com") >= 1
    db_session.commit()

    assert any(s["email"] == "cooper@spade.example.com" and s["reason"] == "hard_bounce" for s in client.get("/api/v1/outreach/suppression", headers=hdr).json())
    assert client.get("/api/v1/analytics/overview", headers=hdr).json()["delivery_failures"] >= 1


def test_send_draft_to_multiple_contacts_with_personalized_greetings_and_unique_tracking(client, db_session):
    reg = register_user(client, "multisend@example.com", full_name="Yash Builder")
    hdr = auth_headers(reg["access_token"])
    uid, wid = reg["user"]["id"], reg["user"]["workspace_id"]
    integ, camp, comp, ceo_contact, draft = _seed(db_session, uid, wid, recipient="oban@spade.example.com")
    ceo_contact.full_name = "Oban MacTavish"
    camp.include_resume_link = True
    camp.resume_link_url = "https://cv.yashgoyal.site/"
    draft.body = "Hi Oban,\n\nI saw Spade's transaction enrichment API and built backend microservices.\n\nWould you be open to a quick 10-minute chat this week?\n\nBest,\nYash Builder\nResume: https://cv.yashgoyal.site/?v=cm-init1"

    cto_contact = Contact(
        workspace_id=wid, user_id=uid, campaign_id=camp.id, company_id=comp.id,
        full_name="Cooper Hart", role_title="Co-Founder & CTO",
        email="cooper@spade.example.com", email_verification_status="verified",
    )
    talent_contact = Contact(
        workspace_id=wid, user_id=uid, campaign_id=camp.id, company_id=comp.id,
        full_name="Maya Lin", role_title="Talent Acquisition Lead",
        email="maya@spade.example.com", email_verification_status="verified",
    )
    db_session.add_all([cto_contact, talent_contact])
    db_session.commit()

    fake = MagicMock()
    fake.send_email.side_effect = [
        SendEmailResult(provider_message_id="msg-1", provider_thread_id="thr-1"),
        SendEmailResult(provider_message_id="msg-2", provider_thread_id="thr-2"),
        SendEmailResult(provider_message_id="msg-3", provider_thread_id="thr-3"),
    ]
    with patch("app.services.multi_sending_service.get_email_provider_client", return_value=fake):
        res = client.post(
            f"/api/v1/drafts/{draft.id}/send-multiple",
            json={"contact_ids": [cto_contact.id, ceo_contact.id, talent_contact.id], "ai_personalize_per_person": False},
            headers=hdr,
        )
    assert res.status_code == 200, res.text
    assert res.json()["sent_count"] == 3

    calls = fake.send_email.call_args_list
    assert len(calls) == 3
    assert calls[0].kwargs["recipient_email"] == "cooper@spade.example.com"
    assert calls[0].kwargs["body"].startswith("Hi Cooper,")
    assert calls[1].kwargs["recipient_email"] == "oban@spade.example.com"
    assert calls[1].kwargs["body"].startswith("Hi Oban,")
    assert calls[2].kwargs["recipient_email"] == "maya@spade.example.com"
    assert calls[2].kwargs["body"].startswith("Hi Maya,")

    # Each recipient got a distinct ?v=cm-XXXXX tracking link
    resume_lines = [c.kwargs["body"].splitlines()[-1] for c in calls]
    assert len(set(resume_lines)) == 3
    assert client.get("/api/v1/analytics/overview", headers=hdr).json()["emails_sent"] == 3


def test_gmail_official_safety_limits_rolling_24h_bounce_guard_and_imap_cooldown(client, db_session):
    from app.services.gmail_limits import (
        SAFE_PERSONAL_GMAIL_24H_CAP,
        SAFE_WORKSPACE_GMAIL_24H_CAP,
        acquire_imap_sync_slot,
        effective_mailbox_24h_cap,
        release_imap_sync_slot,
    )

    reg = register_user(client, "gmaillimit@example.com", full_name="Safe Sender")
    hdr = auth_headers(reg["access_token"])
    uid, wid = reg["user"]["id"], reg["user"]["workspace_id"]
    integ, camp, comp, contact, draft = _seed(db_session, uid, wid, recipient="guess@target.example.com", sender="founder@gmail.com")
    integ.smtp_host = "smtp.gmail.com"
    camp.daily_limit = 100
    reg_user_obj = db_session.get(type(integ).__mro__[0], uid) if False else None
    contact.email_verification_status = "unverified"
    db_session.commit()

    # 1. Personal @gmail.com is capped at 45/rolling-24h even if user/campaign asks for 100; Workspace custom domain caps at 80
    assert effective_mailbox_24h_cap(integ, 100, 100) == SAFE_PERSONAL_GMAIL_24H_CAP
    ws_integ = EmailIntegration(workspace_id=wid, user_id=uid, provider="smtp", email_address="me@company.edu.in", smtp_host="smtp.gmail.com")
    assert effective_mailbox_24h_cap(ws_integ, 100, 100) == SAFE_WORKSPACE_GMAIL_24H_CAP

    # 2. Seed 5 hard bounces in the last 24h ( spaced >2m ago so per-minute burst cap doesn't fire first ) -> blocks unverified guess!
    past_ts = datetime.now(timezone.utc) - timedelta(hours=3)
    for i in range(5):
        db_session.add(SentEmail(
            workspace_id=wid, user_id=uid, campaign_id=camp.id, email_integration_id=integ.id,
            sender_email="founder@gmail.com", recipient_email=f"bounced{i}@bad.example.com",
            subject="Hi", body="Body", sequence_step=0, idempotency_key=f"bg-{i}",
            provider="smtp", delivery_status="bounced", sent_at=past_ts,
        ))
    db_session.commit()

    client.post(f"/api/v1/drafts/{draft.id}/approve", headers=hdr)
    blocked = client.post(f"/api/v1/drafts/{draft.id}/send", headers=hdr)
    assert blocked.status_code == 400
    assert "bounce protection active" in blocked.json()["detail"].lower()

    # Verified recipient is still allowed when bounce protection blocks unverified guesses
    contact.email_verification_status = "verified"
    db_session.commit()
    fake = MagicMock()
    fake.send_email.return_value = SendEmailResult(provider_message_id="m-safe", provider_thread_id="t-safe")
    with patch("app.services.sending_service.get_email_provider_client", return_value=fake):
        ok_send = client.post(f"/api/v1/drafts/{draft.id}/send", headers=hdr)
    assert ok_send.status_code == 200

    # 3. Mailbox health endpoint reports rolling 24h usage (including bounces) and safe caps
    mh = client.get("/api/v1/outreach/mailbox-health", headers=hdr)
    assert mh.status_code == 200
    assert mh.json()[0]["bounced_24h"] == 5 and mh.json()[0]["used_24h"] == 6

    # 4. IMAP sync slot enforces single connection + cooldown
    ok1, tok1 = acquire_imap_sync_slot("founder@gmail.com", manual=False)
    assert ok1 is True
    ok2, _ = acquire_imap_sync_slot("founder@gmail.com", manual=False)
    assert ok2 is False
    release_imap_sync_slot("founder@gmail.com", tok1)



def test_admin_custom_email_compose_rbac_preflight_and_send(client, db_session):
    regular = register_user(client, "member@example.com")
    reg_hdr = auth_headers(regular["access_token"])
    uid, wid = regular["user"]["id"], regular["user"]["workspace_id"]
    integ, _, _, _, _ = _seed(db_session, uid, wid, sender="shikha@example.com")

    # Non-admin users strictly blocked (403) across all compose endpoints
    assert client.get("/api/v1/admin/compose/accounts", headers=reg_hdr).status_code == 403
    assert client.post("/api/v1/admin/compose/preflight", json={"integration_id": integ.id}, headers=reg_hdr).status_code == 403
    assert client.post("/api/v1/admin/compose/send", json={"integration_id": integ.id}, headers=reg_hdr).status_code == 403

    # Super Admin lists connected mailboxes across workspaces
    admin_login = create_super_admin(db_session, client, "rootadmin@example.com")
    adm_hdr = auth_headers(admin_login["access_token"])
    acc_resp = client.get("/api/v1/admin/compose/accounts", headers=adm_hdr)
    assert acc_resp.status_code == 200
    assert any(a["id"] == integ.id and a["email_address"] == "shikha@example.com" for a in acc_resp.json()["accounts"])

    # Suppressed recipient blocked in preflight unless override_suppression=True
    client.post("/api/v1/outreach/suppression", json={"email": "optedout@startup.example.com", "reason": "opt_out"}, headers=reg_hdr)
    pf_blocked = client.post(
        "/api/v1/admin/compose/preflight",
        json={
            "integration_id": integ.id,
            "to_emails": ["optedout@startup.example.com"],
            "subject": "Quick check-in",
            "body": "Hi team,\n\nChecking in.\n\nBest,\nShikha",
        },
        headers=adm_hdr,
    )
    assert pf_blocked.status_code == 200 and pf_blocked.json()["can_send"] is False
    assert any("suppressed" in b.lower() for b in pf_blocked.json()["blockers"])

    # Valid send with Cc, Bcc, Reply-To, In-Reply-To, and tracked resume link succeeds & logs SentEmail
    fake = MagicMock()
    fake.send_email.return_value = SendEmailResult(provider_message_id="<custom-001@example.com>", provider_thread_id="thr-custom-1")
    with patch("app.services.custom_email_service.get_email_provider_client", return_value=fake):
        send_resp = client.post(
            "/api/v1/admin/compose/send",
            json={
                "integration_id": integ.id,
                "sender_display_name": "Shikha Bhadoria",
                "to_emails": ["Kaisin <kaisin@startup.example.com>"],
                "cc_emails": ["team@startup.example.com"],
                "bcc_emails": ["archive@startup.example.com"],
                "in_reply_to_message_id": "<orig@mail.gmail.com>",
                "references_header": "<orig@mail.gmail.com>",
                "subject": "Re: Wonderland and backend engineering",
                "body": "Hi Kaisin,\n\nLooking forward to our 8 PM PST call.\n\nBest regards,\nShikha",
                "include_resume_link": True,
                "resume_link_url": "https://resume.example.com/shikha.pdf",
                "schedule_followups": True,
                "followup_delay_days": 3,
                "max_followups": 1,
            },
            headers=adm_hdr,
        )
    assert send_resp.status_code == 200 and send_resp.json()["sent_count"] == 1
    call_kwargs = fake.send_email.call_args.kwargs
    assert call_kwargs["sender_display_name"] == "Shikha Bhadoria"
    assert call_kwargs["recipient_email"] == "kaisin@startup.example.com"
    assert call_kwargs["cc_emails"] == ["team@startup.example.com"]
    assert call_kwargs["bcc_emails"] == ["archive@startup.example.com"]
    assert call_kwargs["in_reply_to_message_id"] == "<orig@mail.gmail.com>"
    assert "?v=cm-" in call_kwargs["body"]

    # Sending a second custom email to the exact same recipient increments sequence_step without UniqueConstraint collision
    with patch("app.services.custom_email_service.get_email_provider_client", return_value=fake):
        second_resp = client.post(
            "/api/v1/admin/compose/send",
            json={
                "integration_id": integ.id,
                "to_emails": ["kaisin@startup.example.com"],
                "subject": "Re: Wonderland and backend engineering",
                "body": "Hi Kaisin,\n\nI am online whenever ready!\n\nBest,\nShikha",
            },
            headers=adm_hdr,
        )
    assert second_resp.status_code == 200 and second_resp.json()["sent_count"] == 1



