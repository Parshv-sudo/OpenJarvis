"""Tests for request-body limits on knowledge ingestion endpoints."""

from __future__ import annotations

import pytest

pytest.importorskip("fastapi", reason="openjarvis[server] not installed")

from fastapi import FastAPI, Request  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from openjarvis.server.middleware import RequestBodyLimitMiddleware  # noqa: E402


def test_content_length_over_limit_is_rejected_before_route():
    app = FastAPI()
    app.add_middleware(RequestBodyLimitMiddleware, max_bytes=8)
    called = False

    @app.post("/v1/connectors/upload/ingest")
    async def ingest(request: Request):
        nonlocal called
        called = True
        return {"size": len(await request.body())}

    response = TestClient(app).post(
        "/v1/connectors/upload/ingest",
        content=b"123456789",
    )

    assert response.status_code == 413
    assert called is False


@pytest.mark.asyncio
async def test_streamed_body_without_content_length_is_rejected():
    messages = iter(
        [
            {"type": "http.request", "body": b"1234", "more_body": True},
            {"type": "http.request", "body": b"5678", "more_body": False},
        ]
    )
    sent = []

    async def receive():
        return next(messages)

    async def send(message):
        sent.append(message)

    async def consume_body(scope, limited_receive, limited_send):
        while True:
            message = await limited_receive()
            if not message.get("more_body", False):
                break

    scope = {
        "type": "http",
        "method": "POST",
        "path": "/v1/connectors/upload/ingest",
        "headers": [],
        "http_version": "1.1",
        "scheme": "http",
        "server": ("testserver", 80),
        "client": ("testclient", 1234),
        "query_string": b"",
        "root_path": "",
        "asgi": {"version": "3.0", "spec_version": "2.3"},
    }

    await RequestBodyLimitMiddleware(consume_body, max_bytes=5)(scope, receive, send)

    assert sent[0]["type"] == "http.response.start"
    assert sent[0]["status"] == 413
