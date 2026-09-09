"""
Main Flask application entry point for AI Job Hunter & Cover Letter Generator.
CS50x Final Project
"""

import io
import json
import os
import re
from collections import Counter
from flask import Flask, flash, g, jsonify, redirect, render_template, request, url_for
from flask_cors import CORS
from dotenv import load_dotenv
from PyPDF2 import PdfReader

from database import close_db, execute_db, get_db, init_db, query_db
from services.ai_service import analyze_job_and_generate_cover_letter

# Load environment variables
load_dotenv()

app = Flask(__name__)
app.config["SECRET_KEY"] = os.getenv("SECRET_KEY", "super-secret-key-cs50-2026")

# Enable Cross-Origin Resource Sharing (CORS) for Chrome Extension API requests
CORS(app, resources={r"/api/*": {"origins": "*"}})

# Register database context teardown
app.teardown_appcontext(close_db)


@app.before_request
def ensure_db_and_user():
    """Ensure database exists on the first request and attach current user to request context."""
    base_dir = os.path.dirname(os.path.abspath(__file__))
    db_file = os.path.join(base_dir, os.getenv("DATABASE_PATH", "jobhunter.db"))
    if not os.path.exists(db_file):
        print(f"[*] Database file missing. Auto-initializing at {db_file}...")
        init_db()
    g.user = get_current_user()


@app.context_processor
def inject_user_context():
    """Injects current_user and user_initials into all Jinja2 templates."""
    user = getattr(g, "user", None) or get_current_user()
    initials = "HW"
    if user and user.get("full_name"):
        parts = user["full_name"].strip().split()
        initials = "".join([p[0].upper() for p in parts[:2]]) if parts else "HW"
    return dict(current_user=user, user_initials=initials)


@app.template_filter("format_date")
def format_date(val):
    """Formats datetime object or string to YYYY-MM-DD."""
    if not val:
        return ""
    if hasattr(val, "strftime"):
        return val.strftime("%Y-%m-%d")
    return str(val)[:10]


def get_current_user():
    """Helper to retrieve the primary user."""
    return query_db("SELECT id, full_name, email, created_at FROM users LIMIT 1", one=True)


# ==============================================================================
# Web Application Dashboard Routes
# ==============================================================================

@app.route("/")
def dashboard():
    """
    Main Web UI Dashboard:
    Renders summary metrics, active pipeline, and applications list.
    """
    user = get_current_user()
    if not user:
        init_db()
        user = get_current_user()

    # Retrieve stored resume
    resume = query_db(
        "SELECT id, title, raw_content, parsed_skills, updated_at FROM resumes WHERE user_id = ? ORDER BY updated_at DESC LIMIT 1",
        (user["id"],),
        one=True
    )

    parsed_skills = []
    if resume and resume.get("parsed_skills"):
        try:
            parsed_skills = json.loads(resume["parsed_skills"])
        except Exception:
            parsed_skills = [s.strip() for s in resume["parsed_skills"].split(",") if s.strip()]

    # Retrieve applications
    raw_applications = query_db(
        """
        SELECT id, job_title, company_name, job_url, job_description, match_score,
               skills_matched, skills_missing, cover_letter, status, created_at
        FROM applications
        WHERE user_id = ?
        ORDER BY created_at DESC
        """,
        (user["id"],)
    )

    applications = []
    status_counts = Counter()
    total_score = 0

    for item in raw_applications:
        app_dict = dict(item)
        status_counts[app_dict["status"]] += 1
        total_score += app_dict["match_score"]

        # Parse JSON fields for template rendering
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
        "status_counts": dict(status_counts)
    }

    return render_template(
        "dashboard.html",
        user=user,
        resume=resume,
        applications=applications,
        stats=stats,
        active_page="dashboard"
    )


@app.route("/application/<int:app_id>")
def application_detail(app_id):
    """View details of a specific job application, match diagnostics, and cover letter."""
    user = get_current_user()
    app_data = query_db(
        """
        SELECT id, job_title, company_name, job_url, job_description, match_score,
               skills_matched, skills_missing, cover_letter, status, created_at, updated_at
        FROM applications
        WHERE id = ? AND user_id = ?
        """,
        (app_id, user["id"]),
        one=True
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
        active_page="dashboard"
    )


