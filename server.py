"""
JAGAVE Waitlist Server
=======================
FastAPI backend that:
  - Serves the isolated static frontend from ./static/
  - Serves optimized WebP/JPEG images and icons from an explicit allowlist
  - Accepts waitlist email submissions via POST /api/waitlist (HTTP 201)
  - Stores normalized emails in Turso (libSQL/SQLite; auto-creates table on startup)
  - Sends a welcome confirmation email asynchronously via Resend (BackgroundTasks)
  - Supports signed RFC 8058 one-click & browser unsubscribe via GET/POST /unsubscribe
  - Exposes readiness health checks at GET /healthz

Usage:
    python server.py [port]

Environment variables (loaded from .env via python-dotenv):
  TURSO_DATABASE_URL, TURSO_AUTH_TOKEN  — Turso connection details (or sqlite:///...)
  RESEND_API_KEY                        — Resend API key for welcome emails
  RESEND_FROM_EMAIL, RESEND_FROM_NAME   — Sender identity (verified domain)
  PUBLIC_ORIGIN                         — Public site origin (for CORS + email links)
  UNSUBSCRIBE_SECRET                    — HMAC secret for signing unsubscribe links
  RATE_LIMIT_MAX_REQUESTS               — Max waitlist requests per IP per window (default 5)
  RATE_LIMIT_WINDOW_SECONDS             — Rate limit window in seconds (default 60)
  PORT                                  — HTTP listen port (default 8000)
"""

from __future__ import annotations

import hashlib
import hmac
import io
import logging
import os
import re
import secrets
import sys
import time
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import quote

from dotenv import load_dotenv
from fastapi import BackgroundTasks, FastAPI, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, EmailStr, field_validator
from sqlalchemy import Column, DateTime, Integer, String, create_engine, func, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import declarative_base, sessionmaker
from starlette.exceptions import HTTPException as StarletteHTTPException

# ── Load .env before reading environment variables ──────────────────────────
load_dotenv()

# ── Logging ─────────────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-8s  %(message)s",
)
logger = logging.getLogger("jagave")

# ── Paths ───────────────────────────────────────────────────────────────────
BASE_DIR = Path(__file__).parent.resolve()
STATIC_DIR = BASE_DIR / "static"
SOURCE_IMAGES_DIR = BASE_DIR / "jagave_images"

# ── Database ────────────────────────────────────────────────────────────────
TURSO_DATABASE_URL = os.getenv(
    "TURSO_DATABASE_URL",
    "libsql://globrewwaitlist-pulkit3010.aws-ap-northeast-1.turso.io",
)
TURSO_AUTH_TOKEN = os.getenv("TURSO_AUTH_TOKEN", "")


def _build_engine():
    """Build the SQLAlchemy engine for Turso (libsql) or local SQLite.

    `sqlalchemy-libsql` 0.2.0's URL parser drops `authToken` from the query
    string before it reaches `libsql.connect()`, so Turso always rejects the
    connection with `empty JWT token`. We hand libsql the token directly via
    a `creator` while keeping the libsql dialect so its `on_connect` skips
    `create_function` (which libsql does not support).
    """
    if TURSO_DATABASE_URL.startswith("libsql://"):
        import libsql_experimental as libsql

        def _creator():
            return libsql.connect(TURSO_DATABASE_URL, auth_token=TURSO_AUTH_TOKEN)

        return create_engine(
            "sqlite+libsql://",
            creator=_creator,
            pool_pre_ping=True,
        )

    connect_args = {"check_same_thread": False} if TURSO_DATABASE_URL.startswith("sqlite") else {}
    return create_engine(TURSO_DATABASE_URL, pool_pre_ping=True, connect_args=connect_args)


engine = _build_engine()
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()

