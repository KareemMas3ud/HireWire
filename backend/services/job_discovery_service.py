"""
Job Discovery Service for HireWire.
Fetches live tech job postings across Egypt & global public sources with zero credentials:
  - LinkedIn Public Guest Search (no login / no cookies)
  - Wuzzuf Public Search (best-effort; degrades gracefully on 403/rate-limits)
  - Remotive, Jobicy, Himalayas & Arbeitnow public JSON APIs (remote/global tech roles)
Includes a thread-safe 12-minute TTL cache keyed by query parameters (never caching
per-user resume scores or tracked statuses) to avoid upstream rate limits (HTTP 429),
plus deterministic Egypt/MENA and Global offline sample catalogs.
"""

from datetime import datetime, timezone
import html
import json
import os
import re
import threading
import time
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import quote_plus, urlsplit, urlunsplit

import requests
from requests.adapters import HTTPAdapter

try:
    from bs4 import BeautifulSoup
except ImportError:
    BeautifulSoup = None

from services.ai_service import KNOWN_TECH_KEYWORDS, _keyword_present, score_resume_match

USER_AGENT = "HireWire-CS50x/1.0 (+https://github.com/KareemMas3ud/HireWire)"
BROWSER_LIKE_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
)

LINKEDIN_GUEST_URL = "https://www.linkedin.com/jobs-guest/jobs/api/seeMoreJobPostings/search"
WUZZUF_SEARCH_URL = "https://wuzzuf.net/search/jobs/"
REMOTIVE_API_URL = "https://remotive.com/api/remote-jobs"
JOBICY_API_URL = "https://jobicy.com/api/v2/remote-jobs"
HIMALAYAS_SEARCH_URL = "https://himalayas.app/jobs/api/search"
ARBEITNOW_API_URL = "https://www.arbeitnow.com/api/job-board-api"
DEFAULT_TIMEOUT = (3, 5)  # Strict 3s connect, 5s read — protects single-worker hosts


def _http_get(url: str, **kwargs):
    """Execute a zero-retry GET request with strict connect/read timeouts."""
    kwargs.setdefault("timeout", DEFAULT_TIMEOUT)
    sess = requests.Session()
    adapter = HTTPAdapter(max_retries=0)
    sess.mount("https://", adapter)
    sess.mount("http://", adapter)
    try:
        return sess.get(url, **kwargs)
    finally:
        sess.close()


def _is_pythonanywhere_free_proxy() -> bool:
    """Detect PythonAnywhere Free Tier outbound proxy so blocked hosts are skipped immediately."""
    proxy_str = f"{os.getenv('https_proxy', '')} {os.getenv('http_proxy', '')}".lower()
    if "proxy.server" in proxy_str:
        return True
    return bool(os.getenv("PYTHONANYWHERE_DOMAIN")) and bool(proxy_str.strip())

# In-memory TTL cache (12 minutes) for raw public feed results — strictly per-query, never per-user
CACHE_TTL_SECONDS = 720
CACHE_MAX_ENTRIES = 128
_DISCOVERY_CACHE: Dict[Tuple[Any, ...], Dict[str, Any]] = {}
_CACHE_LOCK = threading.Lock()

VALID_REGIONS = {"egypt", "remote_global", "all"}
VALID_WORK_FILTERS = {"all", "cairo", "remote", "hybrid"}

# Deterministic Egypt & MENA sample catalog (purely fictional demo listings)
EGYPT_FALLBACK_CATALOG: List[Dict[str, Any]] = [
    {
        "external_id": "sample-egypt-nilestack-01",
        "job_title": "Senior Python & AI Backend Engineer",
        "company_name": "NileStack AI",
        "location": "New Cairo, Cairo, Egypt",
        "work_mode": "Hybrid",
        "job_type": "Full-time",
        "salary": "65,000 – 90,000 EGP/mo",
        "tags": ["Python", "Flask", "FastAPI", "PostgreSQL", "Docker", "LLM"],
        "job_url": "https://www.linkedin.com/jobs/search/?keywords=Senior+Python+AI+Backend+Engineer&location=Cairo%2C+Egypt",
        "published_at": "2026-10-20",
        "job_description": (
            "NileStack AI builds Arabic and English enterprise AI workflows from New Cairo. "
            "You will architect Python microservices with Flask and FastAPI, optimize PostgreSQL "
            "and Redis caching layers, maintain Docker CI/CD pipelines, and ship structured LLM extraction services."
        ),
        "source": "Sample",
        "is_sample": True,
    },
    {
        "external_id": "sample-egypt-qantara-02",
        "job_title": "Full-Stack Engineer (React / Python)",
        "company_name": "Qantara Fintech",
        "location": "Smart Village, Giza, Egypt",
        "work_mode": "Hybrid",
        "job_type": "Full-time",
        "salary": "55,000 – 80,000 EGP/mo",
        "tags": ["React", "TypeScript", "Python", "REST APIs", "PostgreSQL", "Tailwind CSS"],
        "job_url": "https://wuzzuf.net/search/jobs/?q=Full+Stack+Engineer+React+Python&a=hpb",
        "published_at": "2026-10-19",
        "job_description": (
            "Join Qantara Fintech in Smart Village to build merchant analytics dashboards and payment APIs. "
            "Core stack includes React, TypeScript, Tailwind CSS, Python, Django/Flask, PostgreSQL, and Git."
        ),
        "source": "Sample",
        "is_sample": True,
    },
    {
        "external_id": "sample-egypt-pharos-03",
        "job_title": "Applied LLM & Automation Engineer",
        "company_name": "Pharos Labs",
        "location": "Maadi, Cairo, Egypt (Remote)",
        "work_mode": "Remote",
        "job_type": "Full-time",
        "salary": "$3,000 – $4,200/mo",
        "tags": ["Python", "AI", "Machine Learning", "FastAPI", "LangChain", "Docker"],
        "job_url": "https://www.linkedin.com/jobs/search/?keywords=Applied+LLM+Engineer&location=Egypt&f_WT=2",
        "published_at": "2026-10-18",
        "job_description": (
            "Pharos Labs is hiring a remote Egypt/MENA Applied LLM Engineer to build RAG pipelines, "
            "evaluation suites, and FastAPI inference services using Python, LangChain, Docker, and AWS."
        ),
        "source": "Sample",
        "is_sample": True,
    },
    {
        "external_id": "sample-egypt-kemet-04",
        "job_title": "Backend API Engineer (Python / SQL)",
        "company_name": "Kemet Commerce",
        "location": "Cairo, Egypt",
        "work_mode": "Hybrid",
        "job_type": "Full-time",
        "salary": "48,000 – 68,000 EGP/mo",
        "tags": ["Python", "Flask", "SQL", "PostgreSQL", "Redis", "REST APIs"],
        "job_url": "https://wuzzuf.net/search/jobs/?q=Python+Backend+Engineer+Cairo&a=hpb",
        "published_at": "2026-10-17",
        "job_description": (
            "Own high-throughput order and inventory REST APIs in Python and Flask for Egypt's growing e-commerce market. "
            "Requires strong SQL tuning in PostgreSQL, Redis queues, Docker, and CI/CD best practices."
        ),
        "source": "Sample",
        "is_sample": True,
    },
    {
        "external_id": "sample-egypt-deltacloud-05",
        "job_title": "Software Engineer, Developer Platform",
        "company_name": "DeltaCloud MENA",
        "location": "Egypt / MENA (Remote)",
        "work_mode": "Remote",
        "job_type": "Full-time",
        "salary": "$2,800 – $3,900/mo",
        "tags": ["TypeScript", "Node.js", "React", "Python", "Docker", "CI/CD"],
        "job_url": "https://www.linkedin.com/jobs/search/?keywords=Software+Engineer+Developer+Platform&location=Egypt&f_WT=2",
        "published_at": "2026-10-16",
        "job_description": (
            "Build internal developer portals, CLI workflows, and cloud SDKs across Egypt and MENA. "
            "Tech stack spans TypeScript, Node.js, React, Python automation, GraphQL, and Docker."
        ),
        "source": "Sample",
        "is_sample": True,
    },
    {
        "external_id": "sample-egypt-sphinx-06",
        "job_title": "Data & Search Infrastructure Engineer",
        "company_name": "Sphinx Telemetry",
        "location": "New Cairo, Cairo, Egypt",
        "work_mode": "Hybrid",
        "job_type": "Full-time",
        "salary": "52,000 – 75,000 EGP/mo",
        "tags": ["Python", "SQL", "PostgreSQL", "Redis", "Kafka", "Microservices"],
        "job_url": "https://wuzzuf.net/search/jobs/?q=Data+Engineer+Python+Cairo&a=hpb",
        "published_at": "2026-10-15",
        "job_description": (
            "Design real-time analytics pipelines and search indexes in Python and SQL. "
            "Work with PostgreSQL, Redis, Kafka event streams, and containerized microservices."
        ),
        "source": "Sample",
        "is_sample": True,
    },
    {
        "external_id": "sample-egypt-cairene-07",
        "job_title": "Frontend Product Engineer (React / TypeScript)",
        "company_name": "Cairene Digital",
        "location": "Zamalek, Cairo, Egypt",
        "work_mode": "Hybrid",
        "job_type": "Full-time",
        "salary": "42,000 – 62,000 EGP/mo",
        "tags": ["React", "TypeScript", "JavaScript", "Tailwind CSS", "HTML5", "CSS3"],
        "job_url": "https://www.linkedin.com/jobs/search/?keywords=Frontend+React+TypeScript&location=Cairo%2C+Egypt",
        "published_at": "2026-10-14",
        "job_description": (
            "Craft fast bilingual SaaS interfaces with React, TypeScript, Tailwind CSS, HTML5, and CSS3. "
            "Collaborate closely with backend engineers integrating REST APIs and Next.js routes."
        ),
        "source": "Sample",
        "is_sample": True,
    },
    {
        "external_id": "sample-egypt-redsea-08",
        "job_title": "Cloud & DevOps Platform Engineer",
        "company_name": "RedSea Systems",
        "location": "Alexandria / Remote (Egypt)",
        "work_mode": "Remote",
        "job_type": "Full-time",
        "salary": "58,000 – 82,000 EGP/mo",
        "tags": ["Docker", "Kubernetes", "AWS", "Python", "Terraform", "CI/CD"],
        "job_url": "https://wuzzuf.net/search/jobs/?q=DevOps+Cloud+Engineer+Egypt&a=hpb",
        "published_at": "2026-10-13",
        "job_description": (
            "Operate containerized production workloads across AWS and Kubernetes using Docker, Terraform, "
            "Python automation scripts, Linux administration, and GitHub Actions CI/CD."
        ),
        "source": "Sample",
        "is_sample": True,
    },
]

