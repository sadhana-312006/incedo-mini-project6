"""Query logging, user feedback and monitoring metrics.

Every question handled by the live API is written to `query_logs` (question
redacted for personal data). /metrics/summary aggregates those rows into the
numbers shown on the Monitoring page: volume, latency percentiles, cache hit
rate, refusals, guardrail blocks, grounding and feedback.

Logging never breaks a request: failures are logged and swallowed.
"""

import math
import uuid
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone

from backend import config

logger = config.get_logger("structrag.observability")


def new_request_id():
    return uuid.uuid4().hex[:20]


def approx_tokens(text):
    """Cheap token estimate (about 4 characters per token) for live logging; the
    benchmark uses the exact tokenizer."""
    return max(0, math.ceil(len(text or "") / 4))


def log_query(record):
    """Insert one query_logs row. `record` keys match QueryLog columns."""
    from backend.models import QueryLog, SessionLocal

    session = SessionLocal()
    try:
        session.add(QueryLog(**record))
        session.commit()
    except Exception as error:
        session.rollback()
        logger.warning("Could not write query log: %s", error)
    finally:
        session.close()


def record_feedback(request_id, rating, comment=None):
    """Store thumbs up (1) / down (-1) on a logged question. Returns True if found."""
    from backend.models import QueryLog, SessionLocal

    session = SessionLocal()
    try:
        row = session.query(QueryLog).filter(QueryLog.request_id == request_id).first()
        if row is None:
            return False
        row.feedback = max(-1, min(1, int(rating)))
        row.feedback_comment = (comment or "")[:2000] or None
        session.commit()
        return True
    finally:
        session.close()


# --- Metrics ---------------------------------------------------------------------

def percentile(values, q):
    """Linear-interpolated percentile (q in 0..100) of a list; None if empty."""
    data = sorted(v for v in values if v is not None)
    if not data:
        return None
    if len(data) == 1:
        return data[0]
    position = (len(data) - 1) * q / 100
    low = math.floor(position)
    high = math.ceil(position)
    if low == high:
        return data[low]
    return data[low] + (data[high] - data[low]) * (position - low)


def _rate(part, whole):
    return None if not whole else round(part / whole, 4)


def _mean(values):
    values = [v for v in values if v is not None]
    return None if not values else round(sum(values) / len(values), 4)


def summarize(rows, bucket="hour"):
    """Aggregate query-log rows (objects or dicts with QueryLog fields)."""
    get = (lambda r, k: r.get(k)) if rows and isinstance(rows[0], dict) else (lambda r, k: getattr(r, k))
    total = len(rows)
    answered = [r for r in rows if not get(r, "blocked") and not get(r, "error")]
    latencies = [get(r, "total_seconds") for r in answered]
    uncached = [get(r, "total_seconds") for r in answered if get(r, "cache") in ("miss", "off", None)]
    cache_counts = Counter(get(r, "cache") or "off" for r in answered)
    feedback = Counter(get(r, "feedback") for r in rows if get(r, "feedback") is not None)
    guard_events = Counter()
    for r in rows:
        for verdict in (get(r, "guard_json") or {}).get("verdicts", []):
            if verdict.get("action") in ("block", "flag", "redact", "drop"):
                guard_events[f"{verdict.get('name')}:{verdict.get('action')}"] += 1

    by_type = defaultdict(lambda: {"count": 0, "latencies": [], "grounding": [], "insufficient": 0})
    by_prompt = Counter()
    for r in answered:
        entry = by_type[get(r, "question_type") or "unknown"]
        entry["count"] += 1
        entry["latencies"].append(get(r, "total_seconds"))
        entry["grounding"].append(get(r, "grounding_ratio"))
        entry["insufficient"] += 1 if get(r, "insufficient") else 0
        by_prompt[get(r, "prompt_id") or "unknown"] += 1

    series = defaultdict(lambda: {"count": 0, "latencies": [], "cached": 0, "blocked": 0})
    for r in rows:
        created = get(r, "created_at")
        if created is None:
            continue
        key = created.strftime("%Y-%m-%d %H:00" if bucket == "hour" else "%Y-%m-%d")
        point = series[key]
        point["count"] += 1
        point["blocked"] += 1 if get(r, "blocked") else 0
        if get(r, "cache") in ("exact", "semantic"):
            point["cached"] += 1
        if not get(r, "blocked"):
            point["latencies"].append(get(r, "total_seconds"))

    hits = cache_counts.get("exact", 0) + cache_counts.get("semantic", 0)
    return {
        "totals": {
            "questions": total,
            "answered": len(answered),
            "blocked": sum(1 for r in rows if get(r, "blocked")),
            "errors": sum(1 for r in rows if get(r, "error")),
            "insufficient": sum(1 for r in answered if get(r, "insufficient")),
        },
        "rates": {
            "cache_hit": _rate(hits, len(answered)),
            "refusal": _rate(sum(1 for r in answered if get(r, "insufficient")), len(answered)),
            "blocked": _rate(sum(1 for r in rows if get(r, "blocked")), total),
            "error": _rate(sum(1 for r in rows if get(r, "error")), total),
        },
        "latency_seconds": {
            "p50": percentile(latencies, 50), "p95": percentile(latencies, 95), "mean": _mean(latencies),
            "p50_uncached": percentile(uncached, 50), "p95_uncached": percentile(uncached, 95),
        },
        "tokens": {
            "prompt_mean": _mean([get(r, "prompt_tokens") for r in answered]),
            "answer_mean": _mean([get(r, "answer_tokens") for r in answered]),
        },
        "grounding": {
            "mean_supported_ratio": _mean([get(r, "grounding_ratio") for r in answered]),
            "answers_with_unsupported": sum(1 for r in answered if (get(r, "unsupported_count") or 0) > 0),
        },
        "cache": dict(cache_counts),
        "feedback": {"up": feedback.get(1, 0), "down": feedback.get(-1, 0), "neutral": feedback.get(0, 0)},
        "guard_events": dict(guard_events.most_common()),
        "by_question_type": {
            kind: {"count": e["count"], "p50": percentile(e["latencies"], 50),
                   "grounding": _mean(e["grounding"]), "refusal": _rate(e["insufficient"], e["count"])}
            for kind, e in sorted(by_type.items())
        },
        "by_prompt": dict(by_prompt.most_common()),
        "series": [
            {"bucket": key, "count": p["count"], "cached": p["cached"], "blocked": p["blocked"],
             "p50": percentile(p["latencies"], 50), "p95": percentile(p["latencies"], 95)}
            for key, p in sorted(series.items())
        ],
    }


