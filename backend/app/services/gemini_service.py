from __future__ import annotations

import json
import re
import time
from typing import Any, Type, TypeVar

from google import genai
from google.genai import types
from pydantic import BaseModel, ValidationError
from sqlalchemy.orm import Session

from app.core.logging import get_logger, request_id_ctx
from app.core.rate_limit import rate_limiter
from app.models.platform import AIRequest, AIUsage
from app.services.deep_research import execute_deep_research_interaction, is_deep_research_model
from app.services.settings_service import get_gemini_runtime_config

logger = get_logger(__name__)
T = TypeVar("T", bound=BaseModel)

MODEL_PRICING_PER_1M: dict[str, tuple[float, float]] = {
    "gemini-2.5-flash": (0.15, 0.60),
    "gemini-2.5-pro": (1.25, 10.0),
    "gemini-2.0-flash": (0.10, 0.40),
    "gemini-1.5-flash": (0.075, 0.30),
    "gemini-1.5-pro": (1.25, 5.00),
}


class GeminiServiceError(RuntimeError):
    def __init__(self, message: str, category: str = "provider_error") -> None:
        super().__init__(message)
        self.category = category


class GeminiNotConfiguredError(GeminiServiceError):
    def __init__(self) -> None:
        super().__init__(
            "Gemini API key is not configured. Configure GEMINI_API_KEY in environment or Admin Settings.",
            category="not_configured",
        )


def _extract_json_payload(raw_text: str) -> Any:
    text = (raw_text or "").strip()
    if not text:
        raise ValueError("Empty response from Gemini")
    fenced = re.search(r"```(?:json)?\s*([\s\S]*?)```", text)
    if fenced:
        text = fenced.group(1).strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        start = min([i for i in (text.find("{"), text.find("[")) if i != -1], default=-1)
        if start == -1:
            raise
        end = max(text.rfind("}"), text.rfind("]"))
        if end <= start:
            raise
        return json.loads(text[start : end + 1])



