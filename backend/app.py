"""
Main Flask application entry point for HireWire (AI Job Hunter & Cover Letter Generator).
Multi-user SQLite auth, per-user BYOK encrypted Gemini API keys, Discover Jobs with TTL cache,
and Manifest V3 Chrome Extension REST API.
"""

from collections import Counter
from functools import wraps
import io
import json
import os
import re
import sqlite3
import uuid

from dotenv import load_dotenv
from flask import (
    Flask,
    flash,
    g,
    jsonify,
    redirect,
    render_template,
    request,
    send_from_directory,
    session,
    url_for,
)
from flask_cors import CORS
from PyPDF2 import PdfReader
from werkzeug.security import check_password_hash, generate_password_hash

from database import close_db, ensure_schema_migrations, execute_db, get_db, init_db, query_db
from services.ai_service import (
    KNOWN_TECH_KEYWORDS,
    _keyword_present,
    analyze_job_and_generate_cover_letter,
    test_gemini_api_key,
)
from services.job_discovery_service import (
    build_quick_launch_links,
    discover_jobs,
    suggest_search_profile,
)
from services.security_service import (
    decrypt_api_key,
    encrypt_api_key,
    generate_api_token,
    mask_api_key,
    mask_token,
)

# Load local .env if present (never commit .env to git)
load_dotenv()

app = Flask(__name__)

IS_PRODUCTION = os.getenv("HIREWIRE_ENV", "").strip().lower() == "production"
app.config["SECRET_KEY"] = os.getenv("SECRET_KEY", "dev-hirewire-cs50-secret-key-change-in-production")
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
app.config["SESSION_COOKIE_SECURE"] = IS_PRODUCTION or (
    os.getenv("SESSION_COOKIE_SECURE", "").strip().lower() in ("1", "true", "yes")
)
app.config["SEND_FILE_MAX_AGE_DEFAULT"] = 604800  # 7-day static asset caching

# Explicit CORS allowlist for production Vercel site, PythonAnywhere, Chrome Extensions, and localhost
_ALLOWED_ORIGINS = [
    r"^https://hirewire\.kareemmas3ud\.me$",
    r"^https://[a-zA-Z0-9-]+\.pythonanywhere\.com$",
    r"^chrome-extension://.*$",
    r"^http://127\.0\.0\.1(:\d+)?$",
    r"^http://localhost(:\d+)?$",
]
extra_origins = [o.strip() for o in os.getenv("CORS_ALLOWED_ORIGINS", "").split(",") if o.strip()]
_ALLOWED_ORIGINS.extend(extra_origins)

CORS(
    app,
    resources={r"/api/*": {"origins": _ALLOWED_ORIGINS}},
    allow_headers=["Content-Type", "Authorization", "X-HireWire-Token", "X-Requested-With"],
    methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    supports_credentials=True,
)

# Register database context teardown
app.teardown_appcontext(close_db)

VALID_ENTRY_CATEGORIES = ("Experience", "Project", "Education", "Certification")
EXTRA_RESUME_KEYWORDS = [
    "RESTful API Design", "Responsive Design", "Data Structures", "Algorithms",
]


def _safe_next_url(raw_next: str) -> str:
    """Prevent open redirects; allow only local relative paths."""
    candidate = (raw_next or "").strip()
    if candidate.startswith("/") and not candidate.startswith("//") and not candidate.startswith("/\\"):
        return candidate
    return url_for("dashboard")


def _extract_bearer_token() -> str:
    auth_header = (request.headers.get("Authorization") or "").strip()
    if auth_header.lower().startswith("bearer "):
        return auth_header[7:].strip()
    alt = (request.headers.get("X-HireWire-Token") or "").strip()
    return alt


def _sanitize_user(row):
    """Strip sensitive columns before passing user dict into templates or JSON."""
    if not row:
        return None
    full_name = row.get("full_name") or row.get("name") or "HireWire User"
    return {
        "id": row["id"],
        "full_name": full_name,
        "name": row.get("name") or full_name,
        "email": row["email"],
        "created_at": row.get("created_at"),
    }


def _fetch_user_raw_by_id(user_id: int):
    return query_db(
        """
        SELECT id, full_name, name, email, password_hash, encrypted_gemini_key, api_token, created_at
        FROM users
        WHERE id = ?
        LIMIT 1
        """,
        (user_id,),
        one=True,
    )


def _fetch_user_raw_by_token(token: str):
    if not token:
        return None
    return query_db(
        """
        SELECT id, full_name, name, email, password_hash, encrypted_gemini_key, api_token, created_at
        FROM users
        WHERE api_token = ?
        LIMIT 1
        """,
        (token,),
        one=True,
    )


def get_current_user():
    """Return the authenticated sanitized user for the current request, or None."""
    return getattr(g, "user", None)


def get_current_user_gemini_key() -> str:
    """Decrypt and return ONLY the current authenticated user's BYOK Gemini key."""
    raw_user = getattr(g, "raw_user", None)
    if not raw_user:
        return ""
    return decrypt_api_key(raw_user.get("encrypted_gemini_key"), app.config["SECRET_KEY"])


def _get_public_dashboard_url() -> str:
    configured = os.getenv("PUBLIC_APP_URL", "").strip().rstrip("/")
    if configured:
        return configured
    return request.host_url.rstrip("/")


@app.before_request
def ensure_db_and_auth():
    """Ensure DB exists, apply safe additive migrations, and resolve authenticated user."""
    g.raw_user = None
    g.user = None

    # Skip DB/session lookups for immutable static files & favicon
    if request.path.startswith("/static/") or request.path == "/favicon.ico":
        return

    base_dir = os.path.dirname(os.path.abspath(__file__))
    db_file = os.path.join(base_dir, os.getenv("DATABASE_PATH", "jobhunter.db"))
    if not os.path.exists(db_file):
        print(f"[*] Database file missing. Auto-initializing at {db_file}...")
        init_db()
    ensure_schema_migrations(get_db())

    token = _extract_bearer_token()
    if token:
        raw_user = _fetch_user_raw_by_token(token)
        g.raw_user = raw_user
        g.user = _sanitize_user(raw_user)
        return

    uid = session.get("user_id")
    if uid is not None:
        raw_user = _fetch_user_raw_by_id(uid)
        if raw_user:
            g.raw_user = raw_user
            g.user = _sanitize_user(raw_user)
        else:
            session.pop("user_id", None)


@app.after_request
def apply_cache_headers(response):
    """Apply clean long-lived cache headers on static assets to speed up repeat loads."""
    if request.path.startswith("/static/") or request.path == "/favicon.ico":
        response.headers.setdefault("Cache-Control", "public, max-age=604800, immutable")
    return response