def window_start(hours):
    return None if not hours else datetime.now(timezone.utc) - timedelta(hours=hours)


def load_rows(hours=None, limit=5000):
    from backend.models import QueryLog, SessionLocal

    session = SessionLocal()
    try:
        query = session.query(QueryLog)
        start = window_start(hours)
        if start is not None:
            query = query.filter(QueryLog.created_at >= start)
        rows = query.order_by(QueryLog.created_at.desc()).limit(limit).all()
        session.expunge_all()
        return list(reversed(rows))
    finally:
        session.close()


def row_json(row):
    return {
        "request_id": row.request_id, "created_at": row.created_at, "endpoint": row.endpoint,
        "query": row.query, "question_type": row.question_type, "prompt_id": row.prompt_id,
        "prompt_source": row.prompt_source, "model": row.model, "cache": row.cache, "blocked": row.blocked,
        "insufficient": row.insufficient, "grounding_ratio": row.grounding_ratio,
        "unsupported_count": row.unsupported_count, "total_seconds": row.total_seconds,
        "prompt_tokens": row.prompt_tokens, "answer_tokens": row.answer_tokens, "error": row.error,
        "feedback": row.feedback, "guard": row.guard_json, "timings": row.timings_json,
        "citations": row.citations_json,
    }


# --- Background evaluations (persisted) ---------------------------------------------

def save_evaluation(evaluation_id, status, result=None, error=None, request_id=None):
    from backend.models import EvaluationRecord, SessionLocal

    session = SessionLocal()
    try:
        row = session.query(EvaluationRecord).filter(EvaluationRecord.evaluation_id == evaluation_id).first()
        if row is None:
            row = EvaluationRecord(evaluation_id=evaluation_id, request_id=request_id, status=status)
            session.add(row)
        row.status = status
        row.result_json = result
        row.error = error
        session.commit()
    except Exception as failure:
        session.rollback()
        logger.warning("Could not save evaluation %s: %s", evaluation_id, failure)
    finally:
        session.close()


def load_evaluation(evaluation_id):
    from backend.models import EvaluationRecord, SessionLocal

    session = SessionLocal()
    try:
        row = session.query(EvaluationRecord).filter(EvaluationRecord.evaluation_id == evaluation_id).first()
        if row is None:
            return None
        result = {"status": row.status}
        if row.result_json is not None:
            result["evaluation"] = row.result_json
        if row.error:
            result["error"] = row.error
        return result
    finally:
        session.close()
