from __future__ import annotations

from unittest.mock import patch

from app.schemas.campaign import CampaignConfigSchema, InterpretCampaignResponse
from app.schemas.resume import CandidateProfileSchema, ExperienceEntry, ProjectEntry
from tests.conftest import (
    auth_headers,
    make_minimal_pdf_bytes,
    make_synthetic_docx_bytes,
    register_user,
)


def test_resume_upload_docx_pdf_versioning_and_manual_correction(client):
    u = register_user(client, "candidate1@example.com", full_name="Synthetic Dev")
    hdr = auth_headers(u["access_token"])

    fake_profile = CandidateProfileSchema(
        name="Jordan Synthetic",
        email="candidate1@example.com",
        location="Bengaluru, India",
        professional_summary="Backend and GenAI engineer",
        experience=[
            ExperienceEntry(
                company="Synthetic Labs", role="Backend Intern", start_date="2025-05", end_date="2025-08",
                description="Built FastAPI ingestion service", technologies=["Python", "FastAPI", "PostgreSQL"],
                demonstrated_achievements=["Cut p95 API latency by 42%"],
            )
        ],
        projects=[
            ProjectEntry(
                name="VectorSearch Engine", description="Hybrid BM25 and dense vector retriever",
                technologies=["Python", "FAISS", "Redis"], results=["Indexed 200k docs"],
                relevant_links=["https://github.com/synthetic/vector-engine"],
            )
        ],
        skills=["Python", "FastAPI", "PostgreSQL", "FAISS", "Redis"],
        explicit_skills=["Python", "FastAPI", "PostgreSQL", "FAISS"],
        inferred_skills=["Redis"],
        github_url="https://github.com/synthetic",
    )

    docx = make_synthetic_docx_bytes(["Jordan Synthetic", "candidate1@example.com | https://github.com/synthetic", "Python FastAPI PostgreSQL"])
    with patch("app.services.resume_parser.gemini_service.generate_structured", return_value=(fake_profile, [])):
        r1 = client.post("/api/v1/resumes/upload", files={"file": ("resume_v1.docx", docx, "application/vnd.openxmlformats-officedocument.wordprocessingml.document")}, headers=hdr)
    assert r1.status_code == 201, r1.text
    d1 = r1.json()
    assert d1["version_number"] == 1 and d1["parse_status"] == "parsed"

    edited = fake_profile.model_dump()
    edited["location"] = "San Francisco, CA"
    upd = client.patch(f"/api/v1/resumes/{d1['id']}/profile", json={"profile": edited, "change_summary": "Corrected location"}, headers=hdr)
    assert upd.status_code == 200 and upd.json()["current_profile_version_number"] == 2
    assert len(client.get(f"/api/v1/resumes/{d1['id']}/versions", headers=hdr).json()) == 2

    pdf = make_minimal_pdf_bytes("Jordan Synthetic Python FastAPI Resume https://github.com/synthetic")
    with patch("app.services.resume_parser.gemini_service.generate_structured", return_value=(fake_profile, [])):
        r2 = client.post("/api/v1/resumes/upload", files={"file": ("resume_v2.pdf", pdf, "application/pdf")}, headers=hdr)
    assert r2.status_code == 201 and r2.json()["version_number"] == 2
    assert len(client.get("/api/v1/resumes", headers=hdr).json()) == 2


def test_resume_validation_rejects_bad_files_and_empty_resume(client):
    hdr = auth_headers(register_user(client, "validator@example.com")["access_token"])
    assert client.post("/api/v1/resumes/upload", files={"file": ("bad.exe", b"MZ123", "application/octet-stream")}, headers=hdr).status_code == 400
    assert client.post("/api/v1/resumes/upload", files={"file": ("fake.pdf", b"NOT_PDF", "application/pdf")}, headers=hdr).status_code == 400
    js_pdf = b"%PDF-1.4\n1 0 obj << /JavaScript (alert(1)) >> endobj\n"
    assert client.post("/api/v1/resumes/upload", files={"file": ("evil.pdf", js_pdf, "application/pdf")}, headers=hdr).status_code == 400
    empty_resp = client.post("/api/v1/resumes/upload", files={"file": ("empty.docx", make_synthetic_docx_bytes([]), "application/vnd.openxmlformats-officedocument.wordprocessingml.document")}, headers=hdr)
    assert empty_resp.status_code == 201 and empty_resp.json()["parse_status"] == "failed"


def test_campaign_interpreter_and_lifecycle_controls(client):
    hdr = auth_headers(register_user(client, "camp@example.com")["access_token"])
    assert client.post("/api/v1/campaigns/interpret", json={"prompt": "Find seed AI startups in India and US for backend internships."}, headers=hdr).status_code == 503

    mock_res = InterpretCampaignResponse(
        original_prompt="Find seed AI startups in India and US for backend internships.",
        suggested_name="Seed AI Backend Internships",
        config=CampaignConfigSchema(target_roles=["Backend Engineer"], industries=["AI"], geographies=["India", "US"], company_stages=["Seed"]),
    )
    with patch("app.api.v1.campaigns.interpret_campaign_prompt", return_value=mock_res):
        ok = client.post("/api/v1/campaigns/interpret", json={"prompt": mock_res.original_prompt}, headers=hdr)
    assert ok.status_code == 200 and ok.json()["config"]["geographies"] == ["India", "US"]

    created = client.post("/api/v1/campaigns", json={"name": mock_res.suggested_name, "natural_language_prompt": mock_res.original_prompt, "config": mock_res.config.model_dump()}, headers=hdr)
    assert created.status_code == 201
    cid = created.json()["id"]
    assert client.post(f"/api/v1/campaigns/{cid}/pause", headers=hdr).json()["status"] == "PAUSED"
    assert client.post(f"/api/v1/campaigns/{cid}/cancel", headers=hdr).json()["status"] == "CANCELLED"