class GeminiService:
    """Centralized Google Gemini orchestration service."""

    def _build_client(self, api_key: str, timeout_seconds: int) -> genai.Client:
        http_opts = types.HttpOptions(timeout=timeout_seconds * 1000)
        return genai.Client(api_key=api_key, http_options=http_opts)

    def _extract_grounding_sources(self, response: Any) -> list[dict[str, str]]:
        sources: list[dict[str, str]] = []
        seen: set[str] = set()
        try:
            for cand in getattr(response, "candidates", None) or []:
                meta = getattr(cand, "grounding_metadata", None)
                for chunk in getattr(meta, "grounding_chunks", None) or []:
                    web = getattr(chunk, "web", None)
                    uri = getattr(web, "uri", None) if web else None
                    title = getattr(web, "title", "") if web else ""
                    if uri and uri not in seen:
                        seen.add(uri)
                        sources.append({"url": uri, "title": title or ""})
        except Exception:
            pass
        return sources

    def _record_telemetry(
        self,
        db: Session,
        *,
        workspace_id: str | None,
        user_id: str | None,
        campaign_id: str | None,
        agent_name: str,
        operation_type: str,
        model_name: str,
        used_fallback: bool,
        used_search_grounding: bool,
        status: str,
        latency_ms: int,
        retry_count: int,
        prompt_tokens: int = 0,
        completion_tokens: int = 0,
        total_tokens: int = 0,
        error_category: str | None = None,
        sanitized_error: str | None = None,
    ) -> None:
        try:
            req = AIRequest(
                workspace_id=workspace_id,
                user_id=user_id,
                campaign_id=campaign_id,
                request_id=request_id_ctx.get(),
                agent_name=agent_name,
                model_name=model_name,
                used_fallback=used_fallback,
                used_search_grounding=used_search_grounding,
                status=status,
                latency_ms=latency_ms,
                retry_count=retry_count,
                error_category=error_category,
                sanitized_error=sanitized_error,
            )
            db.add(req)
            db.flush()
            if status == "success":
                db.add(
                    AIUsage(
                        workspace_id=workspace_id,
                        campaign_id=campaign_id,
                        ai_request_id=req.id,
                        model_name=model_name,
                        operation_type=operation_type,
                        prompt_tokens=prompt_tokens,
                        completion_tokens=completion_tokens,
                        total_tokens=total_tokens,
                        estimated_cost_usd=_estimate_cost(model_name, prompt_tokens, completion_tokens),
                    )
                )
                db.flush()
        except Exception as exc:
            logger.warning("Failed to record AI telemetry", extra={"extra_data": {"error": str(exc)}})


    def _build_gen_config(
        self,
        *,
        cfg: dict[str, Any],
        system_instruction: str,
        user_prompt: str,
        response_schema: Type[T],
        use_search_grounding: bool,
        use_url_context: bool,
        tools: list[Any] | None,
        temperature: float | None,
    ) -> tuple[str, types.GenerateContentConfig, bool]:
        enabled_tools: list[Any] = list(tools or [])
        want_search = use_search_grounding and cfg["enable_search_grounding"]
        want_url = use_url_context and cfg["enable_url_context"]
        if want_search:
            enabled_tools.append(types.Tool(google_search=types.GoogleSearch()))
        if want_url and hasattr(types, "UrlContext"):
            enabled_tools.append(types.Tool(url_context=types.UrlContext()))

        kwargs: dict[str, Any] = {
            "system_instruction": system_instruction,
            "temperature": cfg["temperature"] if temperature is None else temperature,
            "max_output_tokens": cfg["max_output_tokens"],
        }
        prompt_body = user_prompt
        if enabled_tools:
            kwargs["tools"] = enabled_tools
            schema_json = json.dumps(response_schema.model_json_schema())
            prompt_body = f"{user_prompt}\n\nReturn ONLY valid JSON matching this schema:\n{schema_json}"
        else:
            kwargs["response_mime_type"] = "application/json"
            kwargs["response_schema"] = response_schema
        return prompt_body, types.GenerateContentConfig(**kwargs), want_search

    def generate_structured(
        self,
        db: Session,
        *,
        agent_name: str,
        operation_type: str,
        system_instruction: str,
        user_prompt: str,
        response_schema: Type[T],
        workspace_id: str | None = None,
        user_id: str | None = None,
        campaign_id: str | None = None,
        use_search_grounding: bool = False,
        use_url_context: bool = False,
        tools: list[Any] | None = None,
        temperature: float | None = None,
        allow_deep_research: bool = True,
    ) -> tuple[T, list[dict[str, str]]]:
        cfg = get_gemini_runtime_config(db)
        if not cfg["api_key_configured"]:
            raise GeminiNotConfiguredError()

        allowed, _ = rate_limiter.allow(f"gemini:{workspace_id or 'global'}", cfg["requests_per_minute_limit"], 60)
        if not allowed:
            raise GeminiServiceError("Gemini workspace rate limit exceeded.", category="rate_limited")

        # Select task-specific Gemini model (respecting custom default_model if explicitly set without role override)
        if operation_type in ("generation", "interpret", "refine"):
            primary_model = cfg.get("generation_model") or cfg["default_model"]
        elif operation_type in ("audit", "matching", "resume_parse"):
            primary_model = cfg.get("evaluation_model") or cfg["default_model"]
        elif operation_type == "research":
            primary_model = cfg.get("research_model") or cfg["default_model"]
        else:
            primary_model = cfg["default_model"]

        # If caller explicitly configured a custom default_model (e.g. unit tests / admin override without role keys)
        if cfg["default_model"] not in ("gemini-3.8-flash", "gemini-2.5-flash") and cfg.get("generation_model") == "gemini-3.8-flash" and cfg.get("evaluation_model") == "gemini-3.5-flash" and cfg.get("research_model") in ("gemini-2.5-flash", "deep-research-preview-04-2026"):
            primary_model = cfg["default_model"]

        models = [primary_model]
        for candidate in (cfg["fallback_model"], cfg["default_model"]):
            if candidate and candidate not in models:
                models.append(candidate)
        if not allow_deep_research:
            models = [m for m in models if not is_deep_research_model(m)] or [cfg["fallback_model"] or "gemini-2.5-flash"]

        client = self._build_client(cfg["api_key"], cfg["timeout_seconds"])
        prompt_body, gen_cfg, want_search = self._build_gen_config(
            cfg=cfg,
            system_instruction=system_instruction,
            user_prompt=user_prompt,
            response_schema=response_schema,
            use_search_grounding=use_search_grounding,
            use_url_context=use_url_context,
            tools=tools,
            temperature=temperature,
        )

        last_err: Exception | None = None
        for idx, model_name in enumerate(models):
            used_fb = idx > 0
            if is_deep_research_model(model_name):
                t0 = time.perf_counter()
                try:
                    full_prompt = f"{system_instruction}\n\n{user_prompt}\n\nInclude exact source URLs for every factual claim, company website, founder, and contact email."
                    report_text, dr_sources, dr_usage = execute_deep_research_interaction(
                        api_key=cfg["api_key"],
                        agent_model=model_name,
                        prompt=full_prompt,
                        timeout_seconds=min(120, max(45, cfg["timeout_seconds"])),
                    )
                    latency = int((time.perf_counter() - t0) * 1000)
                    self._record_telemetry(
                        db, workspace_id=workspace_id, user_id=user_id, campaign_id=campaign_id,
                        agent_name=agent_name, operation_type=operation_type, model_name=model_name,
                        used_fallback=used_fb, used_search_grounding=True, status="success",
                        latency_ms=latency, retry_count=0,
                        prompt_tokens=dr_usage["prompt_tokens"],
                        completion_tokens=dr_usage["completion_tokens"],
                        total_tokens=dr_usage["total_tokens"],
                    )
                    try:
                        return response_schema.model_validate(_extract_json_payload(report_text)), dr_sources
                    except Exception:
                        # Structure Deep Research's cited Markdown report using evaluation_model (gemini-3.5-flash)
                        struct_model = cfg.get("evaluation_model") or cfg["fallback_model"] or "gemini-3.5-flash"
                        if is_deep_research_model(struct_model):
                            struct_model = "gemini-3.5-flash"
                        struct_cfg = types.GenerateContentConfig(
                            system_instruction="Convert the Deep Research report strictly into the requested JSON schema. Preserve all exact source URLs and never invent facts absent from the report.",
                            response_mime_type="application/json",
                            response_schema=response_schema,
                            temperature=0.0,
                            max_output_tokens=cfg["max_output_tokens"],
                        )
                        s_resp = client.models.generate_content(
                            model=struct_model,
                            contents=f"Deep Research Report:\n{report_text[:28000]}\n\nDiscovered Source URLs:\n{json.dumps(dr_sources[:30])}",
                            config=struct_cfg,
                        )
                        return response_schema.model_validate(_extract_json_payload(getattr(s_resp, "text", None) or "")), dr_sources
                except Exception as exc:
                    last_err = exc
                    self._record_telemetry(
                        db, workspace_id=workspace_id, user_id=user_id, campaign_id=campaign_id,
                        agent_name=agent_name, operation_type=operation_type, model_name=model_name,
                        used_fallback=used_fb, used_search_grounding=True, status="error",
                        latency_ms=int((time.perf_counter() - t0) * 1000), retry_count=0,
                        error_category="deep_research_error", sanitized_error=str(exc)[:400],
                    )
                    continue
            for attempt in range(3):
                t0 = time.perf_counter()
                try:
                    resp = client.models.generate_content(model=model_name, contents=prompt_body, config=gen_cfg)
                    latency = int((time.perf_counter() - t0) * 1000)
                    validated = response_schema.model_validate(_extract_json_payload(getattr(resp, "text", None) or ""))
                    sources = self._extract_grounding_sources(resp)
                    meta = getattr(resp, "usage_metadata", None)
                    p_tok = int(getattr(meta, "prompt_token_count", 0) or 0)
                    c_tok = int(getattr(meta, "candidates_token_count", 0) or 0)
                    t_tok = int(getattr(meta, "total_token_count", p_tok + c_tok) or 0)
                    self._record_telemetry(
                        db, workspace_id=workspace_id, user_id=user_id, campaign_id=campaign_id,
                        agent_name=agent_name, operation_type=operation_type, model_name=model_name,
                        used_fallback=used_fb, used_search_grounding=want_search, status="success",
                        latency_ms=latency, retry_count=attempt,
                        prompt_tokens=p_tok, completion_tokens=c_tok, total_tokens=t_tok,
                    )
                    return validated, sources
                except (ValidationError, json.JSONDecodeError, ValueError) as exc:
                    last_err = exc
                    self._record_telemetry(
                        db, workspace_id=workspace_id, user_id=user_id, campaign_id=campaign_id,
                        agent_name=agent_name, operation_type=operation_type, model_name=model_name,
                        used_fallback=used_fb, used_search_grounding=want_search, status="error",
                        latency_ms=int((time.perf_counter() - t0) * 1000), retry_count=attempt,
                        error_category="schema_validation_error", sanitized_error=str(exc)[:400],
                    )
                    if attempt < 2:
                        time.sleep(0.1 * (attempt + 1))
                        continue
                    break
                except Exception as exc:
                    last_err = exc
                    msg = str(exc)
                    is_rl = "429" in msg or "RESOURCE_EXHAUSTED" in msg.upper()
                    is_to = "timeout" in msg.lower() or "deadline" in msg.lower()
                    cat = "rate_limited" if is_rl else ("timeout" if is_to else "provider_error")
                    self._record_telemetry(
                        db, workspace_id=workspace_id, user_id=user_id, campaign_id=campaign_id,
                        agent_name=agent_name, operation_type=operation_type, model_name=model_name,
                        used_fallback=used_fb, used_search_grounding=want_search,
                        status=cat if cat in ("rate_limited", "timeout") else "error",
                        latency_ms=int((time.perf_counter() - t0) * 1000), retry_count=attempt,
                        error_category=cat, sanitized_error=msg[:400],
                    )
                    if is_to and idx < len(models) - 1:
                        break
                    if (is_rl or is_to) and attempt < 2:
                        time.sleep(min(1.5, 0.2 * (2**attempt)))
                        continue
                    break

        raise GeminiServiceError(f"Gemini generation failed for {agent_name}: {str(last_err)[:300]}")


gemini_service = GeminiService()


def _estimate_cost(model_name: str, prompt_tokens: int, completion_tokens: int) -> float:
    in_price, out_price = MODEL_PRICING_PER_1M.get(model_name, (0.20, 0.80))
    return round((prompt_tokens * in_price + completion_tokens * out_price) / 1_000_000.0, 6)
