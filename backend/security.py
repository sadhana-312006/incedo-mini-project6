"""API protection: API-key authentication, per-client rate limiting and an
upload size limit, as one ASGI-level middleware.

- API keys come from API_KEYS (comma-separated). If none are configured,
  authentication is off (local development); rate limiting still applies.
- A key is read from the `X-API-Key` header, `Authorization: Bearer <key>`, or
  the `api_key` query parameter (needed by <img> and the PDF viewer, which
  cannot send headers).
- Rate limits are sliding one-minute windows kept in memory per client
  (the key if present, otherwise the client IP).
"""

import hashlib
import hmac
import threading
import time
from collections import defaultdict, deque

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse

from backend import config

# Paths that never need a key: warm-up status (the sidebar polls it) and CORS preflight.
PUBLIC_PATHS = {"/status"}
ASK_PATHS = {"/ask", "/ask/stream", "/retrieve"}
UPLOAD_PATHS = {"/ingest", "/documents"}


def extract_key(headers, query_params):
    key = headers.get("x-api-key")
    if not key:
        auth = headers.get("authorization", "")
        if auth.lower().startswith("bearer "):
            key = auth[7:].strip()
    if not key:
        key = query_params.get("api_key")
    return key or None


def key_is_valid(key, valid_keys=None):
    valid_keys = config.API_KEYS if valid_keys is None else valid_keys
    if not valid_keys:
        return True
    if not key:
        return False
    return any(hmac.compare_digest(key.encode(), candidate.encode()) for candidate in valid_keys)


def client_id(key, host):
    """Stable, non-reversible client label for logs and rate limits."""
    if key:
        return "key:" + hashlib.sha256(key.encode()).hexdigest()[:12]
    return f"ip:{host or 'unknown'}"


class RateLimiter:
    """Sliding-window counter: at most `limit` events per `window` seconds per client."""

    def __init__(self, limit, window=60.0, clock=time.monotonic):
        self.limit = limit
        self.window = window
        self.clock = clock
        self._events = defaultdict(deque)
        self._lock = threading.Lock()

    def allow(self, client):
        """Return (allowed, retry_after_seconds)."""
        if self.limit <= 0:
            return True, 0
        now = self.clock()
        with self._lock:
            events = self._events[client]
            while events and now - events[0] >= self.window:
                events.popleft()
            if len(events) >= self.limit:
                return False, max(1, int(self.window - (now - events[0])) + 1)
            events.append(now)
            return True, 0


general_limiter = RateLimiter(config.RATE_LIMIT_PER_MINUTE)
ask_limiter = RateLimiter(config.ASK_RATE_LIMIT_PER_MINUTE)


class SecurityMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request, call_next):
        path = request.url.path
        if request.method == "OPTIONS" or path in PUBLIC_PATHS:
            return await call_next(request)

        key = extract_key(request.headers, request.query_params)
        if not key_is_valid(key):
            return JSONResponse({"detail": "Missing or invalid API key."}, status_code=401)

        client = client_id(key, request.client.host if request.client else None)
        request.state.client = client
        allowed, retry = general_limiter.allow(client)
        if allowed and path in ASK_PATHS and request.method == "POST":
            allowed, retry = ask_limiter.allow(client)
        if not allowed:
            return JSONResponse({"detail": "Rate limit exceeded. Try again shortly."}, status_code=429,
                                headers={"Retry-After": str(retry)})

        if path in UPLOAD_PATHS and request.method == "POST":
            length = request.headers.get("content-length")
            if length and length.isdigit() and int(length) > config.MAX_UPLOAD_MB * 1024 * 1024:
                return JSONResponse({"detail": f"File too large (limit {config.MAX_UPLOAD_MB} MB)."},
                                    status_code=413)
        return await call_next(request)


def check_upload_size(data):
    """Second check after the body is read (Content-Length can be absent)."""
    from fastapi import HTTPException

    if len(data) > config.MAX_UPLOAD_MB * 1024 * 1024:
        raise HTTPException(status_code=413, detail=f"File too large (limit {config.MAX_UPLOAD_MB} MB).")