# ── Public config ──────────────────────────────────────────────────────────
PUBLIC_ORIGIN = os.getenv("PUBLIC_ORIGIN", "http://localhost:8000").rstrip("/")
RESEND_FROM_EMAIL = os.getenv("RESEND_FROM_EMAIL", "onboarding@resend.dev")
RESEND_FROM_NAME = os.getenv("RESEND_FROM_NAME", "JAGAVE")

_UNSUBSCRIBE_SECRET_RAW = os.getenv("UNSUBSCRIBE_SECRET", "").strip()
if not _UNSUBSCRIBE_SECRET_RAW:
    _UNSUBSCRIBE_SECRET_RAW = secrets.token_hex(32)
    logger.warning(
        "UNSUBSCRIBE_SECRET is not set; using an ephemeral secret. "
        "Set UNSUBSCRIBE_SECRET in production so unsubscribe links persist across restarts."
    )
UNSUBSCRIBE_SECRET = _UNSUBSCRIBE_SECRET_RAW.encode("utf-8")

RATE_LIMIT_MAX_REQUESTS = int(os.getenv("RATE_LIMIT_MAX_REQUESTS", "5"))
RATE_LIMIT_WINDOW_SECONDS = int(os.getenv("RATE_LIMIT_WINDOW_SECONDS", "60"))

SOURCE_PATTERN = re.compile(r"^[A-Za-z0-9._-]{1,64}$")

# ── Semantic image allowlist (maps clean URLs to jagave_images/ sources) ───
IMAGE_MANIFEST: dict[str, tuple[str, int]] = {
    "hero-coffee-morning.webp": ("Gemini_Generated_Image_9bwqc39bwqc39bwq.png", 1200),
    "ingredient-arabica.webp": ("Gemini_Generated_Image_unv0fvunv0fvunv0.png", 800),
    "ingredient-vegan-peptides.webp": ("Gemini_Generated_Image_ggfct5ggfct5ggfc.png", 800),
    "ingredient-glutathione.webp": ("Gemini_Generated_Image_qq9qmvqq9qmvqq9q.png", 800),
    "ingredient-vitamin-c.webp": ("Gemini_Generated_Image_ml64y4ml64y4ml64.png", 800),
    "ingredient-rice-ceramosides.webp": ("Gemini_Generated_Image_gbccakgbccakgbcc.png", 800),
    "ingredient-hyaluronate.webp": ("ChatGPT Image Aug 2, 2026, 08_12_54 AM.png", 800),
    "ingredient-astaxanthin.webp": ("Gemini_Generated_Image_fv328bfv328bfv32.png", 800),
    "preview-coffee-base.webp": ("Gemini_Generated_Image_unv0fvunv0fvunv0.png", 900),
    "preview-formula.webp": ("ChatGPT Image Aug 2, 2026, 08_14_18 AM.png", 900),
    "preview-ritual.webp": ("Gemini_Generated_Image_9bwqc39bwqc39bwq.png", 900),
}
_IMAGE_CACHE: dict[str, tuple[bytes, str]] = {}


# ── Helpers ─────────────────────────────────────────────────────────────────
def _hash_email(email: str) -> str:
    """Return a short non-reversible hash for PII-safe structured logging."""
    return hashlib.sha256(email.strip().lower().encode("utf-8")).hexdigest()[:12]


def generate_unsubscribe_token(email: str) -> str:
    """Create an HMAC-SHA256 token bound to a normalized email address."""
    normalized = email.strip().lower().encode("utf-8")
    return hmac.new(UNSUBSCRIBE_SECRET, normalized, hashlib.sha256).hexdigest()


def verify_unsubscribe_token(email: str, token: str) -> bool:
    """Constant-time verification of an unsubscribe token."""
    if not email or not token:
        return False
    expected = generate_unsubscribe_token(email)
    return hmac.compare_digest(expected, token.strip())


