"""Operational endpoints: answering (JSON), feedback, monitoring metrics,
prompts, cache and guardrail status (mounted by backend/api.py).

  POST   /ask                       full pipeline, one JSON response
  POST   /feedback                  {request_id, rating: 1|-1|0, comment}
  GET    /metrics/summary?hours=24  aggregated monitoring numbers
  GET    /metrics/queries?limit=50  most recent logged questions
  GET    /prompts                   prompt registry, selection, previews
  POST   /prompts/resolve           which prompt a question would use
  GET    /cache                     cache statistics
  DELETE /cache                     clear the answer cache
  GET    /guardrails                guardrail settings and model status
"""

from fastapi import APIRouter, HTTPException, Request

from backend import config, observability

router = APIRouter()


@router.post("/ask")
def ask(body: dict, request: Request):
    from backend.pipeline import answer

    query = (body.get("query") or "").strip()
    if not query:
        raise HTTPException(status_code=400, detail="query is required")
    result = answer(query, document_ids=body.get("document_ids") or None,
                    source_files=body.get("source_files") or None, endpoint="ask",
                    client=getattr(request.state, "client", None), use_cache=body.get("use_cache", True))
    if result.get("error") and not result.get("answer"):
        raise HTTPException(status_code=503, detail=result["error"])
    result.pop("raw_evidence", None)
    result.pop("context", None)
    return result


@router.post("/feedback")
def feedback(body: dict):
    request_id = body.get("request_id")
    rating = body.get("rating")
    if not request_id or rating not in (-1, 0, 1):
        raise HTTPException(status_code=400, detail="request_id and rating (-1, 0 or 1) are required")
    if not observability.record_feedback(request_id, rating, body.get("comment")):
        raise HTTPException(status_code=404, detail="Unknown request_id.")
    return {"status": "ok"}


@router.get("/metrics/summary")
def metrics_summary(hours: float = 24):
    rows = observability.load_rows(hours=hours if hours > 0 else None)
    bucket = "hour" if 0 < hours <= 72 else "day"
    summary = observability.summarize(rows, bucket=bucket)
    summary["window_hours"] = hours
    summary["bucket"] = bucket
    try:
        from backend import cache

        summary["cache_store"] = cache.stats()
    except Exception as error:
        summary["cache_store"] = {"error": str(error)}
    return summary


@router.get("/metrics/queries")
def metrics_queries(limit: int = 50):
    rows = observability.load_rows(limit=max(1, min(limit, 500)))
    return {"queries": [observability.row_json(r) for r in reversed(rows)]}


@router.get("/prompts")
def list_prompts():
    from backend import prompts

    return prompts.describe_all()


@router.post("/prompts/resolve")
def resolve_prompt(body: dict):
    from backend import prompts

    query = (body.get("query") or "").strip()
    if not query:
        raise HTTPException(status_code=400, detail="query is required")
    return prompts.resolve(query)


@router.get("/cache")
def cache_stats():
    from backend import cache

    return cache.stats()


@router.delete("/cache")
def clear_cache():
    from backend import cache

    return {"cleared": cache.invalidate("api request")}


@router.get("/guardrails")
def guardrail_status():
    from backend import guardrails

    return {
        "enabled": config.GUARDRAILS_ENABLED,
        "injection_threshold": config.GUARD_INJECTION_THRESHOLD,
        "document_threshold": config.GUARD_DOCUMENT_THRESHOLD,
        "scan_documents": config.SCAN_DOCUMENTS,
        "grounding_mode": config.GROUNDING_MODE,
        "grounding_threshold": config.GROUNDING_THRESHOLD,
        "pii_output": config.GUARD_PII_OUTPUT,
        "max_query_chars": config.MAX_QUERY_CHARS,
        "auth_enabled": bool(config.API_KEYS),
        "rate_limit_per_minute": config.RATE_LIMIT_PER_MINUTE,
        "ask_rate_limit_per_minute": config.ASK_RATE_LIMIT_PER_MINUTE,
        "max_upload_mb": config.MAX_UPLOAD_MB,
        "models": guardrails.models_status(),
    }