def login_required(view_func):
    """Enforce authentication on user-scoped web views and REST API endpoints."""
    @wraps(view_func)
    def wrapped(*args, **kwargs):
        if g.user is None:
            if request.path.startswith("/api/") or (
                "application/json" in request.headers.get("Accept", "")
                and "text/html" not in request.headers.get("Accept", "")
            ):
                return jsonify({
                    "error": "Authentication required. Sign in or provide your HireWire API token.",
                    "auth_required": True,
                }), 401
            next_target = request.full_path if request.query_string else request.path
            return redirect(url_for("login", next=next_target))
        return view_func(*args, **kwargs)
    return wrapped


@app.context_processor
def inject_user_context():
    """Inject safe user & AI status metadata into Jinja2 templates (never raw API keys)."""
    user = getattr(g, "user", None)
    raw_user = getattr(g, "raw_user", None)
    initials = "HW"
    if user and user.get("full_name"):
        parts = user["full_name"].strip().split()
        initials = "".join([p[0].upper() for p in parts[:2]]) if parts else "HW"

    decrypted = decrypt_api_key(raw_user.get("encrypted_gemini_key"), app.config["SECRET_KEY"]) if raw_user else ""
    has_gemini_key = bool(decrypted)
    masked_gemini_key = mask_api_key(decrypted) if has_gemini_key else None
    masked_api_token = mask_token(raw_user.get("api_token")) if raw_user else None

    return dict(
        current_user=user,
        user_initials=initials,
        has_gemini_key=has_gemini_key,
        masked_gemini_key=masked_gemini_key,
        masked_api_token=masked_api_token,
        is_production=IS_PRODUCTION,
        local_demo_enabled=(not IS_PRODUCTION) and (os.getenv("LOCAL_DEMO_LOGIN", "1") == "1"),
    )


@app.template_filter("format_date")
def format_date(val):
    """Formats datetime object or string to YYYY-MM-DD."""
    if not val:
        return ""
    if hasattr(val, "strftime"):
        return val.strftime("%Y-%m-%d")
    return str(val)[:10]


# ==============================================================================
# Resume Parsing & Manual Profile Composition Helpers
# ==============================================================================

def parse_manual_profile(raw_json):
    """Safely parse and normalize the JSON manual_profile column from resumes."""
    default = {
        "target_role": "",
        "summary": "",
        "manual_skills": [],
        "removed_skills": [],
        "entries": [],
    }
    if not raw_json:
        return default
    try:
        parsed = json.loads(raw_json) if isinstance(raw_json, str) else raw_json
    except Exception:
        return default
    if not isinstance(parsed, dict):
        return default

    clean_manual = []
    seen_m = set()
    for s in parsed.get("manual_skills") or []:
        val = str(s).strip()
        if val and val.lower() not in seen_m:
            clean_manual.append(val)
            seen_m.add(val.lower())

    clean_removed = []
    seen_r = set()
    for s in parsed.get("removed_skills") or []:
        val = str(s).strip()
        if val and val.lower() not in seen_r:
            clean_removed.append(val)
            seen_r.add(val.lower())

    clean_entries = []
    for item in parsed.get("entries") or []:
        if not isinstance(item, dict):
            continue
        title = str(item.get("title") or "").strip()
        if not title:
            continue
        category = str(item.get("category") or "Experience").strip()
        if category not in VALID_ENTRY_CATEGORIES:
            category = "Experience"
        clean_entries.append({
            "id": str(item.get("id") or uuid.uuid4().hex[:10]),
            "category": category,
            "title": title[:140],
            "organization": str(item.get("organization") or "").strip()[:120],
            "period": str(item.get("period") or "").strip()[:60],
            "details": str(item.get("details") or "").strip()[:1200],
        })

    return {
        "target_role": str(parsed.get("target_role") or "").strip()[:140],
        "summary": str(parsed.get("summary") or "").strip()[:1000],
        "manual_skills": clean_manual,
        "removed_skills": clean_removed,
        "entries": clean_entries,
    }


def extract_skills(text):
    """Word-boundary-aware keyword extractor to populate indexed skills."""
    if not text:
        return []
    lower = text.lower()
    vocab = list(KNOWN_TECH_KEYWORDS) + EXTRA_RESUME_KEYWORDS
    detected = []
    seen = set()
    for kw in vocab:
        if kw.lower() in seen:
            continue
        if _keyword_present(kw, lower):
            detected.append(kw)
            seen.add(kw.lower())
    return detected


def get_latest_resume(user_id):
    """Fetch the active user's latest Master Resume including manual_profile."""
    return query_db(
        """
        SELECT id, title, raw_content, parsed_skills, manual_profile, updated_at
        FROM resumes
        WHERE user_id = ?
        ORDER BY updated_at DESC
        LIMIT 1
        """,
        (user_id,),
        one=True,
    )


def ensure_resume_record(user_id):
    """Return existing Master Resume or create an initial blank record for manual editing."""
    resume = get_latest_resume(user_id)
    if resume:
        return resume
    new_id = execute_db(
        """
        INSERT INTO resumes (user_id, title, raw_content, parsed_skills, manual_profile)
        VALUES (?, ?, ?, ?, ?)
        """,
        (user_id, "Master Resume", "", "[]", "{}"),
    )
    return query_db(
        "SELECT id, title, raw_content, parsed_skills, manual_profile, updated_at FROM resumes WHERE id = ?",
        (new_id,),
        one=True,
    )


def compose_effective_resume(resume_row):
    """
    Merge uploaded/raw resume text with structured manual additions (target_role, summary,
    manual_skills, removed_skills, and manual entries) into a unified effective text and
    skill index consumed by AI scoring, Discover Jobs, and the Master Resume view.
    """
    raw_content = (resume_row.get("raw_content") or "").strip() if resume_row else ""
    profile = parse_manual_profile(resume_row.get("manual_profile") if resume_row else None)

    removed_lower = {s.lower() for s in profile["removed_skills"]}

    manual_sections = []
    if profile["target_role"]:
        manual_sections.append(f"TARGET ROLE\n{profile['target_role']}")
    if profile["summary"]:
        manual_sections.append(f"PROFILE SUMMARY\n{profile['summary']}")

    if profile["entries"]:
        entry_lines = ["MANUAL RESUME ENTRIES"]
        for ent in profile["entries"]:
            meta_parts = [p for p in (ent["organization"], ent["period"]) if p]
            meta_str = f" — {' · '.join(meta_parts)}" if meta_parts else ""
            entry_lines.append(f"[{ent['category']}] {ent['title']}{meta_str}")
            if ent["details"]:
                entry_lines.append(ent["details"])
        manual_sections.append("\n".join(entry_lines))

    combined_for_extract = "\n\n".join([p for p in [raw_content] + manual_sections if p])
    auto_skills = extract_skills(combined_for_extract)

    stored_skills = []
    if resume_row and resume_row.get("parsed_skills"):
        try:
            stored_skills = json.loads(resume_row["parsed_skills"])
        except Exception:
            stored_skills = [s.strip() for s in str(resume_row["parsed_skills"]).split(",") if s.strip()]

    effective_skills = []
    seen_skills = set()

    for s in profile["manual_skills"]:
        if s.lower() not in removed_lower and s.lower() not in seen_skills:
            effective_skills.append(s)
            seen_skills.add(s.lower())

    for s in auto_skills:
        if s.lower() not in removed_lower and s.lower() not in seen_skills:
            effective_skills.append(s)
            seen_skills.add(s.lower())

    for s in stored_skills:
        s_clean = str(s).strip()
        if s_clean and s_clean.lower() not in removed_lower and s_clean.lower() not in seen_skills:
            if _keyword_present(s_clean, combined_for_extract.lower()):
                effective_skills.append(s_clean)
                seen_skills.add(s_clean.lower())

    if profile["manual_skills"]:
        manual_sections.insert(
            min(2, len(manual_sections)),
            f"ADDITIONAL SKILLS\n{', '.join(profile['manual_skills'])}",
        )

    effective_text = "\n\n".join([p for p in [raw_content] + manual_sections if p]).strip()

    return {
        "profile": profile,
        "effective_text": effective_text,
        "effective_skills": effective_skills,
        "manual_skills_lower": {s.lower() for s in profile["manual_skills"]},
    }