# Deterministic Global Remote sample catalog (purely fictional demo listings)
GLOBAL_FALLBACK_CATALOG: List[Dict[str, Any]] = [
    {
        "external_id": "sample-northstar-01",
        "job_title": "Senior Python & AI Platform Engineer",
        "company_name": "Northstar Cloud",
        "location": "Worldwide (Remote)",
        "work_mode": "Remote",
        "job_type": "Full-time",
        "salary": "$145k – $175k",
        "tags": ["Python", "Flask", "FastAPI", "PostgreSQL", "Docker", "LLM"],
        "job_url": "https://www.linkedin.com/jobs/search/?keywords=Senior+Python+AI+Platform+Engineer&f_WT=2",
        "published_at": "2026-10-18",
        "job_description": (
            "Northstar Cloud builds developer APIs and automated AI document pipelines. "
            "You will design low-latency Python services using Flask and FastAPI, tune PostgreSQL "
            "and Redis caching layers, maintain Docker CI/CD pipelines, and build structured JSON LLM workflows."
        ),
        "source": "Sample",
        "is_sample": True,
    },
    {
        "external_id": "sample-vektor-02",
        "job_title": "Full-Stack TypeScript & Python Engineer",
        "company_name": "Vektor Labs",
        "location": "EMEA / Global (Remote)",
        "work_mode": "Remote",
        "job_type": "Full-time",
        "salary": "$125k – $155k",
        "tags": ["TypeScript", "React", "Python", "Tailwind CSS", "REST APIs", "Git"],
        "job_url": "https://www.linkedin.com/jobs/search/?keywords=Full-Stack+TypeScript+Python+Engineer&f_WT=2",
        "published_at": "2026-10-17",
        "job_description": (
            "Join Vektor Labs to craft responsive analytics dashboards and fast backend APIs. "
            "Core stack includes TypeScript, React, Tailwind CSS, Node.js, Python, PostgreSQL, and REST APIs."
        ),
        "source": "Sample",
        "is_sample": True,
    },
    {
        "external_id": "sample-pulsegrid-04",
        "job_title": "Backend API Engineer (Python / SQL)",
        "company_name": "PulseGrid",
        "location": "London / Remote (EMEA)",
        "work_mode": "Remote",
        "job_type": "Full-time",
        "salary": "$120k – $145k",
        "tags": ["Python", "Flask", "PostgreSQL", "Redis", "REST APIs", "CI/CD"],
        "job_url": "https://www.linkedin.com/jobs/search/?keywords=Backend+API+Engineer+Python+SQL&f_WT=2",
        "published_at": "2026-10-15",
        "job_description": (
            "Build high-reliability telemetry ingestion APIs with Python, Flask, PostgreSQL, Redis, and Docker. "
            "You will own schema design, SQL query tuning, GitHub Actions CI/CD, and clean REST API contracts."
        ),
        "source": "Sample",
        "is_sample": True,
    },
    {
        "external_id": "sample-kiteworks-05",
        "job_title": "Software Engineer, Developer Tools",
        "company_name": "Kiteworks Dev",
        "location": "Worldwide (Remote)",
        "work_mode": "Remote",
        "job_type": "Full-time",
        "salary": "$130k – $158k",
        "tags": ["TypeScript", "JavaScript", "Node.js", "React", "GraphQL", "Docker"],
        "job_url": "https://www.linkedin.com/jobs/search/?keywords=Software+Engineer+Developer+Tools&f_WT=2",
        "published_at": "2026-10-14",
        "job_description": (
            "Design browser extensions, CLI tooling, and dark-mode developer dashboards in TypeScript, "
            "JavaScript, React, Node.js, and GraphQL."
        ),
        "source": "Sample",
        "is_sample": True,
    },
    {
        "external_id": "sample-loomis-07",
        "job_title": "Data & Search Backend Engineer",
        "company_name": "Loomis Data",
        "location": "EMEA / MENA (Remote)",
        "work_mode": "Remote",
        "job_type": "Full-time",
        "salary": "$132k – $160k",
        "tags": ["Python", "SQL", "PostgreSQL", "Kafka", "Redis", "Microservices"],
        "job_url": "https://www.linkedin.com/jobs/search/?keywords=Data+Search+Backend+Engineer&f_WT=2",
        "published_at": "2026-10-11",
        "job_description": (
            "Own real-time indexing pipelines and search query services written in Python and SQL. "
            "Requires strong PostgreSQL optimization, Redis caching, microservices, and familiarity with Kafka."
        ),
        "source": "Sample",
        "is_sample": True,
    },
    {
        "external_id": "sample-monolith-08",
        "job_title": "Frontend Product Engineer (React)",
        "company_name": "Monolith Studio",
        "location": "Remote",
        "work_mode": "Remote",
        "job_type": "Full-time",
        "salary": "$115k – $142k",
        "tags": ["React", "TypeScript", "Tailwind CSS", "JavaScript", "HTML5", "CSS3"],
        "job_url": "https://www.linkedin.com/jobs/search/?keywords=Frontend+Product+Engineer+React&f_WT=2",
        "published_at": "2026-10-10",
        "job_description": (
            "Craft clean, accessible SaaS interfaces using React, TypeScript, Tailwind CSS, HTML5, and CSS3. "
            "Work closely with backend engineers consuming REST APIs and Next.js server components."
        ),
        "source": "Sample",
        "is_sample": True,
    },
]

FALLBACK_CATALOG = EGYPT_FALLBACK_CATALOG


def clear_discovery_cache() -> None:
    """Clear the in-memory discovery TTL cache (useful for tests or manual resets)."""
    with _CACHE_LOCK:
        _DISCOVERY_CACHE.clear()


