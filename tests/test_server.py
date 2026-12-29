"""Integration tests for the JAGAVE waitlist server and static assets."""

from __future__ import annotations

import os
import tempfile
from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

# Configure isolated SQLite DB and deterministic unsubscribe secret before importing server
_TMP_DIR = tempfile.TemporaryDirectory()
os.environ["TURSO_DATABASE_URL"] = f"sqlite:///{Path(_TMP_DIR.name) / 'test_waitlist.db'}"
os.environ["TURSO_AUTH_TOKEN"] = ""
os.environ["RESEND_API_KEY"] = ""
os.environ["UNSUBSCRIBE_SECRET"] = "test-unsubscribe-secret-0123456789abcdef"
os.environ["RATE_LIMIT_MAX_REQUESTS"] = "5"
os.environ["RATE_LIMIT_WINDOW_SECONDS"] = "60"

import server  # noqa: E402


@pytest.fixture(autouse=True)
def reset_state():
    """Reset DB rows and rate limiter between tests."""
    server.Base.metadata.create_all(bind=server.engine)
    db = server.SessionLocal()
    try:
        db.query(server.WaitlistEntry).delete()
        db.commit()
    finally:
        db.close()
    server.rate_limiter.reset()
    yield


@pytest.fixture()
def client():
    with TestClient(server.app) as c:
        yield c


# ── Security & Static Isolation (A1, A9) ────────────────────────────────────
@pytest.mark.parametrize(
    "blocked_path",
    [
        "/.env",
        "/.env.example",
        "/.gitignore",
        "/.git/config",
        "/server.py",
        "/requirements.txt",
        "/pyproject.toml",
        "/README.md",
        "/Dockerfile",
    ],
)
def test_sensitive_repo_files_are_not_served(client: TestClient, blocked_path: str):
    resp = client.get(blocked_path)
    assert resp.status_code == 404


def test_security_headers_present(client: TestClient):
    resp = client.get("/")
    assert resp.status_code == 200
    assert resp.headers["x-content-type-options"] == "nosniff"
    assert resp.headers["x-frame-options"] == "DENY"
    assert resp.headers["referrer-policy"] == "strict-origin-when-cross-origin"
    assert "content-security-policy" in resp.headers


# ── Health Check & Public Pages / Assets (B1, B2, B4, B5, B8, B10) ──────────
def test_healthz_connected(client: TestClient):
    resp = client.get("/healthz")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok", "database": "connected"}


@pytest.mark.parametrize(
    "public_path,expected_type",
    [
        ("/", "text/html"),
        ("/privacy.html", "text/html"),
        ("/terms.html", "text/html"),
        ("/data.json", "application/json"),
        ("/style.css", "text/css"),
        ("/script.js", "javascript"),
        ("/robots.txt", "text/plain"),
        ("/sitemap.xml", "xml"),
        ("/favicon.svg", "image/svg+xml"),
        ("/favicon.ico", "image/x-icon"),
        ("/apple-touch-icon.png", "image/png"),
    ],
)
def test_public_pages_and_icons_served(client: TestClient, public_path: str, expected_type: str):
    resp = client.get(public_path)
    assert resp.status_code == 200
    assert expected_type in resp.headers["content-type"]


def test_all_data_json_images_and_og_card_resolve(client: TestClient):
    data = client.get("/data.json").json()
    image_urls = [data["hero"]["imageUrl"]]
    image_urls += [item["imageUrl"] for item in data["ingredients"]]
    image_urls += [card["imageUrl"] for card in data["preview"]["cards"]]
    image_urls.append("images/og.jpg")

    for url in image_urls:
        resp = client.get(f"/{url}")
        assert resp.status_code == 200, f"Image failed: {url}"
        assert resp.headers["content-type"].startswith("image/")
        assert len(resp.content) > 1000


def test_unknown_image_returns_404(client: TestClient):
    resp = client.get("/images/nonexistent.webp")
    assert resp.status_code == 404


# ── Waitlist API Behavior (A4, A5, C1, C2, C3, C11) ─────────────────────────
def test_waitlist_join_returns_201_and_normalizes_case(client: TestClient):
    with patch("server.send_welcome_email") as mock_send:
        r1 = client.post("/api/waitlist", json={"email": "Alice@Example.COM", "source": "instagram"})
        assert r1.status_code == 201
        assert "on the list" in r1.json()["message"].lower()
        mock_send.assert_called_once_with("alice@example.com")

    # Case-variant duplicate must return 409
    r2 = client.post("/api/waitlist", json={"email": "alice@example.com"})
    assert r2.status_code == 409
    assert isinstance(r2.json()["detail"], str)


def test_waitlist_invalid_email_returns_plain_string_422(client: TestClient):
    resp = client.post("/api/waitlist", json={"email": "not-an-email"})
    assert resp.status_code == 422
    body = resp.json()
    assert isinstance(body["detail"], str)
    assert "[object" not in body["detail"]


def test_waitlist_rejects_malicious_source(client: TestClient):
    resp = client.post(
        "/api/waitlist",
        json={"email": "user@example.com", "source": "<img src=x onerror=alert(1)>"},
    )
    assert resp.status_code == 422
    assert isinstance(resp.json()["detail"], str)


def test_waitlist_honeypot_silently_ignores_bots(client: TestClient):
    resp = client.post(
        "/api/waitlist",
        json={"email": "bot@example.com", "website": "https://spam.example"},
    )
    assert resp.status_code == 201

    db = server.SessionLocal()
    try:
        assert db.query(server.WaitlistEntry).count() == 0
    finally:
        db.close()


def test_waitlist_rate_limit_returns_429(client: TestClient):
    for i in range(5):
        r = client.post("/api/waitlist", json={"email": f"user{i}@example.com"})
        assert r.status_code == 201

    r_limited = client.post("/api/waitlist", json={"email": "user5@example.com"})
    assert r_limited.status_code == 429
    assert "retry-after" in r_limited.headers


# ── Unsubscribe Flow (B3) ───────────────────────────────────────────────────
def test_unsubscribe_get_and_post_flow(client: TestClient):
    email = "leave@example.com"
    r_join = client.post("/api/waitlist", json={"email": email})
    assert r_join.status_code == 201

    token = server.generate_unsubscribe_token(email)

    # Invalid token rejected
    r_bad = client.get(f"/unsubscribe?email={email}&token=badtoken")
    assert r_bad.status_code == 400

    # Valid GET shows confirmation form without deleting yet
    r_get = client.get(f"/unsubscribe?email={email}&token={token}")
    assert r_get.status_code == 200
    assert "Confirm unsubscribe" in r_get.text

    # POST removes entry (supports RFC 8058 One-Click)
    r_post = client.post(
        f"/unsubscribe?email={email}&token={token}",
        data={"List-Unsubscribe": "One-Click"},
        headers={"Accept": "application/json"},
    )
    assert r_post.status_code == 200

    # User can now re-join without 409
    r_rejoin = client.post("/api/waitlist", json={"email": email})
    assert r_rejoin.status_code == 201


# ── Port Parsing (C8) ───────────────────────────────────────────────────────
def test_parse_port_validation():
    assert server.parse_port(["8080"]) == 8080
    with pytest.raises(SystemExit):
        server.parse_port(["not-a-port"])
    with pytest.raises(SystemExit):
        server.parse_port(["99999"])