def save_manual_profile(resume_row, profile):
    """Persist manual_profile JSON and recomputed parsed_skills back to SQLite."""
    candidate_row = dict(resume_row)
    candidate_row["manual_profile"] = json.dumps(profile)
    composed = compose_effective_resume(candidate_row)
    execute_db(
        """
        UPDATE resumes
        SET manual_profile = ?, parsed_skills = ?, updated_at = CURRENT_TIMESTAMP
        WHERE id = ?
        """,
        (json.dumps(composed["profile"]), json.dumps(composed["effective_skills"]), resume_row["id"]),
    )
    return composed


def extract_text_from_file(file_storage):
    """Extracts raw text from an uploaded PDF or plain text file."""
    filename = file_storage.filename.lower()
    file_bytes = file_storage.read()

    if filename.endswith(".pdf"):
        try:
            reader = PdfReader(io.BytesIO(file_bytes))
            extracted_pages = []
            for page in reader.pages:
                t = page.extract_text()
                if t:
                    extracted_pages.append(t)
            text = "\n\n".join(extracted_pages).strip()
            if text:
                return text
        except Exception as pdf_err:
            print(f"[*] PDF reader note: {pdf_err}. Attempting text decoding fallback...")
        return file_bytes.decode("utf-8", errors="ignore").strip()
    elif filename.endswith((".txt", ".md")):
        return file_bytes.decode("utf-8", errors="ignore").strip()
    else:
        raise ValueError("Unsupported file format. Please upload a PDF, TXT, or MD document.")


# ==============================================================================
# Authentication Routes (Sign Up, Log In, Log Out & Local Demo Convenience)
# ==============================================================================

@app.route("/favicon.ico")
def favicon():
    """Serve favicon.ico directly at the root to prevent browser 404 errors."""
    return send_from_directory(app.static_folder, "favicon.ico", mimetype="image/vnd.microsoft.icon")