def _get_cached_feed(cache_key: Tuple[Any, ...]) -> Optional[Tuple[Dict[str, Any], int]]:
    now = time.monotonic()
    with _CACHE_LOCK:
        entry = _DISCOVERY_CACHE.get(cache_key)
        if not entry:
            return None
        age = now - entry["ts"]
        if age > CACHE_TTL_SECONDS:
            _DISCOVERY_CACHE.pop(cache_key, None)
            return None
        return entry["payload"], int(age)


def _set_cached_feed(cache_key: Tuple[Any, ...], payload: Dict[str, Any]) -> None:
    now = time.monotonic()
    with _CACHE_LOCK:
        # Prune expired entries first
        expired = [k for k, v in _DISCOVERY_CACHE.items() if (now - v["ts"]) > CACHE_TTL_SECONDS]
        for k in expired:
            _DISCOVERY_CACHE.pop(k, None)
        if len(_DISCOVERY_CACHE) >= CACHE_MAX_ENTRIES:
            oldest_key = min(_DISCOVERY_CACHE.items(), key=lambda kv: kv[1]["ts"])[0]
            _DISCOVERY_CACHE.pop(oldest_key, None)
        _DISCOVERY_CACHE[cache_key] = {"ts": now, "payload": payload}


def strip_html(raw_html: str) -> str:
    """Convert raw or HTML-entity-escaped job descriptions from public APIs into clean plain text."""
    if not raw_html:
        return ""
    text = html.unescape(raw_html)
    text = re.sub(r"<(br|p|div|li|h[1-6])[^>]*>", "\n", text, flags=re.IGNORECASE)
    text = re.sub(r"<[^>]+>", " ", text)
    text = html.unescape(text)
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def make_snippet(text: str, max_len: int = 210) -> str:
    """Return a clean single-paragraph preview snippet for job cards."""
    flat = re.sub(r"\s+", " ", (text or "")).strip()
    if len(flat) <= max_len:
        return flat
    cut = flat[:max_len].rsplit(" ", 1)[0]
    return f"{cut}..."


def _clean_canonical_url(raw_url: str) -> str:
    """Remove noisy tracking query parameters from LinkedIn / public job board URLs."""
    url = (raw_url or "").strip()
    if not url:
        return ""
    if "linkedin.com/jobs/view/" in url.lower():
        parts = urlsplit(url)
        return urlunsplit((parts.scheme, parts.netloc, parts.path.rstrip("/"), "", ""))
    return url


def _extract_title_tags(title: str) -> List[str]:
    """Extract genuine technical skill tags explicitly present in a public job title."""
    title_lower = (title or "").lower()
    tags: List[str] = []
    seen = set()
    for kw in KNOWN_TECH_KEYWORDS:
        if _keyword_present(kw, title_lower) and kw.lower() not in seen:
            tags.append(kw)
            seen.add(kw.lower())
    role_extras = [
        ("Full-Stack", ("full stack", "full-stack", "fullstack")),
        ("Backend", ("backend", "back-end", "back end")),
        ("Frontend", ("frontend", "front-end", "front end")),
        ("DevOps", ("devops", "sre")),
    ]
    for label, variants in role_extras:
        if any(v in title_lower for v in variants) and label.lower() not in seen:
            tags.append(label)
            seen.add(label.lower())
    return tags[:5]