class SlidingWindowRateLimiter:
    """In-memory per-IP sliding-window rate limiter."""

    def __init__(self, max_requests: int, window_seconds: int) -> None:
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._hits: dict[str, deque[float]] = defaultdict(deque)

    def check(self, key: str) -> tuple[bool, int]:
        now = time.monotonic()
        cutoff = now - self.window_seconds
        bucket = self._hits[key]
        while bucket and bucket[0] <= cutoff:
            bucket.popleft()
        if len(bucket) >= self.max_requests:
            retry_after = max(1, int(self.window_seconds - (now - bucket[0])) + 1)
            return False, retry_after
        bucket.append(now)
        return True, 0

    def reset(self) -> None:
        self._hits.clear()


rate_limiter = SlidingWindowRateLimiter(RATE_LIMIT_MAX_REQUESTS, RATE_LIMIT_WINDOW_SECONDS)


def _client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for", "")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


# ── Waitlist Model ──────────────────────────────────────────────────────────
class WaitlistEntry(Base):
    __tablename__ = "waitlist"

    id = Column(Integer, primary_key=True, autoincrement=True)
    email = Column(String(320), unique=True, nullable=False, index=True)
    source = Column(String(64), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


# ── Pydantic Schemas ────────────────────────────────────────────────────────
class WaitlistRequest(BaseModel):
    email: EmailStr
    source: str | None = None
    website: str | None = None  # Honeypot field (must remain empty for humans)

    @field_validator("email", mode="after")
    @classmethod
    def normalize_email(cls, value: EmailStr) -> str:
        return str(value).strip().lower()

    @field_validator("source", mode="before")
    @classmethod
    def validate_source(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = str(value).strip()
        if not cleaned:
            return None
        if not SOURCE_PATTERN.fullmatch(cleaned):
            raise ValueError(
                "Attribution source may only contain letters, numbers, dots, underscores, and hyphens (max 64 chars)."
            )
        return cleaned


class WaitlistResponse(BaseModel):
    message: str


# ── Lifespan (replaces deprecated @app.on_event("startup")) ────────────────
@asynccontextmanager
async def lifespan(app: FastAPI):
    """Create the waitlist table if missing and apply lightweight migrations."""
    try:
        Base.metadata.create_all(bind=engine)
        with engine.begin() as conn:
            columns = {row[1] for row in conn.execute(text("PRAGMA table_info(waitlist)"))}
            if "source" not in columns:
                conn.execute(text("ALTER TABLE waitlist ADD COLUMN source VARCHAR(64)"))
        app.state.db_ready = True
        logger.info("Database tables checked/created successfully.")
    except Exception as exc:
        app.state.db_ready = False
        logger.error(
            "Database initialization failed (%s). "
            "Waitlist endpoint and /healthz will report 503 until the database is reachable.",
            exc,
        )
    yield


# ── FastAPI App ─────────────────────────────────────────────────────────────
app = FastAPI(title="JAGAVE Waitlist API", version="2.0.0", lifespan=lifespan)
app.state.db_ready = False

app.add_middleware(
    CORSMiddleware,
    allow_origins=[PUBLIC_ORIGIN],
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Content-Type"],
)


# ── Security Headers Middleware ─────────────────────────────────────────────
CSP_POLICY = (
    "default-src 'self'; "
    "script-src 'self' https://cdn.jsdelivr.net; "
    "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
    "font-src 'self' https://fonts.gstatic.com; "
    "img-src 'self' data:; "
    "connect-src 'self'; "
    "object-src 'none'; "
    "base-uri 'self'; "
    "frame-ancestors 'none'"
)


@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    # Block dotfiles, VCS metadata, and Python source paths explicitly.
    raw_path = request.url.path
    segments = [seg for seg in raw_path.split("/") if seg]
    if any(seg.startswith(".") for seg in segments) or raw_path.endswith((".py", ".pyc", ".env")):
        return _not_found_response(request)

    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
    if not raw_path.startswith(("/docs", "/redoc", "/openapi.json")):
        response.headers.setdefault("Content-Security-Policy", CSP_POLICY)
    return response


# ── Exception Handlers ──────────────────────────────────────────────────────
def _not_found_response(request: Request) -> Response:
    if request.url.path.startswith("/api/"):
        return JSONResponse(status_code=404, content={"detail": "Not found."})
    not_found_page = STATIC_DIR / "404.html"
    if not_found_page.is_file():
        return HTMLResponse(content=not_found_page.read_text(encoding="utf-8"), status_code=404)
    return HTMLResponse(content="<h1>404 — Not Found</h1>", status_code=404)


@app.exception_handler(StarletteHTTPException)
async def http_exception_handler(request: Request, exc: StarletteHTTPException):
    if exc.status_code == 404:
        return _not_found_response(request)
    return JSONResponse(
        status_code=exc.status_code,
        content={"detail": str(exc.detail)},
        headers=getattr(exc, "headers", None),
    )


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(_request: Request, exc: RequestValidationError):
    """Return a plain-string detail so clients never render [object Object]."""
    errors = exc.errors()
    if errors:
        first = errors[0]
        loc = first.get("loc", ())
        field = loc[-1] if loc else ""
        if field == "email":
            message = "Please enter a valid email address."
        else:
            raw_msg = str(first.get("msg", "Invalid request payload."))
            message = raw_msg.removeprefix("Value error, ")
    else:
        message = "Invalid request payload."
    return JSONResponse(status_code=422, content={"detail": message})


# ── Resend helper ───────────────────────────────────────────────────────────
def send_welcome_email(to_email: str) -> bool:
    """Send a welcome/confirmation email via Resend in a background task."""
    email_hash = _hash_email(to_email)
    api_key = os.getenv("RESEND_API_KEY", "")
    if not api_key or not api_key.startswith("re_"):
        logger.info("Resend API key not configured; skipping welcome email (hash=%s)", email_hash)
        return False

    token = generate_unsubscribe_token(to_email)
    unsubscribe_url = f"{PUBLIC_ORIGIN}/unsubscribe?email={quote(to_email)}&token={token}"

    try:
        import resend

        resend.api_key = api_key
        params = {
            "from": f"{RESEND_FROM_NAME} <{RESEND_FROM_EMAIL}>",
            "to": [to_email],
            "subject": "You're on the JAGAVE waitlist",
            "headers": {
                "List-Unsubscribe": f"<{unsubscribe_url}>",
                "List-Unsubscribe-Post": "List-Unsubscribe=One-Click",
            },
            "html": (
                "<div style='font-family: Inter, sans-serif; max-width: 480px; margin: 0 auto; padding: 1rem;'>"
                "  <h2 style='font-family: Georgia, serif; font-weight: 300; color: #1C1917; margin: 0 0 1rem;'>"
                "    You're on the list."
                "  </h2>"
                "  <p style='color: #444; line-height: 1.65; margin: 0 0 1rem;'>"
                "    Thank you for joining the JAGAVE waitlist. "
                "    We'll send quiet notes from the studio, release timing, "
                "    and an invitation when the first pour is ready."
                "  </p>"
                "  <p style='color: #444; line-height: 1.65; margin: 0 0 1.5rem;'>"
                "    If you'd prefer not to hear from us, you can unsubscribe at any time."
                "  </p>"
                "  <hr style='border: 0; border-top: 1px solid #eee; margin: 1.5rem 0;'>"
                "  <p style='color: #888; font-size: 0.8rem; line-height: 1.5; margin: 0;'>"
                f"    &mdash; {RESEND_FROM_NAME} Studio<br>"
                f"    <a href='{unsubscribe_url}' style='color: #888;'>Unsubscribe</a>"
                "  </p>"
                "</div>"
            ),
        }
        response = resend.Emails.send(params)
        email_id = response.get("id") if isinstance(response, dict) else getattr(response, "id", None)
        logger.info("Welcome email sent (hash=%s, id=%s)", email_hash, email_id)
        return True
    except Exception as exc:
        logger.warning("Failed to send welcome email (hash=%s): %s", email_hash, exc)
        return False


# ── Image & Icon Optimization Helpers ──────────────────────────────────────
def _render_optimized_image(filename: str) -> tuple[bytes, str] | None:
    if filename in _IMAGE_CACHE:
        return _IMAGE_CACHE[filename]

    if filename == "og.jpg":
        payload = _build_og_card()
        if payload:
            _IMAGE_CACHE[filename] = payload
        return payload

    spec = IMAGE_MANIFEST.get(filename)
    if not spec:
        return None
    src_name, max_width = spec
    src_path = SOURCE_IMAGES_DIR / src_name
    if not src_path.is_file():
        return None

    try:
        from PIL import Image

        with Image.open(src_path) as im:
            rgb = im.convert("RGB")
            if rgb.width > max_width:
                ratio = max_width / float(rgb.width)
                rgb = rgb.resize((max_width, int(rgb.height * ratio)), Image.Resampling.LANCZOS)
            buf = io.BytesIO()
            rgb.save(buf, format="WEBP", quality=82, method=4)
            result = (buf.getvalue(), "image/webp")
            _IMAGE_CACHE[filename] = result
            return result
    except Exception as exc:
        logger.warning("Pillow optimization failed for %s (%s); falling back to PNG", filename, exc)
        result = (src_path.read_bytes(), "image/png")
        _IMAGE_CACHE[filename] = result
        return result


def _build_og_card() -> tuple[bytes, str] | None:
    """Generate a 1200x630 Open Graph card composited from the hero image."""
    hero_src = SOURCE_IMAGES_DIR / "Gemini_Generated_Image_9bwqc39bwqc39bwq.png"
    try:
        from PIL import Image, ImageDraw

        canvas = Image.new("RGB", (1200, 630), (253, 251, 247))  # #FDFBF7 ivory
        draw = ImageDraw.Draw(canvas)

        # Left editorial panel accent bar & typography blocks
        draw.rectangle([0, 0, 1200, 10], fill=(28, 25, 23))  # #1C1917 espresso
        draw.rectangle([60, 70, 140, 74], fill=(125, 94, 36))  # #7D5E24 gold-text
        draw.text((60, 96), "JAGAVE", fill=(28, 25, 23))
        draw.text((60, 140), "COFFEE, REIMAGINED FOR EVERYDAY RADIANCE.", fill=(125, 94, 36))
        draw.text(
            (60, 190),
            "Freeze-dried Arabica · 2,800 mg Vegan Collagen Peptides · 500 mg Glutathione",
            fill=(74, 68, 63),
        )
        draw.text((60, 560), "PRE-LAUNCH · FORMULA NO. 001 · 10 G SACHET", fill=(125, 94, 36))

        if hero_src.is_file():
            with Image.open(hero_src) as im:
                rgb = im.convert("RGB")
                # Center-crop to 480x550 frame on the right
                target_w, target_h = 460, 530
                src_ratio = rgb.width / rgb.height
                dst_ratio = target_w / target_h
                if src_ratio > dst_ratio:
                    new_w = int(rgb.height * dst_ratio)
                    left = (rgb.width - new_w) // 2
                    rgb = rgb.crop((left, 0, left + new_w, rgb.height))
                else:
                    new_h = int(rgb.width / dst_ratio)
                    top = (rgb.height - new_h) // 2
                    rgb = rgb.crop((0, top, rgb.width, top + new_h))
                rgb = rgb.resize((target_w, target_h), Image.Resampling.LANCZOS)
                draw.rectangle([672, 42, 1148, 588], outline=(200, 190, 175), width=2)
                canvas.paste(rgb, (680, 50))

        buf = io.BytesIO()
        canvas.save(buf, format="JPEG", quality=86, optimize=True)
        return (buf.getvalue(), "image/jpeg")
    except Exception as exc:
        logger.warning("Could not generate OG card: %s", exc)
        return None


def _build_brand_icon(size: int, fmt: str) -> tuple[bytes, str] | None:
    cache_key = f"__icon_{size}_{fmt}"
    if cache_key in _IMAGE_CACHE:
        return _IMAGE_CACHE[cache_key]
    try:
        from PIL import Image, ImageDraw

        img = Image.new("RGBA", (size, size), (28, 25, 23, 255))  # espresso background
        draw = ImageDraw.Draw(img)
        pad = max(2, size // 12)
        draw.rectangle([pad, pad, size - pad - 1, size - pad - 1], outline=(230, 198, 135, 255), width=max(1, size // 32))
        # Subtle gold dot accent in center
        cx, cy = size // 2, size // 2
        r = max(4, size // 5)
        draw.ellipse([cx - r, cy - r, cx + r, cy + r], outline=(230, 198, 135, 255), width=max(2, size // 16))
        buf = io.BytesIO()
        if fmt == "ICO":
            img.save(buf, format="ICO", sizes=[(32, 32), (16, 16)])
            mime = "image/x-icon"
        else:
            img.save(buf, format="PNG", optimize=True)
            mime = "image/png"
        result = (buf.getvalue(), mime)
        _IMAGE_CACHE[cache_key] = result
        return result
    except Exception as exc:
        logger.warning("Could not generate icon %s: %s", cache_key, exc)
        return None


# ── System & Asset Routes ───────────────────────────────────────────────────
@app.get("/healthz")
def healthz():
    """Readiness probe verifying database connectivity."""
    db = SessionLocal()
    try:
        db.execute(text("SELECT 1"))
        app.state.db_ready = True
        return {"status": "ok", "database": "connected"}
    except Exception as exc:
        app.state.db_ready = False
        logger.error("Health check failed: %s", exc)
        return JSONResponse(
            status_code=503,
            content={"status": "degraded", "database": "unavailable"},
        )
    finally:
        db.close()


@app.get("/images/{filename}")
def serve_image(filename: str):
    """Serve pre-built static/images/* files or optimized WebP/JPEG from the allowlist."""
    # Prefer a pre-built static file if present and strictly inside static/images/
    static_images_dir = (STATIC_DIR / "images").resolve()
    candidate = (static_images_dir / filename).resolve()
    if candidate.parent == static_images_dir and candidate.is_file():
        return FileResponse(candidate, headers={"Cache-Control": "public, max-age=86400"})

    rendered = _render_optimized_image(filename)
    if not rendered:
        raise HTTPException(status_code=404, detail="Image not found.")
    data, media_type = rendered
    return Response(
        content=data,
        media_type=media_type,
        headers={"Cache-Control": "public, max-age=86400"},
    )


@app.get("/favicon.ico")
def serve_favicon_ico():
    static_ico = STATIC_DIR / "favicon.ico"
    if static_ico.is_file():
        return FileResponse(static_ico, media_type="image/x-icon")
    icon = _build_brand_icon(32, "ICO")
    if not icon:
        raise HTTPException(status_code=404, detail="Not found.")
    return Response(content=icon[0], media_type=icon[1], headers={"Cache-Control": "public, max-age=86400"})


@app.get("/apple-touch-icon.png")
def serve_apple_touch_icon():
    static_png = STATIC_DIR / "apple-touch-icon.png"
    if static_png.is_file():
        return FileResponse(static_png, media_type="image/png")
    icon = _build_brand_icon(180, "PNG")
    if not icon:
        raise HTTPException(status_code=404, detail="Not found.")
    return Response(content=icon[0], media_type=icon[1], headers={"Cache-Control": "public, max-age=86400"})


# ── API Endpoint ────────────────────────────────────────────────────────────
@app.post("/api/waitlist", response_model=WaitlistResponse, status_code=201)
def join_waitlist(
    payload: WaitlistRequest,
    request: Request,
    background_tasks: BackgroundTasks,
):
    """
    Add a normalized email to the waitlist and queue a welcome email.

    Expects JSON: { "email": "user@example.com", "source": "instagram" }
    Returns 201 on success, 409 if already registered, 422 on invalid input,
    429 on rate limit, 503 if DB unavailable.
    """
    # Rate limit check
    allowed, retry_after = rate_limiter.check(_client_ip(request))
    if not allowed:
        raise HTTPException(
            status_code=429,
            detail="Too many requests. Please wait a moment before trying again.",
            headers={"Retry-After": str(retry_after)},
        )

    # Silent honeypot trap for automated bots
    if payload.website and payload.website.strip():
        logger.info("Honeypot triggered; ignoring automated submission.")
        return WaitlistResponse(
            message="You are on the list. We will write when the first pour is ready."
        )

    normalized_email = str(payload.email).strip().lower()
    email_hash = _hash_email(normalized_email)

    db = SessionLocal()
    try:
        db.execute(text("SELECT 1"))

        entry = WaitlistEntry(email=normalized_email, source=payload.source)
        db.add(entry)
        db.commit()
        db.refresh(entry)

        logger.info("Waitlist entry created (hash=%s, id=%s)", email_hash, entry.id)

        # Non-blocking background email dispatch
        background_tasks.add_task(send_welcome_email, normalized_email)

        return WaitlistResponse(
            message="You are on the list. We will write when the first pour is ready."
        )

    except IntegrityError:
        db.rollback()
        logger.info("Duplicate waitlist attempt (hash=%s)", email_hash)
        raise HTTPException(
            status_code=409,
            detail="This email is already on the waitlist.",
        ) from None
    except ValueError as exc:
        db.rollback()
        # libsql-experimental surfaces UNIQUE-constraint failures as ValueError.
        if "UNIQUE constraint failed" in str(exc):
            logger.info("Duplicate waitlist attempt (hash=%s)", email_hash)
            raise HTTPException(
                status_code=409,
                detail="This email is already on the waitlist.",
            ) from None
        logger.error("Database value error (hash=%s): %s", email_hash, exc)
        raise HTTPException(
            status_code=503,
            detail="Waitlist is temporarily unavailable. Please try again later.",
        ) from exc
    except Exception as exc:
        db.rollback()
        logger.error("Database error (hash=%s): %s", email_hash, exc)
        raise HTTPException(
            status_code=503,
            detail="Waitlist is temporarily unavailable. Please try again later.",
        ) from exc
    finally:
        db.close()


# ── Unsubscribe Endpoint (GET confirmation + RFC 8058 POST one-click) ──────
def _render_unsubscribe_html(title: str, heading: str, body_html: str, status_code: int = 200) -> HTMLResponse:
    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>{title} — JAGAVE</title>
<meta name="robots" content="noindex, nofollow">
<link rel="icon" type="image/svg+xml" href="/favicon.svg">
<link rel="icon" type="image/x-icon" href="/favicon.ico">
<link rel="apple-touch-icon" href="/apple-touch-icon.png">
<link rel="stylesheet" href="/style.css">
</head>
<body>
<main class="notfound">
  <div class="notfound-grid">
    <span class="notfound-eyebrow">— Waitlist Preferences</span>
    <h1>{heading}</h1>
    {body_html}
  </div>
</main>
</body>
</html>"""
    return HTMLResponse(content=html, status_code=status_code)


@app.get("/unsubscribe", response_class=HTMLResponse)
def unsubscribe_page(email: str = "", token: str = ""):
    """Display a confirmation page so link scanners cannot trigger accidental unsubscribes."""
    normalized = email.strip().lower()
    if not verify_unsubscribe_token(normalized, token):
        return _render_unsubscribe_html(
            "Invalid Unsubscribe Link",
            "This link has <em>expired</em>.",
            (
                "<p>We could not verify this unsubscribe request. "
                "Please use the link from your latest JAGAVE email, or write to "
                "<a href='mailto:hello@jagave.com'>hello@jagave.com</a>.</p>"
                "<a href='/' class='notfound-cta'>Return home <span class='arrow'>→</span></a>"
            ),
            status_code=400,
        )

    safe_email_q = quote(normalized)
    safe_token_q = quote(token.strip())
    return _render_unsubscribe_html(
        "Unsubscribe",
        "Leave the <em>waitlist</em>?",
        (
            "<p>Click below to remove your email address from the JAGAVE pre-launch waitlist.</p>"
            f"<form method='post' action='/unsubscribe?email={safe_email_q}&token={safe_token_q}'>"
            "<button type='submit' class='notfound-cta'>Confirm unsubscribe <span class='arrow'>→</span></button>"
            "</form>"
        ),
    )


@app.post("/unsubscribe")
async def unsubscribe_action(request: Request, email: str = "", token: str = ""):
    """Process unsubscribe requests (supports RFC 8058 One-Click POST and browser forms)."""
    target_email = email.strip().lower()
    target_token = token.strip()

    if not target_email or not target_token:
        content_type = request.headers.get("content-type", "")
        if "application/json" in content_type:
            try:
                body = await request.json()
                target_email = str(body.get("email", target_email)).strip().lower()
                target_token = str(body.get("token", target_token)).strip()
            except Exception:
                pass
        else:
            try:
                form = await request.form()
                target_email = str(form.get("email", target_email)).strip().lower()
                target_token = str(form.get("token", target_token)).strip()
            except Exception:
                pass

    if not verify_unsubscribe_token(target_email, target_token):
        raise HTTPException(status_code=400, detail="Invalid or expired unsubscribe link.")

    email_hash = _hash_email(target_email)
    db = SessionLocal()
    try:
        deleted = (
            db.query(WaitlistEntry)
            .filter(func.lower(WaitlistEntry.email) == target_email)
            .delete(synchronize_session=False)
        )
        db.commit()
        logger.info("Unsubscribe processed (hash=%s, removed=%d)", email_hash, deleted)
    except Exception as exc:
        db.rollback()
        logger.error("Unsubscribe failed (hash=%s): %s", email_hash, exc)
        raise HTTPException(status_code=503, detail="Unable to process unsubscribe right now.") from exc
    finally:
        db.close()

    accept = request.headers.get("accept", "")
    if "text/html" in accept and "application/json" not in accept:
        return _render_unsubscribe_html(
            "Unsubscribed",
            "You've been <em>removed</em>.",
            (
                "<p>Your email address has been removed from the JAGAVE waitlist. "
                "You won't receive further launch updates from us.</p>"
                "<a href='/' class='notfound-cta'>Return home <span class='arrow'>→</span></a>"
            ),
        )
    return {"message": "You have been unsubscribed from the JAGAVE waitlist."}


# ── Serve isolated static frontend ─────────────────────────────────────────
app.mount("/", StaticFiles(directory=str(STATIC_DIR), html=True), name="frontend")


# ── Entrypoint ──────────────────────────────────────────────────────────────
def parse_port(argv: list[str] | None = None) -> int:
    args = argv if argv is not None else sys.argv[1:]
    raw = args[0] if args else os.getenv("PORT", "8000")
    try:
        port = int(raw)
        if not (1 <= port <= 65535):
            raise ValueError("port out of range")
        return port
    except ValueError as exc:
        raise SystemExit(f"Invalid port '{raw}': must be an integer between 1 and 65535.") from exc


def main():
    import uvicorn

    port = parse_port()
    logger.info("Starting JAGAVE server on http://0.0.0.0:%d", port)
    logger.info("API docs at http://localhost:%d/docs", port)
    uvicorn.run(
        "server:app",
        host="0.0.0.0",
        port=port,
        reload=False,
        log_level="info",
    )


if __name__ == "__main__":
    main()
