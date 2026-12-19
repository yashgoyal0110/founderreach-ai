from __future__ import annotations

import re
import time
from typing import Any

import httpx

from app.core.logging import get_logger

logger = get_logger(__name__)

INTERACTIONS_ENDPOINT = "https://generativelanguage.googleapis.com/v1beta/interactions"
URL_RE = re.compile(r"https?://[^\s<>\"'\)\],;]+", re.IGNORECASE)


def is_deep_research_model(model_name: str) -> bool:
    return "deep-research" in (model_name or "").lower()


def execute_deep_research_interaction(
    *,
    api_key: str,
    agent_model: str,
    prompt: str,
    timeout_seconds: int = 240,
    poll_interval_seconds: float = 5.0,
) -> tuple[str, list[dict[str, str]], dict[str, int]]:
    """
    Executes a Gemini Deep Research agent via Google's Interactions API (background + poll).
    Returns (report_text, extracted_sources, token_usage).
    """
    headers = {"x-goog-api-key": api_key, "Content-Type": "application/json"}
    with httpx.Client(timeout=30.0) as client:
        start_resp = client.post(
            INTERACTIONS_ENDPOINT,
            headers=headers,
            json={"input": prompt, "agent": agent_model, "background": True},
        )
        if start_resp.status_code >= 400:
            raise RuntimeError(
                f"Deep Research start failed (HTTP {start_resp.status_code}): {start_resp.text[:300]}"
            )
        start_data = start_resp.json()
        interaction_id = start_data.get("id")
        if not interaction_id:
            raise RuntimeError("Deep Research did not return an interaction ID.")

        deadline = time.monotonic() + max(30, timeout_seconds)
        final_data: dict[str, Any] | None = None
        while time.monotonic() < deadline:
            poll = client.get(f"{INTERACTIONS_ENDPOINT}/{interaction_id}", headers=headers)
            if poll.status_code >= 400:
                raise RuntimeError(f"Deep Research poll failed (HTTP {poll.status_code}): {poll.text[:200]}")
            data = poll.json()
            status = str(data.get("status", "")).lower()
            if status == "completed":
                final_data = data
                break
            if status in ("failed", "cancelled", "error"):
                err = data.get("error") or data
                raise RuntimeError(f"Deep Research ended with status={status}: {str(err)[:300]}")
            time.sleep(poll_interval_seconds)

        if final_data is None:
            raise TimeoutError(f"Deep Research interaction {interaction_id} timed out after {timeout_seconds}s")

    # Extract text outputs & citations
    text_parts: list[str] = []
    sources: list[dict[str, str]] = []
    seen_urls: set[str] = set()

    for item in final_data.get("outputs") or []:
        if isinstance(item, dict):
            if isinstance(item.get("text"), str) and item["text"].strip():
                text_parts.append(item["text"].strip())
            elif isinstance(item.get("content"), list):
                for part in item["content"]:
                    if isinstance(part, dict) and isinstance(part.get("text"), str):
                        text_parts.append(part["text"].strip())
            for cite in item.get("citations") or item.get("sources") or []:
                if isinstance(cite, dict):
                    u = cite.get("url") or cite.get("uri") or ""
                    if u.startswith(("http://", "https://")) and u not in seen_urls:
                        seen_urls.add(u)
                        sources.append({"url": u, "title": str(cite.get("title") or "")})

    report_text = "\n\n".join(text_parts).strip()
    if not report_text:
        raise ValueError("Deep Research completed with empty report output.")

    for u in URL_RE.findall(report_text):
        cleaned = u.rstrip(".,;:)")
        if cleaned not in seen_urls:
            seen_urls.add(cleaned)
            sources.append({"url": cleaned, "title": ""})

    usage = final_data.get("usage") or {}
    p_tok = int(usage.get("total_input_tokens") or usage.get("input_tokens") or usage.get("prompt_token_count") or 0)
    c_tok = int(usage.get("total_output_tokens") or usage.get("output_tokens") or usage.get("candidates_token_count") or 0)
    t_tok = int(usage.get("total_tokens") or (p_tok + c_tok))
    return report_text, sources[:40], {"prompt_tokens": p_tok, "completion_tokens": c_tok, "total_tokens": t_tok}
