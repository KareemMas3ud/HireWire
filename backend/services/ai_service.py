"""
AI Service layer for Job Analysis, Cover Letter Generation, and BYOK Key Verification.
Uses direct HTTPS REST calls to Google Gemini (no blocking gRPC transport, zero retries,
strict connect/read timeouts) so single-worker deployments like PythonAnywhere Free Tier
never hang, with seamless fallback to deterministic Heuristic Mode.
"""

import json
import os
import re
import time
from typing import Any, Dict, Optional

import requests
from requests.adapters import HTTPAdapter

GEMINI_API_BASE = "https://generativelanguage.googleapis.com/v1beta"
DEFAULT_GEMINI_MODEL = "gemini-3.5-flash-lite"
KEY_TEST_TIMEOUT = (4, 6)       # Strict 4s connect, 6s read (< 8s typical, never hangs)
GENERATE_TIMEOUT = (4, 12)      # Strict 4s connect, 12s read for full cover letter generation


def _no_retry_session() -> requests.Session:
    """Create a requests.Session with max_retries=0 so proxy/network errors fail fast."""
    sess = requests.Session()
    adapter = HTTPAdapter(max_retries=0)
    sess.mount("https://", adapter)
    sess.mount("http://", adapter)
    return sess


def clean_json_response(raw_text: str) -> str:
    """
    Cleans markdown code fences and extraneous whitespace from LLM response.
    Ensures strict JSON parseability.
    """
    cleaned = (raw_text or "").strip()
    if cleaned.startswith("```"):
        pattern = r"^```(?:json)?\s*([\s\S]*?)\s*```$"
        match = re.search(pattern, cleaned, re.IGNORECASE)
        if match:
            cleaned = match.group(1).strip()
    return cleaned


def _validate_key_shape(clean_key: str) -> Optional[Dict[str, Any]]:
    """Fast local key-shape check before hitting Google's API."""
    if not clean_key or "your_gemini_api_key" in clean_key.lower():
        return {
            "ok": False,
            "code": "invalid_key",
            "message": "Enter a valid Gemini API key from Google AI Studio.",
        }
    if any(ch.isspace() for ch in clean_key) or len(clean_key) < 16:
        return {
            "ok": False,
            "code": "invalid_key",
            "message": "API key looks incomplete or contains spaces. Copy the full key from Google AI Studio.",
        }
    # Catch obvious non-Google provider keys (e.g. OpenAI sk-..., Anthropic sk-ant-...)
    if clean_key.startswith(("sk-", "ghp_", "gho_", "xoxb-", "hw_")):
        return {
            "ok": False,
            "code": "unsupported_key_format",
            "message": "That looks like a non-Google key. Paste a Google AI Studio Gemini key (AIza... or AQ....).",
        }
    return None


