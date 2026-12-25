from __future__ import annotations

import json
from pathlib import Path

from app.services.agents.deterministic_validator import run_deterministic_email_checks
from app.services.policy_defaults import DEFAULT_WRITING_POLICY
from app.services.web_research import normalize_domain

DATASET_PATH = Path(__file__).parent / "dataset.json"


def test_ai_evaluation_dataset_metrics_and_policy_compliance():
    data = json.loads(DATASET_PATH.read_text())
    assert len(data["candidates"]) >= 2
    assert len(data["companies"]) >= 2

    # 1. Duplicate lead rate check across normalized domains
    domains = [normalize_domain(c["website"]) for c in data["companies"]]
    duplicate_rate = 1.0 - (len(set(domains)) / len(domains))
    assert duplicate_rate == 0.0

    # 2. Evaluate compliant vs non-compliant synthetic emails across diverse candidates
    compliant_samples = [
        (
            data["candidates"][0]["profile"],
            data["companies"][0],
            "Backend internship and hybrid retrieval indexing",
            (
                "Hi Priya,\n\n"
                "I read SynthRetrieve's engineering note on running hybrid retrieval over PostgreSQL for legal teams. "
                "During my backend internship at DataPulse Synthetic, I worked with Python, FastAPI, and PostgreSQL to "
                "cut API latency by 38 percent across 50k daily requests, and I also built DocRAG with PyTorch and Qdrant.\n\n"
                "I am exploring backend and GenAI internships for the upcoming term and would be glad to help benchmark "
                "query performance or retrieval recall.\n\n"
                "Would you have ten minutes this week to connect?\n\n"
                "Best,\nAarav Synthetic"
            ),
            ["Backend Engineering Intern at DataPulse Synthetic", "DocRAG project"],
        ),
        (
            data["candidates"][1]["profile"],
            data["companies"][1],
            "Robotics engineering role and ROS2 grasp perception",
            (
                "Hi Marcus,\n\n"
                "Saw your technical overview on deploying vision-guided arms in fulfillment centers with ROS2 and C++, "
                "and wanted to reach out regarding robotics engineering. At AutoLab Synthetic I built a 30Hz 6-DoF grasp pose "
                "estimator in C++ and CUDA on Jetson Orin, and my BinPickSim project reached 91 percent grasp success in clutter.\n\n"
                "I am looking for a robotics software engineering role and could contribute directly to perception latency "
                "and manipulation planning.\n\n"
                "Are you open to a short call this week?\n\n"
                "Best,\nElena Synthetic"
            ),
            ["Robotics Research Assistant at AutoLab Synthetic", "BinPickSim project"],
        ),
    ]

    seen_hashes: set[str] = set()
    passed_count = 0
    for profile, comp, subj, body, refs in compliant_samples:
        verified_urls = {ev["source_url"] for ev in comp["verified_evidence"]}
        res = run_deterministic_email_checks(
            subject=subj,
            body=body,
            personalization_evidence=comp["verified_evidence"],
            candidate_experience_references=refs,
            verified_company_urls=verified_urls,
            contact_email_status="verified",
            existing_content_hashes=seen_hashes,
            policy=DEFAULT_WRITING_POLICY,
        )
        assert res["passed"] is True, f"Sample for {profile['name']} failed: {res['violations']}"
        seen_hashes.add(res["content_hash"])
        passed_count += 1

    assert passed_count == len(compliant_samples)