def suggest_search_profile(
    resume_text: str,
    parsed_skills: Optional[List[str]] = None,
    target_role: str = "",
    manual_skills: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """
    Derive pre-filled search keywords and clickable skill filter chips from the active Master Resume,
    honoring user-defined Target Role and manually added skills first.
    """
    skills = [str(s).strip() for s in (parsed_skills or []) if str(s).strip()]
    manual_list = [str(s).strip() for s in (manual_skills or []) if str(s).strip()]
    lower = (resume_text or "").lower()

    clean_target = (target_role or "").strip()
    if clean_target:
        default_keywords = " ".join(clean_target.split()[:4])
    else:
        primary_lang = None
        for lang in ("Python", "TypeScript", "JavaScript", "Go", "Rust", "Java", "C++"):
            if lang.lower() in [s.lower() for s in skills] or re.search(rf"\b{re.escape(lang.lower())}\b", lower):
                primary_lang = lang
                break

        role_focus = "Software Engineer"
        if any(k in lower for k in ("ai engineer", "machine learning", "llm", "deep learning", "langchain")):
            role_focus = "AI Engineer"
        elif any(k in lower for k in ("full-stack", "full stack", "react", "frontend")) and primary_lang:
            role_focus = "Full Stack"
        elif any(k in lower for k in ("backend", "flask", "fastapi", "django", "microservices")):
            role_focus = "Backend"

        default_keywords = f"{primary_lang} {role_focus}".strip() if primary_lang else role_focus

    priority_order = [
        "Python", "TypeScript", "React", "Flask", "FastAPI", "Django",
        "Node.js", "PostgreSQL", "Docker", "AWS", "Machine Learning", "LLM", "LangChain", "GraphQL"
    ]
    chips: List[str] = []
    seen_chips = set()

    for m in manual_list:
        if m.lower() not in seen_chips and len(chips) < 6:
            chips.append(m)
            seen_chips.add(m.lower())

    skills_lower = {s.lower(): s for s in skills}
    for p in priority_order:
        if p.lower() in skills_lower and p.lower() not in seen_chips and len(chips) < 6:
            chips.append(skills_lower[p.lower()])
            seen_chips.add(p.lower())

    for s in skills:
        if s.lower() not in seen_chips and len(chips) < 6:
            chips.append(s)
            seen_chips.add(s.lower())

    if not chips:
        chips = ["Python", "Software Engineer", "Full Stack", "Backend", "AI"]

    return {
        "default_keywords": default_keywords,
        "suggested_chips": chips,
    }


def build_quick_launch_links(
    keywords: str,
    location: str = "",
    remote_only: bool = False,
    region: str = "egypt",
    work_filter: str = "all",
) -> Dict[str, str]:
    """Build safe pre-filled external search links for LinkedIn Jobs and Wuzzuf."""
    kw = (keywords or "Software Engineer").strip()
    loc = (location or "").strip()
    reg = (region or "egypt").strip().lower()
    wf = (work_filter or "all").strip().lower()

    if not loc:
        if wf == "cairo":
            loc = "Cairo, Egypt"
        elif reg == "egypt":
            loc = "Egypt"
        elif reg == "remote_global":
            loc = "Worldwide"

    is_remote = bool(remote_only) or wf == "remote" or reg == "remote_global"
    is_hybrid = wf == "hybrid"

    linkedin_url = f"https://www.linkedin.com/jobs/search/?keywords={quote_plus(kw)}"
    if loc:
        linkedin_url += f"&location={quote_plus(loc)}"
    if is_remote:
        linkedin_url += "&f_WT=2"
    elif is_hybrid:
        linkedin_url += "&f_WT=3"

    wz_parts = [kw]
    if wf == "cairo":
        wz_parts.append("Cairo")
    elif wf == "remote":
        wz_parts.append("Remote")
    elif loc and loc.lower() not in ("egypt", "worldwide", "remote"):
        wz_parts.append(loc)
    wuzzuf_url = f"https://wuzzuf.net/search/jobs/?q={quote_plus(' '.join(wz_parts).strip())}&a=hpb"

    return {
        "linkedin": linkedin_url,
        "wuzzuf": wuzzuf_url,
    }


def _normalize_dedupe_key(title: str, company: str) -> str:
    clean_t = re.sub(r"[^a-z0-9]+", " ", (title or "").lower()).strip()
    clean_c = re.sub(r"[^a-z0-9]+", " ", (company or "").lower()).strip()
    return f"{clean_t}::{clean_c}"


def _token_in_text(token: str, text_lower: str) -> bool:
    """Word-boundary search so short tokens like 'ai' or 'go' never match inside words like 'detail' or 'good'."""
    t = token.lower().strip()
    if not t:
        return False
    if len(t) <= 4:
        return bool(re.search(r"(?<![a-z0-9_])" + re.escape(t) + r"(?![a-z0-9_])", text_lower))
    return t in text_lower


def _matches_location_and_work(
    job_loc: str,
    work_mode: str,
    location_filter: str,
    work_filter: str,
    remote_only: bool,
    is_remote: bool,
) -> bool:
    loc_lower = (job_loc or "").lower()
    mode_lower = (work_mode or "").lower()
    wf = (work_filter or "all").lower()

    if remote_only and not (is_remote or "remote" in mode_lower or "remote" in loc_lower):
        return False
    if wf == "remote":
        if not (is_remote or "remote" in mode_lower or "remote" in loc_lower or "worldwide" in loc_lower):
            return False
    elif wf == "hybrid":
        if "hybrid" not in mode_lower and "hybrid" not in loc_lower:
            return False
    elif wf == "cairo":
        cairo_markers = ("cairo", "giza", "maadi", "smart village", "new cairo", "nasr city", "heliopolis", "zamalek", "6th of october", "october")
        if not any(m in loc_lower for m in cairo_markers):
            return False

    if not location_filter:
        return True
    loc_q = location_filter.strip().lower()
    if loc_q in ("remote", "worldwide", "anywhere"):
        return is_remote or ("remote" in loc_lower) or ("worldwide" in loc_lower)
    return (loc_q in loc_lower) or ("worldwide" in loc_lower) or ("anywhere" in loc_lower)


def _fetch_linkedin_guest(
    keywords: str,
    region: str,
    work_filter: str,
    location_filter: str,
    remote_only: bool,
    max_items: int,
) -> List[Dict[str, Any]]:
    """
    Best-effort fetch from LinkedIn Public Guest Job Search HTML endpoint.
    Strictly public guest endpoint: zero user login, zero cookies, zero credentials.
    """
    if location_filter:
        li_location = location_filter
    elif work_filter == "cairo":
        li_location = "Cairo, Egypt"
    elif region == "remote_global":
        li_location = "Worldwide"
    else:
        li_location = "Egypt"

    params: Dict[str, Any] = {
        "keywords": keywords or "Software Engineer",
        "location": li_location,
        "start": 0,
    }
    if remote_only or work_filter == "remote" or region == "remote_global":
        params["f_WT"] = "2"
    elif work_filter == "hybrid":
        params["f_WT"] = "3"

    resp = _http_get(
        LINKEDIN_GUEST_URL,
        params=params,
        headers={
            "User-Agent": BROWSER_LIKE_UA,
            "Accept": "text/html,application/xhtml+xml",
            "Accept-Language": "en-US,en;q=0.9",
        },
        timeout=DEFAULT_TIMEOUT,
    )
    if resp.status_code != 200:
        raise RuntimeError(f"HTTP {resp.status_code}")

    html_body = resp.text or ""
    if not html_body.strip():
        return []

    raw_cards: List[Dict[str, str]] = []
    if BeautifulSoup is not None:
        soup = BeautifulSoup(html_body, "html.parser")
        for li in soup.select("li"):
            title_el = li.select_one(".base-search-card__title")
            company_el = li.select_one(".base-search-card__subtitle")
            loc_el = li.select_one(".job-search-card__location")
            link_el = li.select_one("a.base-card__full-link") or li.select_one("a[href*='/jobs/view/']")
            time_el = li.select_one("time")
            if not title_el or not company_el:
                continue
            raw_cards.append({
                "title": title_el.get_text(" ", strip=True),
                "company": company_el.get_text(" ", strip=True),
                "location": loc_el.get_text(" ", strip=True) if loc_el else li_location,
                "url": _clean_canonical_url(link_el.get("href", "") if link_el else ""),
                "published_at": (time_el.get("datetime", "") if time_el else "")[:10],
            })
    else:
        blocks = re.findall(r"<li[^>]*>([\s\S]*?)</li>", html_body, flags=re.IGNORECASE)
        for blk in blocks:
            t_m = re.search(r'class="[^"]*base-search-card__title[^"]*"[^>]*>([\s\S]*?)</', blk)
            c_m = re.search(r'class="[^"]*base-search-card__subtitle[^"]*"[^>]*>([\s\S]*?)</', blk)
            l_m = re.search(r'class="[^"]*job-search-card__location[^"]*"[^>]*>([\s\S]*?)</', blk)
            u_m = re.search(r'href="(https://[^"]+/jobs/view/[^"]+)"', blk)
            d_m = re.search(r'<time[^>]*datetime="([^"]+)"', blk)
            if t_m and c_m:
                raw_cards.append({
                    "title": strip_html(t_m.group(1)),
                    "company": strip_html(c_m.group(1)),
                    "location": strip_html(l_m.group(1)) if l_m else li_location,
                    "url": _clean_canonical_url(html.unescape(u_m.group(1))) if u_m else "",
                    "published_at": (d_m.group(1)[:10] if d_m else ""),
                })

    non_tech_exclusions = (
        "accountant", "sales executive", "telesales", "call center", "recruiter",
        "human resources", "office assistant", "receptionist", "driver", "cashier",
    )
    results: List[Dict[str, Any]] = []
    for idx, card in enumerate(raw_cards):
        title = card["title"].strip()
        company = card["company"].strip()
        loc = card["location"].strip() or li_location
        if not title or not company:
            continue
        if any(ex in title.lower() for ex in non_tech_exclusions):
            continue

        combined_lower = f"{title} {loc}".lower()
        if remote_only or work_filter == "remote" or region == "remote_global" or "remote" in combined_lower:
            work_mode = "Remote"
            is_remote = True
        elif work_filter == "hybrid" or "hybrid" in combined_lower:
            work_mode = "Hybrid"
            is_remote = False
        else:
            work_mode = "On-site / Hybrid"
            is_remote = False

        if work_filter == "cairo":
            if not _matches_location_and_work(loc, work_mode, "", "cairo", False, is_remote):
                continue

        tags = _extract_title_tags(title)
        tag_phrase = f" Detected focus: {', '.join(tags)}." if tags else ""
        desc_text = (
            f"Public LinkedIn listing for {title} at {company} ({loc}, {work_mode})."
            f"{tag_phrase} Open the listing to review full qualifications and apply directly."
        )
        slug_id = re.sub(r"[^a-z0-9]+", "-", f"{company}-{title}".lower()).strip("-")[:48]
        results.append({
            "external_id": f"linkedin-{slug_id}-{idx}",
            "job_title": title,
            "company_name": company,
            "location": loc,
            "work_mode": work_mode,
            "job_type": "Full-time",
            "salary": "",
            "tags": tags,
            "job_url": card["url"],
            "published_at": card["published_at"],
            "job_description": desc_text,
            "description_snippet": make_snippet(desc_text),
            "source": "LinkedIn",
            "is_sample": False,
        })
        if len(results) >= max_items:
            break

    return results


def _fetch_wuzzuf(
    keywords: str,
    work_filter: str,
    location_filter: str,
    remote_only: bool,
    max_items: int,
) -> List[Dict[str, Any]]:
    """
    Best-effort public search fetch from Wuzzuf (https://wuzzuf.net/search/jobs/).
    Strictly public GET with zero login, zero cookies, and zero anti-bot bypass.
    """
    wz_query = (keywords or "Software Engineer").strip()
    if work_filter == "cairo" and "cairo" not in wz_query.lower():
        wz_query = f"{wz_query} Cairo"

    resp = _http_get(
        WUZZUF_SEARCH_URL,
        params={"q": wz_query, "a": "hpb"},
        headers={
            "User-Agent": BROWSER_LIKE_UA,
            "Accept": "text/html,application/xhtml+xml",
            "Accept-Language": "en-US,en;q=0.9",
        },
        timeout=(2.5, 4),
    )
    if resp.status_code != 200:
        raise RuntimeError(f"HTTP {resp.status_code}")

    html_body = resp.text or ""
    results: List[Dict[str, Any]] = []

    if BeautifulSoup is not None:
        soup = BeautifulSoup(html_body, "html.parser")

        for script_tag in soup.find_all("script", attrs={"type": "application/ld+json"}):
            try:
                blob = json.loads(script_tag.string or "")
            except Exception:
                continue
            items = blob if isinstance(blob, list) else [blob]
            for entry in items:
                if not isinstance(entry, dict) or entry.get("@type") != "JobPosting":
                    continue
                title = str(entry.get("title") or "").strip()
                org = entry.get("hiringOrganization") or {}
                company = str(org.get("name") if isinstance(org, dict) else org or "").strip()
                if not title or not company:
                    continue
                loc_obj = entry.get("jobLocation") or {}
                addr = loc_obj.get("address") if isinstance(loc_obj, dict) else {}
                loc_parts = [
                    str(addr.get("addressLocality") or "").strip(),
                    str(addr.get("addressRegion") or "").strip(),
                    str(addr.get("addressCountry") or "").strip(),
                ] if isinstance(addr, dict) else []
                loc = ", ".join([p for p in loc_parts if p]) or "Egypt"
                desc_plain = strip_html(str(entry.get("description") or "")) or f"{title} at {company} ({loc})."
                is_remote = "remote" in f"{title} {loc} {desc_plain[:200]}".lower()
                work_mode = "Remote" if is_remote else ("Hybrid" if "hybrid" in desc_plain[:300].lower() else "On-site / Hybrid")
                if not _matches_location_and_work(loc, work_mode, location_filter, work_filter, remote_only, is_remote):
                    continue
                results.append({
                    "external_id": f"wuzzuf-ld-{len(results)}",
                    "job_title": title,
                    "company_name": company,
                    "location": loc,
                    "work_mode": work_mode,
                    "job_type": str(entry.get("employmentType") or "Full-time").replace("_", " ").title(),
                    "salary": "",
                    "tags": _extract_title_tags(title),
                    "job_url": str(entry.get("url") or "").strip(),
                    "published_at": str(entry.get("datePosted") or "")[:10],
                    "job_description": desc_plain[:4500],
                    "description_snippet": make_snippet(desc_plain),
                    "source": "Wuzzuf",
                    "is_sample": False,
                })
                if len(results) >= max_items:
                    return results

        seen_hrefs = set()
        for link in soup.select("a[href*='/jobs/p/']"):
            href = (link.get("href") or "").strip()
            if not href or href in seen_hrefs:
                continue
            seen_hrefs.add(href)
            full_url = href if href.startswith("http") else f"https://wuzzuf.net{href}"
            title = link.get_text(" ", strip=True)
            if not title or len(title) < 3:
                continue
            card = link.find_parent("div")
            card_text = card.get_text(" · ", strip=True) if card else title
            company = "Wuzzuf Employer"
            loc = "Egypt"
            if card:
                company_link = card.select_one("a[href*='/jobs/careers/']")
                if company_link:
                    company = company_link.get_text(" ", strip=True).rstrip("- ")
                loc_span = card.find("span", string=re.compile(r"Egypt|Cairo|Giza|Alexandria|Remote", re.I))
                if loc_span:
                    loc = loc_span.get_text(" ", strip=True)
            is_remote = "remote" in card_text.lower()
            work_mode = "Remote" if is_remote else ("Hybrid" if "hybrid" in card_text.lower() else "On-site / Hybrid")
            if not _matches_location_and_work(loc, work_mode, location_filter, work_filter, remote_only, is_remote):
                continue
            results.append({
                "external_id": f"wuzzuf-html-{len(results)}",
                "job_title": title,
                "company_name": company,
                "location": loc,
                "work_mode": work_mode,
                "job_type": "Full-time",
                "salary": "",
                "tags": _extract_title_tags(title),
                "job_url": full_url,
                "published_at": "",
                "job_description": make_snippet(card_text, 600),
                "description_snippet": make_snippet(card_text),
                "source": "Wuzzuf",
                "is_sample": False,
            })
            if len(results) >= max_items:
                break

    return results


def _fetch_jobicy(
    keywords: str,
    location_filter: str,
    work_filter: str,
    remote_only: bool,
    max_items: int,
    egypt_friendly_only: bool = False,
) -> List[Dict[str, Any]]:
    """Fetch remote tech roles from Jobicy public v2 JSON API (no API key required)."""
    tokens = [t.lower() for t in re.split(r"[\s,]+", (keywords or "").strip()) if len(t) >= 2]
    headers = {"User-Agent": USER_AGENT, "Accept": "application/json"}
    params: Dict[str, Any] = {"count": 20, "industry": "dev"}
    if tokens:
        params["tag"] = tokens[0]

    resp = _http_get(JOBICY_API_URL, params=params, headers=headers, timeout=DEFAULT_TIMEOUT)
    if resp.status_code != 200:
        raise RuntimeError(f"HTTP {resp.status_code}")

    raw_jobs = (resp.json() or {}).get("jobs") or []
    # Fallback to broad dev feed if narrow tag returned empty
    if not raw_jobs and "tag" in params:
        resp2 = _http_get(JOBICY_API_URL, params={"count": 20, "industry": "dev"}, headers=headers, timeout=DEFAULT_TIMEOUT)
        if resp2.ok:
            raw_jobs = (resp2.json() or {}).get("jobs") or []

    non_tech_exclusions = ("accountant", "sales", "recruiter", "customer support", "bookkeeper")
    egypt_remote_markers = ("anywhere", "worldwide", "emea", "mena", "africa", "egypt", "global", "europe")
    results: List[Dict[str, Any]] = []

    for item in raw_jobs:
        title = html.unescape(str(item.get("jobTitle") or "").strip())
        company = html.unescape(str(item.get("companyName") or "").strip())
        if not title or not company or any(ex in title.lower() for ex in non_tech_exclusions):
            continue
        loc = html.unescape(str(item.get("jobGeo") or "Worldwide (Remote)").strip())
        if egypt_friendly_only and not any(m in loc.lower() for m in egypt_remote_markers):
            continue
        if not _matches_location_and_work(loc, "Remote", location_filter, work_filter, remote_only, is_remote=True):
            continue

        desc_plain = strip_html(str(item.get("jobDescription") or item.get("jobExcerpt") or ""))
        if not desc_plain:
            desc_plain = f"{title} at {company} ({loc})."
        tags = _extract_title_tags(title)
        searchable = f"{title} {company} {' '.join(tags)} {desc_plain[:800]}".lower()
        kw_hits = sum(1 for tok in tokens if _token_in_text(tok, searchable)) if tokens else 1

        job_types = item.get("jobType") or []
        job_type = str(job_types[0]).strip() if isinstance(job_types, list) and job_types else "Full-time"

        results.append({
            "external_id": f"jobicy-{item.get('id', len(results))}",
            "job_title": title,
            "company_name": company,
            "location": loc,
            "work_mode": "Remote",
            "job_type": job_type,
            "salary": "",
            "tags": tags,
            "job_url": str(item.get("url") or "").strip(),
            "published_at": str(item.get("pubDate") or "")[:10],
            "job_description": desc_plain[:4500],
            "description_snippet": make_snippet(desc_plain),
            "source": "Jobicy",
            "is_sample": False,
            "_kw_hits": kw_hits,
        })

    results.sort(key=lambda r: r.pop("_kw_hits", 0), reverse=True)
    return results[:max_items]


def _fetch_himalayas(
    keywords: str,
    location_filter: str,
    work_filter: str,
    remote_only: bool,
    max_items: int,
    egypt_friendly_only: bool = False,
) -> List[Dict[str, Any]]:
    """Fetch remote tech roles from Himalayas public search JSON API (no API key required)."""
    tokens = [t.lower() for t in re.split(r"[\s,]+", (keywords or "").strip()) if len(t) >= 2]
    query = " ".join(tokens[:2]) if tokens else "software engineer"
    resp = _http_get(
        HIMALAYAS_SEARCH_URL,
        params={"q": query, "limit": 20},
        headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
        timeout=DEFAULT_TIMEOUT,
    )
    if resp.status_code != 200:
        raise RuntimeError(f"HTTP {resp.status_code}")

    raw_jobs = (resp.json() or {}).get("jobs") or []
    non_tech_exclusions = ("accountant", "surgeon", "nurse", "sales", "recruiter", "customer support", "attorney")
    egypt_markers = ("worldwide", "anywhere", "egypt", "emea", "mena", "africa", "global")
    results: List[Dict[str, Any]] = []

    for idx, item in enumerate(raw_jobs):
        title = str(item.get("title") or "").strip()
        company = str(item.get("companyName") or "").strip()
        if not title or not company or any(ex in title.lower() for ex in non_tech_exclusions):
            continue

        loc_list = item.get("locationRestrictions") or []
        if not loc_list:
            loc = "Worldwide (Remote)"
            egypt_ok = True
        else:
            clean_locs = [str(x).strip() for x in loc_list if str(x).strip()]
            loc_joined = ", ".join(clean_locs[:3]) + ("+" if len(clean_locs) > 3 else "")
            loc = f"{loc_joined} (Remote)" if loc_joined else "Worldwide (Remote)"
            lower_all = " ".join(clean_locs).lower()
            egypt_ok = any(m in lower_all for m in egypt_markers) or len(clean_locs) >= 15

        if egypt_friendly_only and not egypt_ok:
            continue
        if not _matches_location_and_work(loc, "Remote", location_filter, work_filter, remote_only, is_remote=True):
            continue

        desc_plain = strip_html(str(item.get("description") or item.get("excerpt") or ""))
        if not desc_plain:
            desc_plain = f"{title} at {company} ({loc})."

        tags = _extract_title_tags(title)
        if not tags:
            cats = [str(c).replace("-", " ").strip() for c in (item.get("categories") or [])][:3]
            tags = [c[:24] for c in cats if c]

        salary_str = ""
        min_s, max_s = item.get("minSalary"), item.get("maxSalary")
        curr = str(item.get("currency") or "USD").strip()
        if min_s and max_s:
            try:
                salary_str = f"{curr} {int(min_s):,} – {int(max_s):,}"
            except (TypeError, ValueError):
                salary_str = ""

        pub_ts = item.get("pubDate")
        pub_date = ""
        if isinstance(pub_ts, (int, float)) and pub_ts > 0:
            pub_date = datetime.fromtimestamp(pub_ts, tz=timezone.utc).strftime("%Y-%m-%d")

        searchable = f"{title} {company} {' '.join(tags)} {desc_plain[:800]}".lower()
        kw_hits = sum(1 for tok in tokens if _token_in_text(tok, searchable)) if tokens else 1

        results.append({
            "external_id": f"himalayas-{item.get('guid') or idx}",
            "job_title": title,
            "company_name": company,
            "location": loc,
            "work_mode": "Remote",
            "job_type": str(item.get("employmentType") or "Full-time").strip(),
            "salary": salary_str,
            "tags": tags[:5],
            "job_url": str(item.get("applicationLink") or item.get("guid") or "").strip(),
            "published_at": pub_date,
            "job_description": desc_plain[:4500],
            "description_snippet": make_snippet(desc_plain),
            "source": "Himalayas",
            "is_sample": False,
            "_kw_hits": kw_hits,
        })

    results.sort(key=lambda r: r.pop("_kw_hits", 0), reverse=True)
    return results[:max_items]


def _fetch_remotive(
    keywords: str,
    location_filter: str,
    work_filter: str,
    remote_only: bool,
    max_items: int,
    egypt_friendly_only: bool = False,
) -> List[Dict[str, Any]]:
    """Fetch remote tech jobs from Remotive public API (no API key required)."""
    tokens = [t.lower() for t in re.split(r"[\s,]+", (keywords or "").strip()) if len(t) >= 2]
    headers = {"User-Agent": USER_AGENT, "Accept": "application/json"}

    raw_jobs: List[Dict[str, Any]] = []
    seen_ids = set()

    if tokens:
        try:
            resp = _http_get(
                REMOTIVE_API_URL,
                params={"search": tokens[0], "limit": 25},
                headers=headers,
                timeout=DEFAULT_TIMEOUT,
            )
            if resp.ok:
                for item in (resp.json().get("jobs") or []):
                    jid = item.get("id")
                    if jid not in seen_ids:
                        seen_ids.add(jid)
                        raw_jobs.append(item)
        except Exception:
            pass

    if len(raw_jobs) < max_items:
        resp = _http_get(
            REMOTIVE_API_URL,
            params={"category": "software-dev", "limit": 25},
            headers=headers,
            timeout=DEFAULT_TIMEOUT,
        )
        resp.raise_for_status()
        for item in (resp.json().get("jobs") or []):
            jid = item.get("id")
            if jid not in seen_ids:
                seen_ids.add(jid)
                raw_jobs.append(item)

    non_tech_exclusions = ("office assistant", "bookkeeping", "accountant", "sales manager", "recruiter", "customer support")
    egypt_remote_markers = ("worldwide", "anywhere", "emea", "mena", "africa", "egypt", "middle east", "global")
    results: List[Dict[str, Any]] = []
    for item in raw_jobs:
        title = str(item.get("title") or "").strip()
        company = str(item.get("company_name") or "").strip()
        if not title or not company or any(ex in title.lower() for ex in non_tech_exclusions):
            continue
        loc = str(item.get("candidate_required_location") or "Worldwide (Remote)").strip()
        if egypt_friendly_only and not any(m in loc.lower() for m in egypt_remote_markers):
            continue
        if not _matches_location_and_work(loc, "Remote", location_filter, work_filter, remote_only, is_remote=True):
            continue

        desc_plain = strip_html(str(item.get("description") or ""))
        if not desc_plain:
            desc_plain = f"{title} at {company}. Location: {loc}."
        tags = [str(t).strip() for t in (item.get("tags") or []) if str(t).strip()][:6]

        searchable = f"{title} {company} {' '.join(tags)} {desc_plain[:800]}".lower()
        kw_hits = sum(1 for tok in tokens if _token_in_text(tok, searchable)) if tokens else 1

        results.append({
            "external_id": f"remotive-{item.get('id', '')}",
            "job_title": title,
            "company_name": company,
            "location": loc,
            "work_mode": "Remote",
            "job_type": str(item.get("job_type") or "Full-time").replace("_", " ").title(),
            "salary": str(item.get("salary") or "").strip(),
            "tags": tags,
            "job_url": str(item.get("url") or "").strip(),
            "published_at": str(item.get("publication_date") or "")[:10],
            "job_description": desc_plain[:4500],
            "description_snippet": make_snippet(desc_plain),
            "source": "Remotive",
            "is_sample": False,
            "_kw_hits": kw_hits,
        })

    results.sort(key=lambda r: r.pop("_kw_hits", 0), reverse=True)
    return results[:max_items]


def _fetch_arbeitnow(
    keywords: str,
    location_filter: str,
    work_filter: str,
    remote_only: bool,
    max_items: int,
) -> List[Dict[str, Any]]:
    """Fetch public tech jobs from Arbeitnow public API (no API key required)."""
    resp = _http_get(
        ARBEITNOW_API_URL,
        headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
        timeout=DEFAULT_TIMEOUT,
    )
    resp.raise_for_status()
    payload = resp.json()
    raw_jobs = payload.get("data", []) if isinstance(payload, dict) else []

    tokens = [t.lower() for t in re.split(r"[\s,]+", (keywords or "").strip()) if len(t) >= 2]
    tech_signals = (
        "software", "developer", "engineer", "python", "javascript", "typescript",
        "react", "backend", "frontend", "full-stack", "fullstack", "data",
        "devops", "cloud", "machine learning", "ai", "node", "sql"
    )
    non_tech_exclusions = (
        "accountant", "buchhalter", "steuer", "sales manager", "recruiter",
        "hr ", "human resources", "marketing", "finance", "legal", "lawyer", "nurse", "pflege"
    )
    results: List[Dict[str, Any]] = []

    for item in raw_jobs:
        title = str(item.get("title") or "").strip()
        company = str(item.get("company_name") or "").strip()
        if not title or not company:
            continue

        title_lower = title.lower()
        if any(ex in title_lower for ex in non_tech_exclusions):
            continue

        is_remote = bool(item.get("remote"))
        loc = str(item.get("location") or ("Remote" if is_remote else "On-site")).strip()
        work_mode = "Remote" if is_remote else "On-site / Hybrid"
        if not _matches_location_and_work(loc, work_mode, location_filter, work_filter, remote_only, is_remote=is_remote):
            continue

        desc_plain = strip_html(str(item.get("description") or ""))
        tags = [str(t).strip() for t in (item.get("tags") or []) if str(t).strip()][:6]
        title_and_tags = f"{title} {' '.join(tags)}".lower()
        searchable = f"{title} {company} {' '.join(tags)} {desc_plain[:1000]}".lower()

        if tokens and not any(_token_in_text(tok, searchable) for tok in tokens):
            continue
        if not any(_token_in_text(sig, title_and_tags) for sig in tech_signals):
            continue

        kw_hits = sum(1 for tok in tokens if _token_in_text(tok, searchable))
        job_types = item.get("job_types") or []
        job_type = str(job_types[0]).strip().title() if job_types else "Full-time"
        created_ts = item.get("created_at")
        pub_date = ""
        if isinstance(created_ts, (int, float)) and created_ts > 0:
            pub_date = datetime.fromtimestamp(created_ts, tz=timezone.utc).strftime("%Y-%m-%d")

        results.append({
            "external_id": f"arbeitnow-{item.get('slug', '')}",
            "job_title": title,
            "company_name": company,
            "location": loc,
            "work_mode": work_mode,
            "job_type": job_type,
            "salary": "",
            "tags": tags,
            "job_url": str(item.get("url") or "").strip(),
            "published_at": pub_date,
            "job_description": (desc_plain or f"{title} at {company}")[:4500],
            "description_snippet": make_snippet(desc_plain or f"{title} at {company}"),
            "source": "Arbeitnow",
            "is_sample": False,
            "_kw_hits": kw_hits,
        })

    results.sort(key=lambda r: r.pop("_kw_hits", 0), reverse=True)
    return results[:max_items]


def _get_fallback_jobs(
    keywords: str,
    region: str,
    work_filter: str,
    location_filter: str,
    remote_only: bool,
    limit: int,
) -> List[Dict[str, Any]]:
    """Return realistic deterministic Egypt/MENA or Global sample listings for offline/blocked resilience."""
    tokens = [t.lower() for t in re.split(r"[\s,]+", (keywords or "").strip()) if len(t) >= 2]
    if region == "remote_global":
        catalog = GLOBAL_FALLBACK_CATALOG
    elif region == "all":
        catalog = EGYPT_FALLBACK_CATALOG + GLOBAL_FALLBACK_CATALOG
    else:
        catalog = EGYPT_FALLBACK_CATALOG

    filtered = []
    for item in catalog:
        is_remote = item["work_mode"].lower() == "remote"
        if not _matches_location_and_work(
            item["location"], item["work_mode"], location_filter, work_filter, remote_only, is_remote=is_remote
        ):
            continue
        copy_item = dict(item)
        copy_item["description_snippet"] = make_snippet(copy_item["job_description"])
        searchable = f"{item['job_title']} {item['company_name']} {' '.join(item['tags'])} {item['job_description']}".lower()
        kw_hits = sum(1 for tok in tokens if _token_in_text(tok, searchable)) if tokens else 1
        copy_item["_kw_hits"] = kw_hits
        filtered.append(copy_item)

    if not filtered:
        for item in catalog:
            copy_item = dict(item)
            copy_item["description_snippet"] = make_snippet(copy_item["job_description"])
            copy_item["_kw_hits"] = 0
            filtered.append(copy_item)

    filtered.sort(key=lambda x: x.pop("_kw_hits", 0), reverse=True)
    return filtered[:limit]


def _fetch_live_feed_bundle(
    clean_keywords: str,
    clean_region: str,
    clean_work: str,
    clean_location: str,
    effective_remote_only: bool,
    clean_limit: int,
) -> Dict[str, Any]:
    """Fetch, deduplicate, and assemble raw public job feeds (safe to cache across users)."""
    raw_jobs: List[Dict[str, Any]] = []
    sources_used: List[str] = []
    source_diagnostics: List[Dict[str, Any]] = []
    errors: List[str] = []
    mode = "live"
    notice = None

    def run_source(source_name: str, fn):
        try:
            fetched = fn()
            if fetched:
                raw_jobs.extend(fetched)
                sources_used.append(source_name)
                source_diagnostics.append({
                    "source": source_name,
                    "status": "ok",
                    "count": len(fetched),
                    "detail": f"{len(fetched)} live listings",
                })
                return len(fetched)
            source_diagnostics.append({
                "source": source_name,
                "status": "empty",
                "count": 0,
                "detail": "0 matches for current filter",
            })
            return 0
        except Exception as exc:
            raw_msg = str(exc).strip() or exc.__class__.__name__
            if "ProxyError" in raw_msg or "Tunnel connection failed" in raw_msg:
                err_msg = "blocked by host outbound proxy"
            elif "Read timed out" in raw_msg or "ConnectTimeout" in raw_msg:
                err_msg = "request timed out"
            else:
                err_msg = raw_msg[:80]
            errors.append(f"{source_name} ({err_msg})")
            source_diagnostics.append({
                "source": source_name,
                "status": "error",
                "count": 0,
                "detail": err_msg,
            })
            return 0

    pa_free_proxy = _is_pythonanywhere_free_proxy()

    def skip_blocked_source(source_name: str, reason: str):
        source_diagnostics.append({
            "source": source_name,
            "status": "skipped",
            "count": 0,
            "detail": reason,
        })

    if clean_region == "egypt":
        per_src = max(8, clean_limit)
        li_hits = run_source(
            "LinkedIn",
            lambda: _fetch_linkedin_guest(clean_keywords, "egypt", clean_work, clean_location, effective_remote_only, per_src),
        )
        if pa_free_proxy:
            skip_blocked_source("Wuzzuf", "skipped on host outbound proxy (use Wuzzuf quick link)")
            wz_hits = 0
        else:
            wz_hits = run_source(
                "Wuzzuf",
                lambda: _fetch_wuzzuf(clean_keywords, clean_work, clean_location, effective_remote_only, per_src),
            )
        # Supplement with Egypt/EMEA/Worldwide-eligible remote tech APIs if Remote selected OR LinkedIn/Wuzzuf rate-limited
        if clean_work == "remote" or (li_hits + wz_hits) < 4:
            sub_limit = max(6, clean_limit // 2)
            wf_remote = "remote" if clean_work == "remote" else "all"
            run_source(
                "Himalayas",
                lambda: _fetch_himalayas(clean_keywords, clean_location, wf_remote, True, sub_limit, egypt_friendly_only=True),
            )
            run_source(
                "Jobicy",
                lambda: _fetch_jobicy(clean_keywords, clean_location, wf_remote, True, sub_limit, egypt_friendly_only=True),
            )
            run_source(
                "Remotive",
                lambda: _fetch_remotive(clean_keywords, clean_location, wf_remote, True, sub_limit, egypt_friendly_only=True),
            )
    elif clean_region == "remote_global":
        per_src = max(5, (clean_limit // 3) + 2)
        run_source(
            "Remotive",
            lambda: _fetch_remotive(clean_keywords, clean_location, clean_work, True, per_src, egypt_friendly_only=False),
        )
        run_source(
            "Jobicy",
            lambda: _fetch_jobicy(clean_keywords, clean_location, clean_work, True, per_src, egypt_friendly_only=False),
        )
        run_source(
            "Himalayas",
            lambda: _fetch_himalayas(clean_keywords, clean_location, clean_work, True, per_src, egypt_friendly_only=False),
        )
        run_source(
            "Arbeitnow",
            lambda: _fetch_arbeitnow(clean_keywords, clean_location, clean_work, True, per_src),
        )
        run_source(
            "LinkedIn",
            lambda: _fetch_linkedin_guest(clean_keywords, "remote_global", "remote", clean_location, True, max(4, per_src)),
        )
    else:  # "all"
        per_src = max(4, (clean_limit // 3) + 1)
        run_source(
            "LinkedIn",
            lambda: _fetch_linkedin_guest(clean_keywords, "egypt", clean_work, clean_location, effective_remote_only, per_src),
        )
        if pa_free_proxy:
            skip_blocked_source("Wuzzuf", "skipped on host outbound proxy (use Wuzzuf quick link)")
        else:
            run_source(
                "Wuzzuf",
                lambda: _fetch_wuzzuf(clean_keywords, clean_work, clean_location, effective_remote_only, per_src),
            )
        run_source(
            "Remotive",
            lambda: _fetch_remotive(clean_keywords, clean_location, clean_work, effective_remote_only, per_src, egypt_friendly_only=False),
        )
        run_source(
            "Jobicy",
            lambda: _fetch_jobicy(clean_keywords, clean_location, clean_work, effective_remote_only, per_src, egypt_friendly_only=False),
        )
        run_source(
            "Himalayas",
            lambda: _fetch_himalayas(clean_keywords, clean_location, clean_work, effective_remote_only, per_src, egypt_friendly_only=False),
        )
        run_source(
            "Arbeitnow",
            lambda: _fetch_arbeitnow(clean_keywords, clean_location, clean_work, effective_remote_only, per_src),
        )

    if not raw_jobs:
        mode = "fallback"
        raw_jobs = _get_fallback_jobs(
            clean_keywords, clean_region, clean_work, clean_location, effective_remote_only, clean_limit
        )
        sources_used = ["Sample"]
        region_label = "Egypt / MENA" if clean_region != "remote_global" else "Global Remote"
        if errors:
            notice = f"Live sources returned no listings ({', '.join(errors)}). Showing {region_label} sample catalog."
        else:
            notice = f"No live listings matched those exact filters. Showing {region_label} sample suggestions."
    elif errors:
        notice = f"Partial feed notice: {', '.join(errors)} unavailable; showing live results from {', '.join(sources_used)}."

    # Deduplicate raw listings before caching
    seen_keys = set()
    seen_urls = set()
    deduped: List[Dict[str, Any]] = []
    for job in raw_jobs:
        dkey = _normalize_dedupe_key(job["job_title"], job["company_name"])
        durl = _clean_canonical_url(job.get("job_url") or "").rstrip("/").lower()
        if dkey in seen_keys or (durl and durl in seen_urls):
            continue
        seen_keys.add(dkey)
        if durl:
            seen_urls.add(durl)
        deduped.append(job)

    return {
        "mode": mode,
        "raw_jobs": deduped,
        "sources_used": sources_used,
        "source_diagnostics": source_diagnostics,
        "notice": notice,
    }


def discover_jobs(
    resume_text: str,
    parsed_skills: Optional[List[str]] = None,
    keywords: str = "",
    location: str = "",
    remote_only: bool = False,
    limit: int = 12,
    tracked_applications: Optional[List[Dict[str, Any]]] = None,
    force_fallback: bool = False,
    region: str = "egypt",
    work_filter: str = "all",
    target_role: str = "",
    force_refresh: bool = False,
) -> Dict[str, Any]:
    """
    Discover matching jobs across Egypt & Global public sources with a 12-minute TTL cache
    for upstream feed fetches and per-user live scoring + tracked status overlay.
    """
    clean_limit = max(3, min(24, int(limit or 12)))
    clean_region = (region or "egypt").strip().lower()
    if clean_region not in VALID_REGIONS:
        clean_region = "egypt"

    clean_work = (work_filter or "all").strip().lower()
    if clean_work not in VALID_WORK_FILTERS:
        clean_work = "all"

    effective_remote_only = bool(remote_only) or (clean_work == "remote") or (clean_region == "remote_global")

    clean_keywords = (keywords or "").strip()
    if not clean_keywords:
        clean_keywords = suggest_search_profile(
            resume_text, parsed_skills, target_role=target_role
        )["default_keywords"]
    clean_location = (location or "").strip()

    cached = False
    cache_age_seconds = 0

    if force_fallback:
        region_label = "Egypt / MENA" if clean_region != "remote_global" else "Global Remote"
        bundle = {
            "mode": "fallback",
            "raw_jobs": _get_fallback_jobs(
                clean_keywords, clean_region, clean_work, clean_location, effective_remote_only, clean_limit
            ),
            "sources_used": ["Sample"],
            "source_diagnostics": [],
            "notice": f"Showing deterministic {region_label} sample listings (offline/demo mode requested).",
        }
    else:
        cache_key = (
            clean_keywords.lower(),
            clean_region,
            clean_work,
            clean_location.lower(),
            effective_remote_only,
            clean_limit,
        )
        hit = None if force_refresh else _get_cached_feed(cache_key)
        if hit is not None:
            bundle, cache_age_seconds = hit
            cached = True
        else:
            bundle = _fetch_live_feed_bundle(
                clean_keywords=clean_keywords,
                clean_region=clean_region,
                clean_work=clean_work,
                clean_location=clean_location,
                effective_remote_only=effective_remote_only,
                clean_limit=clean_limit,
            )
            _set_cached_feed(cache_key, bundle)

    mode = bundle["mode"]
    raw_jobs = bundle["raw_jobs"]
    sources_used = list(bundle["sources_used"])
    source_diagnostics = list(bundle["source_diagnostics"])
    notice = bundle["notice"]

    # Build lookup sets for this user's already-tracked applications in SQLite
    tracked_by_url: Dict[str, int] = {}
    tracked_by_key: Dict[str, int] = {}
    for app_row in (tracked_applications or []):
        aid = app_row.get("id")
        url_val = _clean_canonical_url(app_row.get("job_url") or "").rstrip("/").lower()
        if url_val:
            tracked_by_url[url_val] = aid
        key_val = _normalize_dedupe_key(app_row.get("job_title", ""), app_row.get("company_name", ""))
        if key_val != "::":
            tracked_by_key[key_val] = aid

    # Score every listing dynamically against this user's active Master Resume
    scored_jobs: List[Dict[str, Any]] = []
    for job in raw_jobs:
        dkey = _normalize_dedupe_key(job["job_title"], job["company_name"])
        durl = _clean_canonical_url(job.get("job_url") or "").rstrip("/").lower()

        score_info = score_resume_match(
            resume_text=resume_text,
            job_title=job["job_title"],
            job_description=job.get("job_description", ""),
            extra_tags=job.get("tags", []),
            parsed_skills=parsed_skills,
        )

        tracked_id = tracked_by_url.get(durl) or tracked_by_key.get(dkey)

        scored_jobs.append({
            **job,
            "match_score": score_info["match_score"],
            "skills_matched": score_info["skills_matched"],
            "skills_missing": score_info["skills_missing"],
            "is_tracked": tracked_id is not None,
            "tracked_application_id": tracked_id,
        })

    # Balanced selection across active sources when >1 source returned results, then sort by match score
    scored_jobs.sort(key=lambda j: j["match_score"], reverse=True)
    if len(sources_used) > 1 and len(scored_jobs) > clean_limit:
        by_src: Dict[str, List[Dict[str, Any]]] = {}
        for j in scored_jobs:
            by_src.setdefault(j["source"], []).append(j)
        selected: List[Dict[str, Any]] = []
        idx = 0
        while len(selected) < clean_limit:
            added = False
            for src in sources_used:
                bucket = by_src.get(src) or []
                if idx < len(bucket):
                    selected.append(bucket[idx])
                    added = True
                    if len(selected) >= clean_limit:
                        break
            if not added:
                break
            idx += 1
        selected.sort(key=lambda j: j["match_score"], reverse=True)
        scored_jobs = selected
    else:
        scored_jobs = scored_jobs[:clean_limit]

    source_counts: Dict[str, int] = {}
    for job in scored_jobs:
        src = job.get("source", "Other")
        source_counts[src] = source_counts.get(src, 0) + 1

    final_sources = list(source_counts.keys())

    return {
        "status": "success",
        "mode": mode,
        "cached": cached,
        "cache_age_seconds": cache_age_seconds,
        "cache_ttl_seconds": CACHE_TTL_SECONDS,
        "region": clean_region,
        "work_filter": clean_work,
        "keywords": clean_keywords,
        "location": clean_location,
        "remote_only": effective_remote_only,
        "sources_used": final_sources,
        "source_counts": source_counts,
        "source_diagnostics": source_diagnostics,
        "total": len(scored_jobs),
        "notice": notice,
        "quick_links": build_quick_launch_links(
            clean_keywords,
            location=clean_location,
            remote_only=effective_remote_only,
            region=clean_region,
            work_filter=clean_work,
        ),
        "jobs": scored_jobs,
    }