def test_gemini_api_key(api_key: str) -> Dict[str, Any]:
    """
    Validate a user-supplied BYOK Gemini API key via a lightweight direct HTTPS REST call
    (GET /v1beta/models?pageSize=5) with strict timeout=(4, 6) and zero retries.
    Supports both standard AIza... and newer AQ.... Google AI Studio keys.
    Never logs, echoes, or persists the raw API key.
    """
    t0 = time.perf_counter()
    clean_key = (api_key or "").strip()

    shape_err = _validate_key_shape(clean_key)
    if shape_err:
        shape_err["elapsed_ms"] = int((time.perf_counter() - t0) * 1000)
        return shape_err

    sess = _no_retry_session()
    try:
        resp = sess.get(
            f"{GEMINI_API_BASE}/models",
            params={"pageSize": 5},
            headers={
                "x-goog-api-key": clean_key,
                "Accept": "application/json",
            },
            timeout=KEY_TEST_TIMEOUT,
        )
        elapsed_ms = int((time.perf_counter() - t0) * 1000)

        if resp.status_code == 200:
            return {
                "ok": True,
                "code": "valid",
                "http_status": 200,
                "elapsed_ms": elapsed_ms,
                "message": f"Gemini API key verified ({elapsed_ms} ms). Ready for AI match analysis.",
            }

        err_reason = ""
        err_msg = ""
        try:
            err_obj = (resp.json() or {}).get("error") or {}
            err_msg = str(err_obj.get("message") or "")
            for det in (err_obj.get("details") or []):
                if isinstance(det, dict) and det.get("reason"):
                    err_reason = str(det["reason"])
                    break
        except Exception:
            pass

        if resp.status_code == 429 or "quota" in err_msg.lower() or "RESOURCE_EXHAUSTED" in err_reason:
            return {
                "ok": False,
                "code": "quota_exceeded",
                "http_status": 429,
                "elapsed_ms": elapsed_ms,
                "message": "Key recognized, but Gemini API rate limit or quota was exceeded.",
            }

        if resp.status_code in (400, 401, 403):
            if "API_KEY_INVALID" in err_reason or "not valid" in err_msg.lower():
                return {
                    "ok": False,
                    "code": "invalid_key",
                    "http_status": resp.status_code,
                    "elapsed_ms": elapsed_ms,
                    "message": "Invalid Gemini API key. Check your key in Google AI Studio and try again.",
                }
            return {
                "ok": False,
                "code": "invalid_key",
                "http_status": resp.status_code,
                "elapsed_ms": elapsed_ms,
                "message": "Key was rejected or lacks Generative Language API access in Google AI Studio.",
            }

        return {
            "ok": False,
            "code": "proxy_or_timeout",
            "http_status": resp.status_code,
            "elapsed_ms": elapsed_ms,
            "message": f"Google Gemini returned HTTP {resp.status_code}. Please try again shortly.",
        }

    except (requests.exceptions.Timeout, requests.exceptions.ProxyError, requests.exceptions.ConnectionError):
        elapsed_ms = int((time.perf_counter() - t0) * 1000)
        return {
            "ok": False,
            "code": "proxy_or_timeout",
            "http_status": 504,
            "elapsed_ms": elapsed_ms,
            "message": "Timed out or blocked reaching Google Gemini. Built-in Heuristic Mode remains active.",
        }
    except Exception:
        elapsed_ms = int((time.perf_counter() - t0) * 1000)
        return {
            "ok": False,
            "code": "proxy_or_timeout",
            "http_status": 502,
            "elapsed_ms": elapsed_ms,
            "message": "Unexpected network error verifying key. Built-in Heuristic Mode remains active.",
        }
    finally:
        sess.close()


def _call_gemini_rest(api_key: str, model_name: str, prompt: str) -> Dict[str, Any]:
    """
    Execute a single direct HTTPS REST generateContent request with strict timeout=(4, 12)
    and zero retries. Falls back once to DEFAULT_GEMINI_MODEL only if the configured model returns 404.
    """
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {
            "responseMimeType": "application/json",
            "temperature": 0.4,
        },
    }
    headers = {
        "x-goog-api-key": api_key,
        "Content-Type": "application/json",
        "Accept": "application/json",
    }

    sess = _no_retry_session()
    try:
        target_model = (model_name or DEFAULT_GEMINI_MODEL).strip()
        resp = sess.post(
            f"{GEMINI_API_BASE}/models/{target_model}:generateContent",
            headers=headers,
            json=payload,
            timeout=GENERATE_TIMEOUT,
        )
        if resp.status_code == 404 and target_model != DEFAULT_GEMINI_MODEL:
            resp = sess.post(
                f"{GEMINI_API_BASE}/models/{DEFAULT_GEMINI_MODEL}:generateContent",
                headers=headers,
                json=payload,
                timeout=GENERATE_TIMEOUT,
            )

        if resp.status_code != 200:
            raise RuntimeError(f"Gemini HTTP {resp.status_code}")

        body = resp.json() or {}
        candidates = body.get("candidates") or []
        if not candidates:
            raise ValueError("Gemini returned no candidates.")
        parts = ((candidates[0].get("content") or {}).get("parts")) or []
        text_chunks = [str(p.get("text") or "") for p in parts if isinstance(p, dict) and p.get("text")]
        raw_text = "\n".join(text_chunks).strip()
        if not raw_text:
            raise ValueError("Gemini returned an empty text payload.")

        cleaned_json = clean_json_response(raw_text)
        return json.loads(cleaned_json)
    finally:
        sess.close()


