import re
import json
import logging
from hashlib import sha256
from time import monotonic
from uuid import uuid4

from starlette.responses import JSONResponse

from app.observability import request_id
from app.security import identify_principal


class RequestContextMiddleware:
    def __init__(self, app, settings):
        self.app = app
        self.settings = settings
        self.buckets = {}

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        headers = dict(scope["headers"])
        supplied = headers.get(b"x-request-id", b"").decode("ascii", errors="ignore")
        correlation = supplied if re.fullmatch(r"[a-zA-Z0-9_-]{1,64}", supplied) else str(uuid4())
        token = request_id.set(correlation)
        scope.setdefault("state", {})["request_id"] = correlation
        started = False
        ended = False

        async def correlated_send(message):
            nonlocal started, ended
            if message["type"] == "http.response.start":
                started = True
                message["headers"].append((b"x-request-id", correlation.encode()))
            if message["type"] == "http.response.body" and not message.get("more_body", False):
                ended = True
            await send(message)

        try:
            if scope["method"] != "OPTIONS" and scope["path"] not in {"/", "/health", "/ready"}:
                # Tokens are never stored in rate-limit keys. Invalid tokens use
                # the client address so rotating junk credentials cannot bypass.
                auth = headers.get(b"authorization", b"").decode("utf-8", errors="ignore")
                principal = identify_principal(auth, self.settings)
                identity = sha256(principal.encode()).hexdigest() if principal is not None else str(scope.get("client", ("unknown",))[0])
                now = monotonic()
                self.buckets = {key: value for key, value in self.buckets.items() if now - value[0] < 60}
                started, count = self.buckets.get(identity, (now, 0))
                if count >= self.settings.rate_limit_per_minute or (identity not in self.buckets and len(self.buckets) >= 10000):
                    return await JSONResponse({"detail": "Rate limit exceeded"}, 429, headers={"Retry-After": "60"})(scope, receive, correlated_send)
                self.buckets[identity] = (started, count + 1)

            body = bytearray()
            try:
                declared = int(headers.get(b"content-length", b"0"))
            except ValueError:
                return await JSONResponse({"detail": "Invalid content length"}, 400)(scope, receive, correlated_send)
            if declared < 0 or declared > self.settings.max_request_bytes:
                return await JSONResponse({"detail": "Request body is too large"}, 413)(scope, receive, correlated_send)
            while True:
                message = await receive()
                if message["type"] == "http.disconnect":
                    return
                body.extend(message.get("body", b""))
                if len(body) > self.settings.max_request_bytes:
                    return await JSONResponse({"detail": "Request body is too large"}, 413)(scope, receive, correlated_send)
                if not message.get("more_body", False):
                    break

            delivered = False

            async def bounded_receive():
                nonlocal delivered
                if delivered:
                    return await receive()
                delivered = True
                return {"type": "http.request", "body": bytes(body), "more_body": False}

            try:
                await self.app(scope, bounded_receive, correlated_send)
            except Exception as exc:
                # Prevent server access/error logs from serializing exception
                # chains containing SQL parameters, credentials or model input.
                logging.getLogger("supportops.events").error(json.dumps({
                    "event_type": "request_failed", "request_id": correlation, "error_type": type(exc).__name__,
                }))
                if not started:
                    await JSONResponse({"detail": "Service temporarily unavailable", "error": {"code": "service_unavailable"}}, 503)(scope, receive, correlated_send)
                elif not ended:
                    await correlated_send({"type": "http.response.body", "body": b"", "more_body": False})
        finally:
            request_id.reset(token)