@app.route("/application/<int:app_id>/status", methods=["POST"])
def update_application_status(app_id):
    """Quick status update route."""
    user = get_current_user()
    new_status = request.form.get("status")
    allowed = {"Saved", "Applied", "Interviewing", "Offer", "Rejected"}

    if new_status in allowed:
        execute_db(
            "UPDATE applications SET status = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ? AND user_id = ?",
            (new_status, app_id, user["id"])
        )
        flash(f"Application status updated to '{new_status}'.", "success")
    else:
        flash("Invalid status specified.", "error")

    # Redirect back to referring page or application detail
    ref = request.referrer
    if ref and ("/application/" in ref or "/" in ref):
        return redirect(ref)
    return redirect(url_for("application_detail", app_id=app_id))


@app.route("/application/<int:app_id>/update", methods=["POST"])
def update_cover_letter(app_id):
    """Save edits made to a generated cover letter."""
    user = get_current_user()
    new_letter = request.form.get("cover_letter", "").strip()

    if new_letter:
        execute_db(
            "UPDATE applications SET cover_letter = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ? AND user_id = ?",
            (new_letter, app_id, user["id"])
        )
        flash("Cover letter saved successfully!", "success")
    else:
        flash("Cover letter cannot be empty.", "error")

    return redirect(url_for("application_detail", app_id=app_id))


@app.route("/application/<int:app_id>/delete", methods=["POST"])
def delete_application(app_id):
    """Remove an application record."""
    user = get_current_user()
    execute_db(
        "DELETE FROM applications WHERE id = ? AND user_id = ?",
        (app_id, user["id"])
    )
    flash("Application deleted from your pipeline.", "info")
    return redirect(url_for("dashboard"))


@app.route("/profile/update", methods=["POST"])
def update_profile():
    """Update candidate profile name and details."""
    user = get_current_user()
    new_name = request.form.get("full_name", "").strip()
    new_email = request.form.get("email", "").strip()

    if not new_name:
        flash("Name cannot be empty.", "error")
        return redirect(request.referrer or url_for("dashboard"))

    if new_email:
        execute_db(
            "UPDATE users SET full_name = ?, email = ? WHERE id = ?",
            (new_name, new_email, user["id"])
        )
    else:
        execute_db(
            "UPDATE users SET full_name = ? WHERE id = ?",
            (new_name, user["id"])
        )

    flash("Profile name updated successfully!", "success")
    return redirect(request.referrer or url_for("dashboard"))


@app.route("/api/applications/bulk-delete", methods=["POST"])
def bulk_delete_applications():
    """Bulk delete job applications by list of IDs."""
    user = get_current_user()
    if not user:
        return jsonify({"error": "Unauthorized"}), 401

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
        "deleted_count": deleted_count
    }), 200


@app.route("/resume", methods=["GET", "POST"])
def manage_resume():
    """Manage master resume text and extracted skills."""
    user = get_current_user()

    if request.method == "POST":
        title = request.form.get("title", "Master Resume").strip()
        raw_content = request.form.get("raw_content", "").strip()

        if not raw_content:
            flash("Resume content cannot be empty.", "error")
            return redirect(url_for("manage_resume"))

        # Simple skill extractor from text for indexed tags
        known_keywords = [
            "Python", "JavaScript", "TypeScript", "SQL", "HTML5", "CSS3", "Flask",
            "Django", "FastAPI", "React", "Node.js", "Express", "Tailwind CSS",
            "Bootstrap", "SQLite", "PostgreSQL", "Redis", "Git", "Docker",
            "Kubernetes", "AWS", "GCP", "CI/CD", "RESTful API Design", "Responsive Design"
        ]
        detected = [k for k in known_keywords if k.lower() in raw_content.lower()]
        parsed_skills_json = json.dumps(detected)

        # Check if existing resume exists
        existing = query_db("SELECT id FROM resumes WHERE user_id = ? LIMIT 1", (user["id"],), one=True)
        if existing:
            execute_db(
                """
                UPDATE resumes
                SET title = ?, raw_content = ?, parsed_skills = ?, updated_at = CURRENT_TIMESTAMP
                WHERE id = ?
                """,
                (title, raw_content, parsed_skills_json, existing["id"])
            )
        else:
            execute_db(
                """
                INSERT INTO resumes (user_id, title, raw_content, parsed_skills)
                VALUES (?, ?, ?, ?)
                """,
                (user["id"], title, raw_content, parsed_skills_json)
            )

        flash("Master resume updated and skills re-indexed successfully!", "success")
        return redirect(url_for("manage_resume"))

    resume = query_db(
        "SELECT id, title, raw_content, parsed_skills, updated_at FROM resumes WHERE user_id = ? ORDER BY updated_at DESC LIMIT 1",
        (user["id"],),
        one=True
    )

    skills = []
    if resume and resume.get("parsed_skills"):
        try:
            skills = json.loads(resume["parsed_skills"])
        except Exception:
            skills = []

    return render_template(
        "resume.html",
        user=user,
        resume=resume,
        skills=skills,
        active_page="resume"
    )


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
        raise ValueError("Unsupported file format. Please upload a PDF or TXT document.")