def analyze_job_and_generate_cover_letter(
    resume_text: str,
    job_title: str,
    company_name: str,
    job_description: str,
    parsed_skills=None,
    api_key: str = ""
) -> Dict[str, Any]:
    """
    Core AI analysis routine (BYOK per user, direct HTTPS REST):
    1. Compares master resume against target job description.
    2. Calculates an objective match score (0 - 100).
    3. Categorizes matched vs. missing skills.
    4. Drafts an engaging, tailored 3-paragraph cover letter.
    Uses ONLY the user's supplied BYOK Gemini key; falls back cleanly to
    HireWire's deterministic heuristic engine when no key is configured or on timeout/error.
    """
    effective_key = (api_key or "").strip()
    model_name = os.getenv("GEMINI_MODEL", DEFAULT_GEMINI_MODEL).strip() or DEFAULT_GEMINI_MODEL

    if _validate_key_shape(effective_key) is not None:
        return _fallback_simulation_analysis(
            resume_text, job_title, company_name, job_description, parsed_skills=parsed_skills
        )

    prompt = f"""
You are an elite Career Strategist, Technical Recruiter, and Executive Hiring Coach.
Your task is to conduct an objective, granular qualification match between a Candidate's Resume and a Target Job Description, and write a high-impact, tailored Cover Letter.

==========================
CANDIDATE MASTER RESUME:
{resume_text}
==========================

TARGET ROLE & COMPANY:
Job Title: {job_title}
Company: {company_name}

JOB DESCRIPTION:
{job_description}
==========================

INSTRUCTIONS:
1. Conduct a rigorous skills gap analysis:
   - Identify which technical & domain skills from the resume directly match the job description.
   - Identify critical skills, technologies, or domain requirements in the job description that the candidate lacks.
   - Compute a realistic Match Score from 0 to 100 based on technical competencies, seniority alignment, and domain relevance.

2. Draft a Tailored Cover Letter:
   - Tone: Confident, articulate, modern, and human.
   - Avoid generic cliché openings like "I am writing to express my interest in..." or "I believe I would be an ideal fit...".
   - Paragraph 1: Hook the reader immediately by connecting the candidate's core expertise directly to {company_name}'s specific product or engineering focus.
   - Paragraph 2: Highlight 2-3 concrete achievements, relevant technical projects, or systems built from the candidate's resume that solve challenges described in the job posting.
   - Paragraph 3: A professional closing emphasizing mutual value and an invitation for conversation.
   - Format: Professional business letter body with markdown line breaks (\\n\\n) between paragraphs.

3. Output Requirements:
   - Your response MUST be valid JSON conforming strictly to this JSON schema:
   {{
       "match_score": <integer 0-100>,
       "skills_matched": ["<skill 1>", "<skill 2>", ...],
       "skills_missing": ["<skill 1>", "<skill 2>", ...],
       "key_strengths": ["<strength 1>", "<strength 2>", ...],
       "cover_letter": "<full text of tailored cover letter>"
   }}
"""

    try:
        data = _call_gemini_rest(effective_key, model_name, prompt)

        match_score = max(0, min(100, int(data.get("match_score", 70))))
        skills_matched = [str(s).strip() for s in data.get("skills_matched", []) if str(s).strip()]
        skills_missing = [str(s).strip() for s in data.get("skills_missing", []) if str(s).strip()]
        key_strengths = [str(s).strip() for s in data.get("key_strengths", []) if str(s).strip()]
        cover_letter = str(data.get("cover_letter", "")).strip()

        if not cover_letter:
            raise ValueError("LLM returned an empty cover letter field.")

        return {
            "match_score": match_score,
            "skills_matched": skills_matched,
            "skills_missing": skills_missing,
            "key_strengths": key_strengths,
            "cover_letter": cover_letter,
            "is_mock": False,
        }

    except Exception as e:
        print(f"[!] Gemini REST call fell back to Heuristic Mode ({e.__class__.__name__})")
        fallback = _fallback_simulation_analysis(
            resume_text, job_title, company_name, job_description, parsed_skills=parsed_skills
        )
        fallback["api_notice"] = "Generated via Heuristic Mode because the Gemini API request timed out or failed."
        return fallback