@app.route("/signup", methods=["GET", "POST"])
def signup():
    """Create a new isolated HireWire user account."""
    if g.user:
        return redirect(url_for("dashboard"))

    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        confirm = request.form.get("confirm_password", "")

        if not name or not email or not password:
            flash("Please complete all required fields.", "error")
            return render_template("auth_signup.html", name=name, email=email), 400
        if "@" not in email or "." not in email.split("@")[-1]:
            flash("Please enter a valid email address.", "error")
            return render_template("auth_signup.html", name=name, email=email), 400
        if len(password) < 8:
            flash("Password must be at least 8 characters long.", "error")
            return render_template("auth_signup.html", name=name, email=email), 400
        if confirm and password != confirm:
            flash("Passwords do not match.", "error")
            return render_template("auth_signup.html", name=name, email=email), 400

        existing = query_db("SELECT id FROM users WHERE LOWER(email) = ?", (email,), one=True)
        if existing:
            flash("An account with that email already exists. Please log in.", "error")
            return render_template("auth_signup.html", name=name, email=email), 409

        pw_hash = generate_password_hash(password)
        token = generate_api_token()
        user_id = execute_db(
            """
            INSERT INTO users (full_name, name, email, password_hash, api_token)
            VALUES (?, ?, ?, ?, ?)
            """,
            (name, name, email, pw_hash, token),
        )
        session.clear()
        session["user_id"] = user_id
        flash("Welcome to HireWire! Upload your Master Resume or explore Discover Jobs to begin.", "success")
        return redirect(url_for("dashboard"))

    return render_template("auth_signup.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    """Log in with email and password."""
    if g.user:
        return redirect(url_for("dashboard"))

    next_url = request.args.get("next", "")

    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        next_url = request.form.get("next", next_url)

        user_row = query_db(
            "SELECT id, full_name, email, password_hash FROM users WHERE LOWER(email) = ? LIMIT 1",
            (email,),
            one=True,
        )
        if not user_row or not user_row.get("password_hash") or not check_password_hash(user_row["password_hash"], password):
            flash("Invalid email or password.", "error")
            return render_template("auth_login.html", email=email, next_url=next_url), 401

        session.clear()
        session["user_id"] = user_row["id"]
        flash(f"Welcome back, {user_row['full_name']}!", "success")
        return redirect(_safe_next_url(next_url))

    return render_template("auth_login.html", next_url=next_url)


@app.route("/logout", methods=["POST", "GET"])
def logout():
    """Clear user session and redirect to login."""
    session.clear()
    flash("You have been signed out.", "info")
    return redirect(url_for("login"))


@app.route("/auth/demo-login", methods=["POST"])
def demo_login():
    """
    Effortless 1-click sign-in into the local seeded demo profile during CS50 / local evaluation.
    Strictly disabled when HIREWIRE_ENV=production.
    """
    if IS_PRODUCTION or os.getenv("LOCAL_DEMO_LOGIN", "1") != "1":
        return jsonify({"error": "Local demo login is disabled in production."}), 403

    demo_user = query_db("SELECT id, full_name FROM users ORDER BY id ASC LIMIT 1", one=True)
    if not demo_user:
        init_db()
        demo_user = query_db("SELECT id, full_name FROM users ORDER BY id ASC LIMIT 1", one=True)

    session.clear()
    session["user_id"] = demo_user["id"]
    flash(f"Signed in as local demo user ({demo_user['full_name']}).", "info")
    return redirect(url_for("dashboard"))


@app.route("/api/auth/login", methods=["POST"])
def api_auth_login():
    """JSON login endpoint used by the Chrome Extension to obtain the user's personal API token."""
    data = request.get_json(silent=True) or {}
    email = str(data.get("email") or "").strip().lower()
    password = str(data.get("password") or "")

    if not email or not password:
        return jsonify({"error": "Email and password are required."}), 400

    user_row = query_db(
        "SELECT id, full_name, name, email, password_hash, api_token FROM users WHERE LOWER(email) = ? LIMIT 1",
        (email,),
        one=True,
    )
    if not user_row or not user_row.get("password_hash") or not check_password_hash(user_row["password_hash"], password):
        return jsonify({"error": "Invalid email or password."}), 401

    token = user_row.get("api_token")
    if not token:
        token = generate_api_token()
        execute_db("UPDATE users SET api_token = ? WHERE id = ?", (token, user_row["id"]))

    return jsonify({
        "status": "success",
        "api_token": token,
        "user": _sanitize_user(user_row),
        "dashboard_url": _get_public_dashboard_url(),
    }), 200


@app.route("/api/auth/signup", methods=["POST"])
def api_auth_signup():
    """JSON registration endpoint for API / Chrome Extension onboarding."""
    data = request.get_json(silent=True) or {}
    name = str(data.get("name") or data.get("full_name") or "").strip()
    email = str(data.get("email") or "").strip().lower()
    password = str(data.get("password") or "")

    if not name or not email or len(password) < 8:
        return jsonify({"error": "Provide name, valid email, and a password of at least 8 characters."}), 400

    if query_db("SELECT id FROM users WHERE LOWER(email) = ?", (email,), one=True):
        return jsonify({"error": "An account with that email already exists."}), 409

    token = generate_api_token()
    user_id = execute_db(
        """
        INSERT INTO users (full_name, name, email, password_hash, api_token)
        VALUES (?, ?, ?, ?, ?)
        """,
        (name, name, email, generate_password_hash(password), token),
    )
    user_row = _fetch_user_raw_by_id(user_id)
    return jsonify({
        "status": "created",
        "api_token": token,
        "user": _sanitize_user(user_row),
        "dashboard_url": _get_public_dashboard_url(),
    }), 201


# ==============================================================================
# Account, BYOK Gemini API Key & Extension Token Routes
# ==============================================================================

@app.route("/api/account/ai-settings", methods=["GET"])
@login_required
def api_account_ai_settings():
    """Return masked BYOK Gemini key status and masked extension token (never raw Gemini key)."""
    decrypted = get_current_user_gemini_key()
    has_key = bool(decrypted)
    return jsonify({
        "has_api_key": has_key,
        "masked_key": mask_api_key(decrypted) if has_key else None,
        "mode": "gemini" if has_key else "heuristic",
        "api_token_masked": mask_token(g.raw_user.get("api_token")),
    }), 200


@app.route("/api/account/ai-key", methods=["POST"])
@login_required
def api_save_ai_key():
    """Encrypt and persist the current user's personal BYOK Gemini API key."""
    data = request.get_json(silent=True) or {}
    raw_key = str(data.get("gemini_api_key") or data.get("api_key") or "").strip()

    if not raw_key or len(raw_key) < 16 or "your_gemini_api_key" in raw_key.lower():
        return jsonify({"error": "Please enter a valid Gemini API key from Google AI Studio."}), 400

    encrypted = encrypt_api_key(raw_key, app.config["SECRET_KEY"])
    execute_db(
        "UPDATE users SET encrypted_gemini_key = ? WHERE id = ?",
        (encrypted, g.user["id"]),
    )
    return jsonify({
        "status": "success",
        "message": "Your personal Gemini API key was encrypted and saved.",
        "has_api_key": True,
        "masked_key": mask_api_key(raw_key),
        "mode": "gemini",
    }), 200


@app.route("/api/account/ai-key/test", methods=["POST"])
@login_required
def api_test_ai_key():
    """
    Fast direct HTTPS REST test for a provided Gemini key or the user's stored BYOK key.
    Guaranteed < 10s with zero retries; never logs or exposes the raw key.
    """
    data = request.get_json(silent=True) or {}
    candidate_key = str(data.get("gemini_api_key") or data.get("api_key") or "").strip()
    key_to_test = candidate_key or get_current_user_gemini_key()
    if not key_to_test:
        return jsonify({
            "status": "error",
            "code": "invalid_key",
            "message": "No Gemini API key provided or saved yet.",
        }), 400

    res = test_gemini_api_key(key_to_test)
    status_code = 200 if res["ok"] else (429 if res.get("code") == "quota_exceeded" else 400)
    return jsonify({
        "status": "ok" if res["ok"] else "error",
        "code": res.get("code", "valid" if res["ok"] else "invalid_key"),
        "message": res["message"],
        "elapsed_ms": res.get("elapsed_ms"),
    }), status_code


@app.route("/api/account/ai-key", methods=["DELETE"])
@app.route("/api/account/ai-key/clear", methods=["POST"])
@login_required
def api_clear_ai_key():
    """Remove the current user's stored BYOK Gemini key and revert cleanly to Heuristic Mode."""
    execute_db(
        "UPDATE users SET encrypted_gemini_key = NULL WHERE id = ?",
        (g.user["id"],),
    )
    return jsonify({
        "status": "success",
        "message": "Gemini API key cleared. Switched to built-in Heuristic Mode.",
        "has_api_key": False,
        "masked_key": None,
        "mode": "heuristic",
    }), 200


@app.route("/api/account/token", methods=["GET"])
@login_required
def api_get_extension_token():
    """Return the authenticated user's personal API token so they can connect the Chrome Extension."""
    token = g.raw_user.get("api_token")
    if not token:
        token = generate_api_token()
        execute_db("UPDATE users SET api_token = ? WHERE id = ?", (token, g.user["id"]))
    return jsonify({
        "status": "success",
        "api_token": token,
        "api_token_masked": mask_token(token),
    }), 200


@app.route("/api/account/token/rotate", methods=["POST"])
@login_required
def api_rotate_extension_token():
    """Regenerate the authenticated user's Chrome Extension API token (invalidating the old one)."""
    new_token = generate_api_token()
    execute_db("UPDATE users SET api_token = ? WHERE id = ?", (new_token, g.user["id"]))
    return jsonify({
        "status": "success",
        "api_token": new_token,
        "api_token_masked": mask_token(new_token),
        "message": "Extension API token regenerated. Paste the new token in your Chrome Extension settings.",
    }), 200


# ==============================================================================
# Web Application Dashboard Routes (Protected & User-Scoped)
# ==============================================================================

@app.route("/")
@login_required
def dashboard():
    """Main Web UI Dashboard: summary metrics, active pipeline, and applications list."""
    user = g.user

    resume = get_latest_resume(user["id"])
    effective_resume = compose_effective_resume(resume)
    parsed_skills = effective_resume["effective_skills"]

    raw_applications = query_db(
        """
        SELECT id, job_title, company_name, job_url, job_description, match_score,
               skills_matched, skills_missing, cover_letter, status, created_at
        FROM applications
        WHERE user_id = ?
        ORDER BY created_at DESC
        """,
        (user["id"],),
    )

    applications = []
    status_counts = Counter()
    total_score = 0

    for item in raw_applications:
        app_dict = dict(item)
        status_counts[app_dict["status"]] += 1
        total_score += app_dict["match_score"]

        try:
            app_dict["parsed_skills_matched"] = json.loads(app_dict["skills_matched"]) if app_dict["skills_matched"] else []
        except Exception:
            app_dict["parsed_skills_matched"] = []

        try:
            app_dict["parsed_skills_missing"] = json.loads(app_dict["skills_missing"]) if app_dict["skills_missing"] else []
        except Exception:
            app_dict["parsed_skills_missing"] = []

        applications.append(app_dict)

    total_apps = len(applications)
    avg_score = round(total_score / total_apps) if total_apps > 0 else 0
    active_count = status_counts["Applied"] + status_counts["Interviewing"]

    stats = {
        "total_applications": total_apps,
        "avg_score": avg_score,
        "active_count": active_count,
        "skills_count": len(parsed_skills),
        "status_counts": dict(status_counts),
    }

    return render_template(
        "dashboard.html",
        user=user,
        resume=resume,
        applications=applications,
        stats=stats,
        active_page="dashboard",
    )


@app.route("/application/<int:app_id>")
@login_required
def application_detail(app_id):
    """View details of a specific job application owned by the authenticated user."""
    user = g.user
    app_data = query_db(
        """
        SELECT id, job_title, company_name, job_url, job_description, match_score,
               skills_matched, skills_missing, cover_letter, status, created_at, updated_at
        FROM applications
        WHERE id = ? AND user_id = ?
        """,
        (app_id, user["id"]),
        one=True,
    )

    if not app_data:
        flash("Application not found.", "error")
        return redirect(url_for("dashboard"))

    app_dict = dict(app_data)
    try:
        app_dict["parsed_skills_matched"] = json.loads(app_dict["skills_matched"]) if app_dict["skills_matched"] else []
    except Exception:
        app_dict["parsed_skills_matched"] = []

    try:
        app_dict["parsed_skills_missing"] = json.loads(app_dict["skills_missing"]) if app_dict["skills_missing"] else []
    except Exception:
        app_dict["parsed_skills_missing"] = []

    return render_template(
        "detail.html",
        app=app_dict,
        user=user,
        active_page="dashboard",
    )


@app.route("/application/<int:app_id>/status", methods=["POST"])
@login_required
def update_application_status(app_id):
    """Quick status update route scoped to the authenticated user."""
    user = g.user
    new_status = request.form.get("status")
    allowed = {"Saved", "Applied", "Interviewing", "Offer", "Rejected"}

    if new_status in allowed:
        execute_db(
            "UPDATE applications SET status = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ? AND user_id = ?",
            (new_status, app_id, user["id"]),
        )
        flash(f"Application status updated to '{new_status}'.", "success")
    else:
        flash("Invalid status specified.", "error")

    ref = request.referrer
    if ref and ("/application/" in ref or "/" in ref):
        return redirect(ref)
    return redirect(url_for("application_detail", app_id=app_id))


@app.route("/application/<int:app_id>/update", methods=["POST"])
@login_required
def update_cover_letter(app_id):
    """Save edits made to a generated cover letter owned by the authenticated user."""
    user = g.user
    new_letter = request.form.get("cover_letter", "").strip()

    if new_letter:
        execute_db(
            "UPDATE applications SET cover_letter = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ? AND user_id = ?",
            (new_letter, app_id, user["id"]),
        )
        flash("Cover letter saved successfully!", "success")
    else:
        flash("Cover letter cannot be empty.", "error")

    return redirect(url_for("application_detail", app_id=app_id))


@app.route("/application/<int:app_id>/delete", methods=["POST"])
@login_required
def delete_application(app_id):
    """Remove an application record owned by the authenticated user."""
    user = g.user
    execute_db(
        "DELETE FROM applications WHERE id = ? AND user_id = ?",
        (app_id, user["id"]),
    )
    flash("Application deleted from your pipeline.", "info")
    return redirect(url_for("dashboard"))


@app.route("/profile/update", methods=["POST"])
@login_required
def update_profile():
    """Update authenticated candidate profile name and email."""
    user = g.user
    new_name = request.form.get("full_name", "").strip()
    new_email = request.form.get("email", "").strip().lower()

    if not new_name:
        flash("Name cannot be empty.", "error")
        return redirect(request.referrer or url_for("dashboard"))

    try:
        if new_email:
            execute_db(
                "UPDATE users SET full_name = ?, name = ?, email = ? WHERE id = ?",
                (new_name, new_name, new_email, user["id"]),
            )
        else:
            execute_db(
                "UPDATE users SET full_name = ?, name = ? WHERE id = ?",
                (new_name, new_name, user["id"]),
            )
        flash("Profile updated successfully!", "success")
    except sqlite3.IntegrityError:
        flash("That email address is already registered to another account.", "error")

    return redirect(request.referrer or url_for("dashboard"))


@app.route("/api/applications/bulk-delete", methods=["POST"])
@login_required
def bulk_delete_applications():
    """Bulk delete job applications owned by the authenticated user."""
    user = g.user
    data = request.get_json(silent=True) or {}
    app_ids = data.get("application_ids") or data.get("ids") or []

    if not app_ids or not isinstance(app_ids, list):
        return jsonify({"error": "Missing or invalid application_ids array"}), 400

    clean_ids = []
    for aid in app_ids:
        try:
            clean_ids.append(int(aid))
        except (ValueError, TypeError):
            continue

    if not clean_ids:
        return jsonify({"error": "No valid application IDs provided"}), 400

    placeholders = ",".join(["?"] * len(clean_ids))
    query = f"DELETE FROM applications WHERE user_id = ? AND id IN ({placeholders})"
    params = [user["id"]] + clean_ids

    db = get_db()
    cur = db.execute(query, params)
    db.commit()
    deleted_count = cur.rowcount
    cur.close()

    flash(f"Successfully removed {deleted_count} application(s).", "info")
    return jsonify({
        "status": "success",
        "message": f"Successfully deleted {deleted_count} application(s).",
        "deleted_count": deleted_count,
    }), 200


@app.route("/resume", methods=["GET", "POST"])
@login_required
def manage_resume():
    """Manage master resume text, manual structured entries, and indexed skills."""
    user = g.user

    if request.method == "POST":
        title = request.form.get("title", "Master Resume").strip() or "Master Resume"
        raw_content = request.form.get("raw_content", "").strip()

        existing = get_latest_resume(user["id"])
        existing_profile = parse_manual_profile(existing.get("manual_profile") if existing else None)

        if not raw_content and not existing_profile["entries"] and not existing_profile["manual_skills"]:
            flash("Resume content cannot be empty unless manual entries or skills are configured.", "error")
            return redirect(url_for("manage_resume"))

        temp_row = {
            "raw_content": raw_content,
            "parsed_skills": "[]",
            "manual_profile": json.dumps(existing_profile),
        }
        composed = compose_effective_resume(temp_row)
        parsed_skills_json = json.dumps(composed["effective_skills"])

        if existing:
            execute_db(
                """
                UPDATE resumes
                SET title = ?, raw_content = ?, parsed_skills = ?, updated_at = CURRENT_TIMESTAMP
                WHERE id = ? AND user_id = ?
                """,
                (title, raw_content, parsed_skills_json, existing["id"], user["id"]),
            )
        else:
            execute_db(
                """
                INSERT INTO resumes (user_id, title, raw_content, parsed_skills, manual_profile)
                VALUES (?, ?, ?, ?, ?)
                """,
                (user["id"], title, raw_content, parsed_skills_json, json.dumps(existing_profile)),
            )

        flash("Master resume updated and skills re-indexed successfully!", "success")
        return redirect(url_for("manage_resume"))

    resume = get_latest_resume(user["id"])
    composed = compose_effective_resume(resume)

    return render_template(
        "resume.html",
        user=user,
        resume=resume,
        skills=composed["effective_skills"],
        manual_profile=composed["profile"],
        manual_skills_lower=composed["manual_skills_lower"],
        entry_categories=VALID_ENTRY_CATEGORIES,
        active_page="resume",
    )


@app.route("/api/resume/skills", methods=["POST"])
@login_required
def api_resume_skills():
    """Add or remove individual skills on the authenticated user's Master Resume."""
    user = g.user
    data = request.get_json(silent=True) or {}
    action = str(data.get("action", "add")).strip().lower()
    raw_skill = str(data.get("skill", "")).strip()

    if not raw_skill:
        return jsonify({"error": "Skill name is required."}), 400

    resume = ensure_resume_record(user["id"])
    profile = parse_manual_profile(resume.get("manual_profile"))

    if action == "add":
        candidates = [s.strip()[:60] for s in re.split(r"[,;\n]+", raw_skill) if s.strip()]
        if not candidates:
            return jsonify({"error": "Enter at least one valid skill name."}), 400
        manual_lower = {s.lower() for s in profile["manual_skills"]}
        for item in candidates:
            profile["removed_skills"] = [r for r in profile["removed_skills"] if r.lower() != item.lower()]
            if item.lower() not in manual_lower:
                profile["manual_skills"].append(item)
                manual_lower.add(item.lower())
    elif action == "remove":
        target_lower = raw_skill.lower()
        profile["manual_skills"] = [s for s in profile["manual_skills"] if s.lower() != target_lower]
        if target_lower not in {r.lower() for r in profile["removed_skills"]}:
            profile["removed_skills"].append(raw_skill)
    else:
        return jsonify({"error": "Invalid action. Use 'add' or 'remove'."}), 400

    composed = save_manual_profile(resume, profile)
    return jsonify({
        "status": "success",
        "skills": composed["effective_skills"],
        "manual_skills": composed["profile"]["manual_skills"],
        "skills_count": len(composed["effective_skills"]),
    }), 200


@app.route("/api/resume/profile", methods=["POST"])
@login_required
def api_resume_profile():
    """Update manual target role and summary on the authenticated user's Master Resume."""
    user = g.user
    data = request.get_json(silent=True) or {}
    target_role = str(data.get("target_role", "")).strip()[:140]
    summary = str(data.get("summary", "")).strip()[:1000]

    resume = ensure_resume_record(user["id"])
    profile = parse_manual_profile(resume.get("manual_profile"))
    profile["target_role"] = target_role
    profile["summary"] = summary

    composed = save_manual_profile(resume, profile)
    return jsonify({
        "status": "success",
        "target_role": composed["profile"]["target_role"],
        "summary": composed["profile"]["summary"],
        "skills": composed["effective_skills"],
        "skills_count": len(composed["effective_skills"]),
    }), 200


@app.route("/api/resume/entries", methods=["POST"])
@login_required
def api_resume_entries():
    """Add or update a structured manual resume entry for the authenticated user."""
    user = g.user
    data = request.get_json(silent=True) or {}
    entry_id = str(data.get("id") or "").strip()
    category = str(data.get("category") or "Experience").strip()
    if category not in VALID_ENTRY_CATEGORIES:
        category = "Experience"
    title = str(data.get("title") or "").strip()[:140]
    organization = str(data.get("organization") or "").strip()[:120]
    period = str(data.get("period") or "").strip()[:60]
    details = str(data.get("details") or "").strip()[:1200]

    if not title:
        return jsonify({"error": "Entry title is required."}), 400

    resume = ensure_resume_record(user["id"])
    profile = parse_manual_profile(resume.get("manual_profile"))

    updated_entry = {
        "id": entry_id or uuid.uuid4().hex[:10],
        "category": category,
        "title": title,
        "organization": organization,
        "period": period,
        "details": details,
    }

    replaced = False
    if entry_id:
        for idx, existing in enumerate(profile["entries"]):
            if existing["id"] == entry_id:
                profile["entries"][idx] = updated_entry
                replaced = True
                break
    if not replaced:
        profile["entries"].insert(0, updated_entry)

    composed = save_manual_profile(resume, profile)
    return jsonify({
        "status": "success",
        "entry": updated_entry,
        "entries": composed["profile"]["entries"],
        "skills": composed["effective_skills"],
        "manual_skills": composed["profile"]["manual_skills"],
        "skills_count": len(composed["effective_skills"]),
    }), 200 if replaced else 201


@app.route("/api/resume/entries/<entry_id>", methods=["DELETE"])
@app.route("/api/resume/entries/<entry_id>/delete", methods=["POST"])
@login_required
def api_delete_resume_entry(entry_id):
    """Remove a structured manual entry from the authenticated user's Master Resume."""
    user = g.user
    resume = get_latest_resume(user["id"])
    if not resume:
        return jsonify({"error": "Master Resume not found"}), 404

    profile = parse_manual_profile(resume.get("manual_profile"))
    before = len(profile["entries"])
    profile["entries"] = [e for e in profile["entries"] if e["id"] != entry_id]
    if len(profile["entries"]) == before:
        return jsonify({"error": "Entry not found"}), 404

    composed = save_manual_profile(resume, profile)
    return jsonify({
        "status": "success",
        "entries": composed["profile"]["entries"],
        "skills": composed["effective_skills"],
        "manual_skills": composed["profile"]["manual_skills"],
        "skills_count": len(composed["effective_skills"]),
    }), 200


@app.route("/discover")
@login_required
def discover_page():
    """Dedicated Discover Jobs page defaulting to Egypt and pre-filled from active Master Resume."""
    user = g.user
    resume = get_latest_resume(user["id"])
    composed = compose_effective_resume(resume)
    parsed_skills = composed["effective_skills"]

    suggestions = suggest_search_profile(
        composed["effective_text"],
        parsed_skills,
        target_role=composed["profile"]["target_role"],
        manual_skills=composed["profile"]["manual_skills"],
    )
    quick_links = build_quick_launch_links(
        suggestions["default_keywords"],
        location="",
        remote_only=False,
        region="egypt",
        work_filter="all",
    )

    apps_count = query_db(
        "SELECT COUNT(*) as total FROM applications WHERE user_id = ?",
        (user["id"],),
        one=True,
    )

    return render_template(
        "discover.html",
        user=user,
        resume=resume,
        parsed_skills=parsed_skills,
        default_keywords=suggestions["default_keywords"],
        suggested_chips=suggestions["suggested_chips"],
        quick_links=quick_links,
        tracked_count=apps_count["total"] if apps_count else 0,
        active_page="discover",
    )


@app.route("/api/discover/search", methods=["GET", "POST"])
@login_required
def api_discover_search():
    """
    Search Egypt-focused & global public job feeds with 12-minute TTL caching,
    optional force_refresh, per-user resume scoring, and per-user tracked status overlay.
    """
    user = g.user
    resume = get_latest_resume(user["id"])
    composed = compose_effective_resume(resume)

    if request.method == "POST":
        payload = request.get_json(silent=True) or {}
    else:
        payload = request.args

    keywords = str(payload.get("keywords", "")).strip()
    region = str(payload.get("region", "egypt")).strip().lower()
    work_filter = str(payload.get("work_filter", "all")).strip().lower()
    location = str(payload.get("location", "")).strip()
    remote_raw = payload.get("remote_only", False)
    remote_only = remote_raw in (True, "true", "True", "1", 1, "on")
    fallback_raw = payload.get("fallback", False)
    force_fallback = fallback_raw in (True, "true", "True", "1", 1)
    refresh_raw = payload.get("force_refresh", False)
    force_refresh = refresh_raw in (True, "true", "True", "1", 1)

    try:
        limit = int(payload.get("limit", 12))
    except (TypeError, ValueError):
        limit = 12

    tracked_apps = query_db(
        "SELECT id, job_title, company_name, job_url FROM applications WHERE user_id = ?",
        (user["id"],),
    )

    result = discover_jobs(
        resume_text=composed["effective_text"],
        parsed_skills=composed["effective_skills"],
        keywords=keywords,
        location=location,
        remote_only=remote_only,
        limit=limit,
        tracked_applications=tracked_apps,
        force_fallback=force_fallback,
        region=region,
        work_filter=work_filter,
        target_role=composed["profile"]["target_role"],
        force_refresh=force_refresh,
    )
    return jsonify(result), 200


@app.route("/api/discover/track", methods=["POST"])
@login_required
def api_discover_track():
    """
    Save a discovered job directly into the authenticated user's SQLite Applications tracker.
    Prevents duplicates per user and runs BYOK Gemini or deterministic heuristic scoring.
    """
    user = g.user
    data = request.get_json(silent=True) or {}
    job_title = str(data.get("job_title", "")).strip()
    company_name = str(data.get("company_name", "")).strip()
    job_url = str(data.get("job_url", "")).strip()
    job_description = str(data.get("job_description", "")).strip()

    if not job_title or not company_name:
        return jsonify({"error": "Both 'job_title' and 'company_name' are required to track a job."}), 400

    if not job_description:
        job_description = f"{job_title} at {company_name}."

    existing = None
    if job_url:
        existing = query_db(
            "SELECT id, match_score, status FROM applications WHERE user_id = ? AND LOWER(RTRIM(job_url, '/')) = LOWER(RTRIM(?, '/')) LIMIT 1",
            (user["id"], job_url),
            one=True,
        )
    if not existing:
        existing = query_db(
            "SELECT id, match_score, status FROM applications WHERE user_id = ? AND LOWER(TRIM(job_title)) = LOWER(?) AND LOWER(TRIM(company_name)) = LOWER(?) LIMIT 1",
            (user["id"], job_title, company_name),
            one=True,
        )

    if existing:
        return jsonify({
            "status": "already_tracked",
            "message": "This job is already in your Applications tracker.",
            "application_id": existing["id"],
            "match_score": existing["match_score"],
            "application_url": url_for("application_detail", app_id=existing["id"]),
        }), 200

    resume = get_latest_resume(user["id"])
    composed = compose_effective_resume(resume)

    analysis = analyze_job_and_generate_cover_letter(
        resume_text=composed["effective_text"],
        job_title=job_title,
        company_name=company_name,
        job_description=job_description,
        parsed_skills=composed["effective_skills"],
        api_key=get_current_user_gemini_key(),
    )

    app_id = execute_db(
        """
        INSERT INTO applications (
            user_id, job_title, company_name, job_url,
            job_description, match_score, skills_matched,
            skills_missing, cover_letter, status
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            user["id"],
            job_title,
            company_name,
            job_url,
            job_description,
            analysis["match_score"],
            json.dumps(analysis["skills_matched"]),
            json.dumps(analysis["skills_missing"]),
            analysis["cover_letter"],
            "Saved",
        ),
    )

    return jsonify({
        "status": "created",
        "message": f"Saved '{job_title}' at {company_name} to your Applications tracker.",
        "application_id": app_id,
        "match_score": analysis["match_score"],
        "application_url": url_for("application_detail", app_id=app_id),
    }), 201


@app.route("/api/resume/upload", methods=["POST"])
@app.route("/resume/upload", methods=["POST"])
@login_required
def upload_resume():
    """Accept PDF/TXT/MD resume upload, preserve manual additions, merge skills, and save."""
    user = g.user
    file = request.files.get("file") or request.files.get("resume")
    if not file or not file.filename:
        if "text/html" in request.headers.get("Accept", ""):
            flash("No file was selected for upload.", "error")
            return redirect(url_for("manage_resume"))
        return jsonify({"error": "No file uploaded. Please select a PDF, TXT, or MD file."}), 400

    try:
        raw_text = extract_text_from_file(file)
        if not raw_text or len(raw_text.strip()) < 20:
            raise ValueError("Extracted text is empty or could not be parsed. Please check the document.")

        existing = get_latest_resume(user["id"])
        existing_profile = parse_manual_profile(existing.get("manual_profile") if existing else None)
        composed = compose_effective_resume({
            "raw_content": raw_text,
            "parsed_skills": "[]",
            "manual_profile": json.dumps(existing_profile),
        })
        skills = composed["effective_skills"]
        title = os.path.splitext(file.filename)[0].replace("_", " ").replace("-", " ").title()

        if existing:
            execute_db(
                """
                UPDATE resumes
                SET title = ?, raw_content = ?, parsed_skills = ?, updated_at = CURRENT_TIMESTAMP
                WHERE id = ? AND user_id = ?
                """,
                (title, raw_text, json.dumps(skills), existing["id"], user["id"]),
            )
            resume_id = existing["id"]
        else:
            resume_id = execute_db(
                """
                INSERT INTO resumes (user_id, title, raw_content, parsed_skills, manual_profile)
                VALUES (?, ?, ?, ?, ?)
                """,
                (user["id"], title, raw_text, json.dumps(skills), json.dumps(existing_profile)),
            )

        if "text/html" in request.headers.get("Accept", "") and request.headers.get("X-Requested-With") != "XMLHttpRequest":
            flash(f"Resume '{file.filename}' successfully uploaded and indexed! ({len(skills)} skills detected)", "success")
            return redirect(url_for("manage_resume"))

        return jsonify({
            "status": "success",
            "message": "Resume parsed and saved successfully",
            "resume_id": resume_id,
            "title": title,
            "skills_count": len(skills),
            "skills_sample": skills[:8],
        }), 200

    except Exception as e:
        print(f"[!] Resume upload error: {e}")
        if "text/html" in request.headers.get("Accept", "") and request.headers.get("X-Requested-With") != "XMLHttpRequest":
            flash(f"Upload failed: {str(e)}", "error")
            return redirect(url_for("manage_resume"))
        return jsonify({"error": str(e)}), 400


# ==============================================================================
# REST API Endpoints (Chrome Extension Bridge)
# ==============================================================================

@app.route("/api/health", methods=["GET"])
def health():
    """Public healthcheck for monitoring, Vercel proxy verification, and Chrome Extension."""
    return jsonify({
        "status": "healthy",
        "service": "hirewire-api",
        "environment": "production" if IS_PRODUCTION else "development",
    }), 200


@app.route("/api/status", methods=["GET"])
def api_status():
    """
    Diagnostic endpoint for the Chrome Extension.
    Reports server health publicly; includes user, resume, BYOK mode, and metrics when authenticated.
    """
    try:
        dashboard_url = _get_public_dashboard_url()
        user = g.user
        if not user:
            return jsonify({
                "status": "online",
                "version": "1.0.0",
                "authenticated": False,
                "database_connected": True,
                "dashboard_url": dashboard_url,
                "message": "Sign in or configure your API token in the extension settings.",
            }), 200

        resume = get_latest_resume(user["id"])
        composed = compose_effective_resume(resume)
        parsed_skills = composed["effective_skills"]

        apps_count = query_db(
            "SELECT COUNT(*) as total FROM applications WHERE user_id = ?",
            (user["id"],),
            one=True,
        )

        has_key = bool(get_current_user_gemini_key())

        return jsonify({
            "status": "online",
            "version": "1.0.0",
            "authenticated": True,
            "database_connected": True,
            "dashboard_url": dashboard_url,
            "ai_mode": "gemini" if has_key else "heuristic",
            "has_api_key": has_key,
            "active_user": {
                "id": user["id"],
                "full_name": user["full_name"],
                "email": user["email"],
            },
            "resume_status": {
                "configured": bool(resume and composed["effective_text"].strip()),
                "resume_title": resume["title"] if resume else None,
                "skills_count": len(parsed_skills),
                "skills_sample": parsed_skills[:8] if parsed_skills else [],
            },
            "metrics": {
                "total_applications": apps_count["total"] if apps_count else 0,
            },
        }), 200

    except Exception as e:
        return jsonify({
            "status": "error",
            "database_connected": False,
            "error_details": str(e),
        }), 500


@app.route("/api/analyze", methods=["POST"])
@login_required
def analyze_job():
    """
    Core AI/Heuristic Analysis Endpoint called by the Chrome Extension:
    Strictly scoped to the authenticated user and their optional personal BYOK Gemini key.
    """
    data = request.get_json(silent=True)
    if not data:
        return jsonify({"error": "Invalid request: Missing JSON body"}), 400

    job_title = str(data.get("job_title", "")).strip()
    company_name = str(data.get("company_name", "")).strip() or "Hiring Team"
    job_description = str(data.get("job_description", "")).strip()
    job_url = str(data.get("job_url", "")).strip()

    if not job_title or not job_description:
        return jsonify({
            "error": "Both 'job_title' and 'job_description' are required for analysis."
        }), 400

    try:
        user = g.user
        resume = get_latest_resume(user["id"])
        composed = compose_effective_resume(resume)
        if not resume or not composed["effective_text"].strip():
            return jsonify({
                "error": "No master resume found. Upload or add your Master Resume first."
            }), 400

        analysis = analyze_job_and_generate_cover_letter(
            resume_text=composed["effective_text"],
            job_title=job_title,
            company_name=company_name,
            job_description=job_description,
            parsed_skills=composed["effective_skills"],
            api_key=get_current_user_gemini_key(),
        )

        app_id = execute_db(
            """
            INSERT INTO applications (
                user_id, job_title, company_name, job_url,
                job_description, match_score, skills_matched,
                skills_missing, cover_letter, status
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                user["id"],
                job_title,
                company_name,
                job_url,
                job_description,
                analysis["match_score"],
                json.dumps(analysis["skills_matched"]),
                json.dumps(analysis["skills_missing"]),
                analysis["cover_letter"],
                "Saved",
            ),
        )

        return jsonify({
            "status": "success",
            "application_id": app_id,
            "job_title": job_title,
            "company_name": company_name,
            "match_score": analysis["match_score"],
            "skills_matched": analysis["skills_matched"],
            "skills_missing": analysis["skills_missing"],
            "key_strengths": analysis.get("key_strengths", []),
            "cover_letter": analysis["cover_letter"],
            "is_mock": analysis.get("is_mock", False),
            "ai_mode": "heuristic" if analysis.get("is_mock", False) else "gemini",
            "api_notice": analysis.get("api_notice"),
            "dashboard_url": _get_public_dashboard_url(),
        }), 201

    except Exception as e:
        print(f"[!] Analysis pipeline failed: {e}")
        return jsonify({
            "error": "Failed to analyze job posting",
            "details": str(e),
        }), 500


@app.route("/api/applications", methods=["GET"])
@login_required
def list_applications():
    """Retrieve all saved applications owned by the authenticated user as JSON."""
    try:
        user = g.user
        apps = query_db(
            """
            SELECT id, job_title, company_name, job_url, match_score,
                   skills_matched, skills_missing, status, created_at
            FROM applications
            WHERE user_id = ?
            ORDER BY created_at DESC
            """,
            (user["id"],),
        )

        for item in apps:
            try:
                item["skills_matched"] = json.loads(item["skills_matched"]) if item["skills_matched"] else []
            except Exception:
                item["skills_matched"] = []
            try:
                item["skills_missing"] = json.loads(item["skills_missing"]) if item["skills_missing"] else []
            except Exception:
                item["skills_missing"] = []

        return jsonify(apps), 200

    except Exception as e:
        return jsonify({"error": str(e)}), 500


# ==============================================================================
# Global Error Handlers
# ==============================================================================

@app.errorhandler(404)
def not_found(error):
    if request.path.startswith("/api/"):
        return jsonify({"error": "Endpoint not found", "path": request.path}), 404
    return redirect(url_for("dashboard") if g.user else url_for("login"))


@app.errorhandler(500)
def server_error(error):
    return jsonify({"error": "Internal server error", "details": str(error)}), 500


if __name__ == "__main__":
    port = int(os.getenv("PORT", 5000))
    debug_flag = not IS_PRODUCTION
    print(f"[*] Starting HireWire Web Server on http://127.0.0.1:{port} (prod={IS_PRODUCTION})")
    app.run(host="127.0.0.1", port=port, debug=debug_flag)