def extract_skills(text):
    """Simple keyword matching extractor to populate indexed skills."""
    known_keywords = [
        "Python", "JavaScript", "TypeScript", "SQL", "HTML5", "CSS3", "Flask",
        "Django", "FastAPI", "React", "Vue", "Angular", "Node.js", "Express",
        "Tailwind CSS", "Bootstrap", "SQLite", "PostgreSQL", "MySQL", "Redis",
        "Git", "Docker", "Kubernetes", "AWS", "GCP", "Azure", "CI/CD",
        "RESTful API Design", "REST APIs", "GraphQL", "Machine Learning", "Microservices",
        "Responsive Design", "Data Structures", "Algorithms"
    ]
    return [k for k in known_keywords if k.lower() in text.lower()]


@app.route("/api/resume/upload", methods=["POST"])
@app.route("/resume/upload", methods=["POST"])
def upload_resume():
    """
    Accepts PDF or TXT resume upload via multipart/form-data.
    Parses document text, extracts skills, and saves to database.
    """
    user = get_current_user()
    if not user:
        return jsonify({"error": "No user profile found"}), 500

    file = request.files.get("file") or request.files.get("resume")
    if not file or not file.filename:
        if "text/html" in request.headers.get("Accept", ""):
            flash("No file was selected for upload.", "error")
            return redirect(url_for("manage_resume"))
        return jsonify({"error": "No file uploaded. Please select a PDF or TXT file."}), 400

    try:
        raw_text = extract_text_from_file(file)
        if not raw_text or len(raw_text.strip()) < 20:
            raise ValueError("Extracted text is empty or could not be parsed. Please check the document.")

        skills = extract_skills(raw_text)
        title = os.path.splitext(file.filename)[0].replace("_", " ").replace("-", " ").title()

        existing = query_db("SELECT id FROM resumes WHERE user_id = ? LIMIT 1", (user["id"],), one=True)
        if existing:
            execute_db(
                """
                UPDATE resumes
                SET title = ?, raw_content = ?, parsed_skills = ?, updated_at = CURRENT_TIMESTAMP
                WHERE id = ?
                """,
                (title, raw_text, json.dumps(skills), existing["id"])
            )
            resume_id = existing["id"]
        else:
            resume_id = execute_db(
                """
                INSERT INTO resumes (user_id, title, raw_content, parsed_skills)
                VALUES (?, ?, ?, ?)
                """,
                (user["id"], title, raw_text, json.dumps(skills))
            )

        # Web form submission redirection
        if "text/html" in request.headers.get("Accept", "") and request.headers.get("X-Requested-With") != "XMLHttpRequest":
            flash(f"Resume '{file.filename}' successfully uploaded and indexed! ({len(skills)} skills detected)", "success")
            return redirect(url_for("manage_resume"))

        return jsonify({
            "status": "success",
            "message": "Resume parsed and saved successfully",
            "resume_id": resume_id,
            "title": title,
            "skills_count": len(skills),
            "skills_sample": skills[:8]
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
    """Simple ping-pong healthcheck for the Chrome Extension."""
    return jsonify({
        "status": "healthy",
        "service": "job-hunter-api"
    }), 200


@app.route("/api/status", methods=["GET"])
def api_status():
    """
    Comprehensive diagnostic endpoint.
    Checks database connection, retrieves current user, and checks for stored resume.
    """
    try:
        user = get_current_user()
        if not user:
            return jsonify({
                "status": "warning",
                "message": "Database connected, but no user profile found.",
                "database_connected": True,
                "resume_configured": False
            }), 200

        resume = query_db(
            "SELECT id, title, updated_at, parsed_skills FROM resumes WHERE user_id = ? ORDER BY updated_at DESC LIMIT 1",
            (user["id"],),
            one=True
        )

        parsed_skills = []
        if resume and resume.get("parsed_skills"):
            try:
                parsed_skills = json.loads(resume["parsed_skills"])
            except Exception:
                parsed_skills = [s.strip() for s in resume["parsed_skills"].split(",") if s.strip()]

        apps_count = query_db(
            "SELECT COUNT(*) as total FROM applications WHERE user_id = ?",
            (user["id"],),
            one=True
        )

        return jsonify({
            "status": "online",
            "version": "1.0.0",
            "database_connected": True,
            "active_user": {
                "id": user["id"],
                "full_name": user["full_name"],
                "email": user["email"]
            },
            "resume_status": {
                "configured": bool(resume),
                "resume_title": resume["title"] if resume else None,
                "skills_count": len(parsed_skills),
                "skills_sample": parsed_skills[:8] if parsed_skills else []
            },
            "metrics": {
                "total_applications": apps_count["total"] if apps_count else 0
            }
        }), 200

    except Exception as e:
        return jsonify({
            "status": "error",
            "database_connected": False,
            "error_details": str(e)
        }), 500


@app.route("/api/analyze", methods=["POST"])
def analyze_job():
    """
    Core AI Endpoint called by the Chrome Extension:
    1. Receives scraped payload: job_title, company_name, job_description, job_url.
    2. Fetches active user's master resume.
    3. Runs AI match analysis & cover letter generation.
    4. Automatically records the application into SQLite.
    5. Returns structured JSON to the extension popup.
    """
    data = request.get_json()
    if not data:
        return jsonify({"error": "Invalid request: Missing JSON body"}), 400

    job_title = data.get("job_title", "").strip()
    company_name = data.get("company_name", "").strip() or "Hiring Team"
    job_description = data.get("job_description", "").strip()
    job_url = data.get("job_url", "").strip()

    if not job_title or not job_description:
        return jsonify({
            "error": "Both 'job_title' and 'job_description' are required for analysis."
        }), 400

    try:
        user = get_current_user()
        if not user:
            return jsonify({"error": "No active user found. Please initialize the database."}), 500

        resume = query_db(
            "SELECT id, raw_content, parsed_skills FROM resumes WHERE user_id = ? ORDER BY updated_at DESC LIMIT 1",
            (user["id"],),
            one=True
        )
        if not resume or not resume["raw_content"].strip():
            return jsonify({
                "error": "No master resume found. Please configure your resume in the dashboard first."
            }), 400

        # Call AI Service
        analysis = analyze_job_and_generate_cover_letter(
            resume_text=resume["raw_content"],
            job_title=job_title,
            company_name=company_name,
            job_description=job_description
        )

        # Save to Database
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
                "Saved"
            )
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
            "api_notice": analysis.get("api_notice")
        }), 201

    except Exception as e:
        print(f"[!] Analysis pipeline failed: {e}")
        return jsonify({
            "error": "Failed to analyze job posting",
            "details": str(e)
        }), 500


@app.route("/api/applications", methods=["GET"])
def list_applications():
    """Retrieve all saved applications as JSON."""
    try:
        user = get_current_user()
        if not user:
            return jsonify([]), 200

        apps = query_db(
            """
            SELECT id, job_title, company_name, job_url, match_score,
                   skills_matched, skills_missing, status, created_at
            FROM applications
            WHERE user_id = ?
            ORDER BY created_at DESC
            """,
            (user["id"],)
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
    return render_template("layout.html"), 404


@app.errorhandler(500)
def server_error(error):
    return jsonify({"error": "Internal server error", "details": str(error)}), 500


if __name__ == "__main__":
    port = int(os.getenv("PORT", 5000))
    print(f"[*] Starting HireWire Web Server on http://127.0.0.1:{port}")
    app.run(host="127.0.0.1", port=port, debug=True)