KNOWN_TECH_KEYWORDS = [
    "Python", "JavaScript", "TypeScript", "Java", "C++", "C#", "Go", "Rust", "Ruby", "PHP",
    "Flask", "Django", "FastAPI", "React", "Next.js", "Vue", "Angular", "Node.js", "Express",
    "SQL", "SQLite", "PostgreSQL", "MySQL", "MongoDB", "Redis", "GraphQL",
    "Docker", "Kubernetes", "AWS", "GCP", "Azure", "Terraform", "Linux",
    "Git", "CI/CD", "REST APIs", "Microservices", "Tailwind CSS", "Bootstrap", "HTML5", "CSS3",
    "Machine Learning", "Deep Learning", "PyTorch", "TensorFlow", "LLM", "LangChain", "RAG", "NLP", "AI",
    "Kafka", "Airflow", "Spark", "Pandas", "System Design", "Agile"
]

ROLE_ALIGNMENT_SIGNALS = [
    ("Full-Stack", ("full stack", "full-stack", "fullstack")),
    ("Backend", ("backend", "back-end", "back end", "api engineer", "server-side")),
    ("Frontend", ("frontend", "front-end", "front end", "ui engineer")),
    ("Software Engineering", ("software engineer", "software developer", "swe")),
    ("AI / ML", ("ai engineer", "machine learning", "ml engineer", "generative ai", "llm")),
    ("Data Engineering", ("data engineer", "analytics engineer", "data pipeline")),
    ("DevOps / Cloud", ("devops", "site reliability", "sre", "cloud engineer", "platform engineer")),
]


def _keyword_present(keyword: str, haystack_lower: str) -> bool:
    """Word-boundary-aware keyword match so short tokens like Go/AI/Java don't false-match substrings."""
    kw = keyword.lower()
    if len(kw) <= 4 or kw in {"c#", "c++", "java", "rust", "ruby", "rag"}:
        pattern = r"(?<![a-z0-9_])" + re.escape(kw) + r"(?![a-z0-9_])"
        return bool(re.search(pattern, haystack_lower))
    return kw in haystack_lower


def score_resume_match(
    resume_text: str,
    job_title: str,
    job_description: str,
    extra_tags=None,
    parsed_skills=None
) -> Dict[str, Any]:
    """
    Deterministic skill & keyword overlap scorer shared by Discover Jobs
    and the heuristic fallback analysis engine.
    """
    resume_lower = (resume_text or "").lower()
    parsed_list = [str(s).strip() for s in (parsed_skills or []) if str(s).strip()]
    parsed_lower_set = {s.lower() for s in parsed_list}
    tags_list = [str(t).strip() for t in (extra_tags or []) if str(t).strip()]
    job_corpus = f"{job_title or ''}\n{job_description or ''}\n{' '.join(tags_list)}".lower()

    pool = list(KNOWN_TECH_KEYWORDS)
    seen_lower = {k.lower() for k in pool}
    for s_clean in parsed_list:
        if s_clean.lower() not in seen_lower:
            pool.append(s_clean)
            seen_lower.add(s_clean.lower())

    matched = []
    missing = []

    for tech in pool:
        in_job = _keyword_present(tech, job_corpus)
        in_resume = (tech.lower() in parsed_lower_set) or _keyword_present(tech, resume_lower)
        if in_job and in_resume:
            matched.append(tech)
        elif in_job and not in_resume:
            missing.append(tech)

    for tag in tags_list:
        if len(tag) < 2 or len(tag) > 28 or tag.lower() in seen_lower:
            continue
        if (tag.lower() in parsed_lower_set) or _keyword_present(tag, resume_lower):
            matched.append(tag)
        elif len(missing) < 5:
            missing.append(tag)
        seen_lower.add(tag.lower())

    role_matches = []
    title_lower = (job_title or "").lower()
    for label, variants in ROLE_ALIGNMENT_SIGNALS:
        if any(v in title_lower for v in variants) and any(v in resume_lower for v in variants):
            role_matches.append(label)

    total_detected = len(matched) + len(missing)
    if total_detected > 0 and matched:
        ratio = len(matched) / total_detected
        breadth_bonus = min(8, len(matched) * 1.5)
        title_bonus = 4 if (any(_keyword_present(m, title_lower) for m in matched[:6]) or role_matches) else 0
        score = int(round(44 + (ratio * 42) + breadth_bonus + title_bonus))
    elif missing:
        role_boost = 8 if role_matches else 0
        score = max(28, 42 - min(12, len(missing) * 3) + role_boost)
    elif role_matches:
        matched = role_matches[:2]
        score = 66 if len(role_matches) >= 2 else 60
        missing = ["See Full Listing"]
    else:
        score = 45
        missing = ["Role-Specific Skills"]

    return {
        "match_score": min(96, max(28, score)),
        "skills_matched": matched[:8],
        "skills_missing": missing[:5],
    }


def _fallback_simulation_analysis(
    resume_text: str,
    job_title: str,
    company_name: str,
    job_description: str,
    parsed_skills=None
) -> Dict[str, Any]:
    """
    Intelligent heuristic fallback analyzer.
    Performs deterministic keyword extraction & synthesis if no BYOK API key is configured or offline.
    """
    scored = score_resume_match(resume_text, job_title, job_description, parsed_skills=parsed_skills)
    matched = scored["skills_matched"]
    missing = scored["skills_missing"]
    score = scored["match_score"]

    first_line = (resume_text or "").strip().split("\n")[0]
    candidate_name = first_line.split("|")[0].strip() if "|" in first_line else "HireWire Candidate"

    matched_tech_str = ", ".join(matched[:3]) if matched else "Full-Stack Development and Python"

    cover_letter = (
        f"Dear {company_name} Hiring Team,\n\n"
        f"When learning about the {job_title} opening at {company_name}, I was immediately drawn to your "
        f"mission of building high-performance, developer-first technology. With hands-on experience designing "
        f"robust architectures and scaling data-driven applications, I am eager to bring my background in "
        f"{matched_tech_str} to your engineering team.\n\n"
        f"Throughout my work building production web platforms, I have focused on translating intricate product "
        f"requirements into reliable, clean services. Specifically, leveraging modern backend architectures and "
        f"intuitive frontend components, I have consistently improved performance latencies and user conversion. "
        f"The technical scope outlined for this role at {company_name} aligns closely with the systems I enjoy "
        f"architecting most.\n\n"
        f"I would welcome the chance to discuss how my experience and passion for intuitive, scalable software can "
        f"contribute to {company_name}'s roadmap. Thank you for your consideration, and I look forward to the conversation.\n\n"
        f"Sincerely,\n{candidate_name}"
    )

    return {
        "match_score": min(98, max(50, score)),
        "skills_matched": matched[:8],
        "skills_missing": missing[:5],
        "key_strengths": [
            f"Strong hands-on foundation in {', '.join(matched[:2]) if matched else 'core technologies'}",
            "Demonstrated track record with scalable web application design",
            "End-to-end full-stack development experience"
        ],
        "cover_letter": cover_letter,
        "is_mock": True,
    }
