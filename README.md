<div align="center">
  <img src="icon.png" width="76" alt="HireWire Interlock H Icon" />
  <h1>HireWire</h1>
  <p><strong>Discover, Score &amp; Tailor Job Applications with AI and a Manifest V3 Chrome Extension</strong></p>
  <p><em>Harvard CS50x Final Project · Built by <a href="https://kareemmas3ud.me/">Kareem Mas3ud</a></em></p>

  <p>
    <a href="https://www.python.org/"><img src="https://img.shields.io/badge/Python-3.10%2B-3776AB?style=flat-square&logo=python&logoColor=white" alt="Python 3.10+" /></a>
    <a href="https://flask.palletsprojects.com/"><img src="https://img.shields.io/badge/Flask-3.x-090D16?style=flat-square&logo=flask&logoColor=white" alt="Flask" /></a>
    <a href="https://www.sqlite.org/"><img src="https://img.shields.io/badge/SQLite-3-003B57?style=flat-square&logo=sqlite&logoColor=white" alt="SQLite" /></a>
    <a href="https://developer.chrome.com/docs/extensions/develop/migrate/what-is-mv3"><img src="https://img.shields.io/badge/Chrome%20Extension-Manifest%20V3-4285F4?style=flat-square&logo=googlechrome&logoColor=white" alt="Chrome Manifest V3" /></a>
    <a href="https://ai.google.dev/"><img src="https://img.shields.io/badge/Google%20Gemini-AI%20%2B%20Fallback-059669?style=flat-square&logo=googlegemini&logoColor=white" alt="Google Gemini API" /></a>
    <a href="https://kareemmas3ud.me/"><img src="https://img.shields.io/badge/Portfolio-kareemmas3ud.me-6366F1?style=flat-square" alt="Developer Portfolio" /></a>
  </p>

  <p>
    <a href="https://hirewire.kareemmas3ud.me"><strong>🌐 Live Site &amp; Install Guide</strong></a>
    &nbsp;·&nbsp;
    <a href="https://github.com/KareemMas3ud/HireWire/releases/download/v1.0.0/hirewire-chrome-extension-v1.0.0.zip"><strong>⬇ Download Extension (.zip)</strong></a>
    &nbsp;·&nbsp;
    <a href="https://drive.google.com/file/d/1rDE4sNTu5JmqkgRp5Syd-KKjvKL8X4Ul/view?usp=sharing"><strong>▶ Video Demo</strong></a>
    &nbsp;·&nbsp;
    <a href="#screenshots-gallery"><strong>Screenshots</strong></a>
    &nbsp;·&nbsp;
    <a href="#getting-started"><strong>Self-Host</strong></a>
  </p>

  <br />

  <img src="docs/assets/hirewire-showcase-16x9.png" alt="HireWire — Web Command Center & Chrome Extension Showcase" width="100%" />
</div>

---

## Overview

**HireWire** combines a local **Flask + SQLite Web Command Center** with a **Chrome Extension (Manifest V3)** to streamline technical job hunting from discovery to application tracking. Upload your Master Resume once, discover live matching tech roles or scrape any job posting directly in Chrome, inspect objective qualification scores and skill gaps, edit tailored three-paragraph cover letters, and manage your pipeline in one local dark-mode workspace.

### Key Features

- **Egypt-Focused & Global Discover Jobs (`/discover`)** — Defaults to **Egypt** with region (`Egypt`, `Remote (Global / MENA)`, `All Regions`) and city/work-mode (`All`, `Cairo`, `Remote`, `Hybrid`) selectors, a live **Source Filter** strip (`All`, `LinkedIn`, `Wuzzuf`, `Remotive`, `Jobicy`, `Himalayas`, `Arbeitnow`, or `Sample` in fallback mode), a **12-minute TTL feed cache** (with **Force Refresh**) to prevent upstream rate limits, and clearly labeled **Egypt / MENA** and global offline sample catalogs. Supports one-click **Track Job** (with duplicate prevention) plus pre-filled quick-launch links for **LinkedIn Jobs** and **Wuzzuf**.
- **Multi-User Auth & Per-User BYOK Gemini Keys** — Isolated SQLite accounts (`Sign Up`, `Log In`, `Log Out`, `werkzeug.security` password hashing, secure session cookies, and per-user Chrome Extension Bearer tokens). Each user can optionally bring their own free Google AI Studio Gemini API key (**BYOK**)—encrypted at rest with `cryptography.fernet`, masked as `••••abcd` in UI/API responses, and testable/clearable anytime—or stay in free deterministic **Heuristic Mode** with zero API key required.
- **Application Command Center (`/`) & Detail Studio (`/application/<id>`)** — Monitor total applications, average match fit, active pipeline counts, and indexed resume skills. Filter by status (`Saved`, `Applied`, `Interviewing`, `Offer`, `Rejected`), **Match Score tier** (`All Scores`, `Strong (80%+)`, `Good (60–79%)`, `Low (<60%)`), and live keyword search, sort by **Newest** or **Match Score (High → Low / Low → High)**, update statuses inline, bulk-delete selected rows via parameterized SQL, inspect radial match gauges, and edit or copy generated cover letters.
- **Master Resume Manager (`/resume`) — Uploads & Manual Editing** — Drag and drop `.PDF`, `.TXT`, or `.MD` resumes (`PyPDF2` in-memory extraction with UTF-8 fallback) **or** manually add/remove individual skill tags, configure a **Target Role & Summary**, and add/edit/remove structured **Experience, Project, Education, and Certification** entries stored persistently in SQLite. All manual updates merge automatically into match scoring and Discover Jobs suggestions.
- **Self-Contained Chrome Extension (Manifest V3)** — Available as a ready-to-install `.zip` in [GitHub Releases (`v1.0.0`)](https://github.com/KareemMas3ud/HireWire/releases/tag/v1.0.0) with a 60-second install guide at [hirewire.kareemmas3ud.me](https://hirewire.kareemmas3ud.me/#install). Connects to `https://hirewire.kareemmas3ud.me` by default or `http://127.0.0.1:5000` via popup Settings using per-user Bearer token authentication.

---

## Screenshots Gallery

### Application Command Center (`/`)
Track analyzed roles, average qualification fit, active pipeline counts, composed status/match-score/search filters, score sorting, inline status dropdowns, and batch actions from one workspace.

![HireWire Application Command Center Dashboard](docs/screenshots/dashboard.png)

### Discover Jobs (`/discover`)
Defaults to Egypt with region and city/work-mode selectors, a live source filter strip (`LinkedIn`, `Wuzzuf`, `Remotive`, `Arbeitnow`, or `Sample` fallback), resume-powered match scoring, one-click tracking, and LinkedIn Jobs / Wuzzuf quick-launch links.

![HireWire Discover Jobs Auto-Search](docs/screenshots/discover-jobs.png)

### Application Detail & Cover Letter Studio (`/application/<id>`)
Inspect the radial match gauge, matched qualifications vs. missing skill gaps, full job description, and live-editable cover letter with word count and clipboard copy.

![HireWire Application Detail and Cover Letter Editor](docs/screenshots/application-detail.png)

### Master Resume Manager (`/resume`)
Add or remove individual skill tags, configure target role and summary highlights, manage structured manual entries (`Experience`, `Project`, `Education`, `Certification`), import `.PDF`/`.TXT`/`.MD` resumes via drag-and-drop, or refine base resume text with automatic skill merging.

![HireWire Master Resume Manager](docs/screenshots/resume-manager.png)

### Chrome Extension Live Overlay
Analyze any active job listing directly from Chrome's toolbar to get an instant radial match score, skill breakdown, and copy-ready cover letter.

![HireWire Chrome Extension Popup Overlay](docs/screenshots/extension-popup.png)

### Chrome Extension Multi-State Workflow
Active tab detection, live match scoring and cover letter results, and built-in developer profile with portfolio links.

![HireWire Chrome Extension Workflow States](docs/screenshots/extension-workflow.png)

### Developer Attribution & Profile Modal
Accessible from both the web app footer/navbar and the Chrome Extension popup.

![HireWire Developer Profile Modal](docs/screenshots/developer-info.png)

---

## Architecture & Tech Stack

```mermaid
flowchart LR
    subgraph Browser["Google Chrome (Manifest V3)"]
        JobPage["Job Listing DOM<br/>(LinkedIn / Job Boards)"] -->|SCRAPE_JOB| Content["content.js<br/>DOM Scraper"]
        Content --> Popup["popup.html / popup.js<br/>Self-Contained Dark UI"]
    end

    subgraph Backend["Local Flask Backend (127.0.0.1:5000)"]
        API["app.py<br/>REST API &amp; Jinja2 Views"]
        Parser["PyPDF2 Stream Parser<br/>&amp; Skill Indexer"]
        Discover["job_discovery_service.py<br/>LinkedIn Guest · Wuzzuf ·<br/>Remotive · Arbeitnow · Fallback"]
        AI["ai_service.py<br/>Gemini JSON Mode +<br/>Heuristic Fallback"]
        DB[("SQLite3<br/>jobhunter.db<br/>users · resumes · applications")]
    end

    Popup -->|"GET /api/status<br/>POST /api/resume/upload<br/>POST /api/analyze"| API
    WebUI["Web Dashboard<br/>(/, /discover, /application/&lt;id&gt;, /resume)"] <--> API
    API --> Parser
    API --> Discover
    API --> AI
    Discover -.->|"Public Feeds (Zero Login)"| JobFeeds["LinkedIn Guest · Wuzzuf ·<br/>Remotive · Arbeitnow"]
    Discover --> AI
    AI -.->|"Optional API Key"| Gemini["Google Gemini API"]
    Parser --> DB
    API <--> DB
```

### Core Stack

| Layer | Technologies |
| :--- | :--- |
| **Chrome Extension** | Manifest V3, Vanilla ES6+ JavaScript, HTML5, Self-Contained Dark CSS (`popup.css`), Active Tab & Scripting APIs |
| **Web Dashboard UI** | Jinja2 Templates, Tailwind CSS, Inter Typography, Custom Dark Slate Design System (`style.css`), Interlock H SVG/PNG Brand Kit |
| **Backend & API** | Python 3.10+, Flask, Flask-CORS, `werkzeug.security`, `cryptography` (Fernet BYOK), `python-dotenv`, `requests`, `beautifulsoup4`, `PyPDF2` |
| **Job Discovery** | Best-effort public **LinkedIn Guest Search** & **Wuzzuf Search** (Egypt default, zero credentials) + **Remotive**, **Jobicy**, **Himalayas** & **Arbeitnow** public JSON APIs + 12-min TTL cache + Egypt/MENA & Global fallback catalogs |
| **AI & BYOK Layer** | Per-user encrypted BYOK `google-generativeai` (default `gemini-3.6-flash`) + built-in word-boundary heuristic match scorer & cover letter generator (zero API key required) |
| **Public Site & Hosting** | Static landing site + 60-second install guide in `site/` on Vercel (`https://hirewire.kareemmas3ud.me`) with `/api/*` rewrite proxy to PythonAnywhere Free Tier WSGI backend |
| **Database** | SQLite3 (`sqlite3.Row`, foreign key `PRAGMA` enforcement, additive schema migration, isolated multi-user `users`, `resumes`, and `applications` tables) |

### Key REST Endpoints

| Method | Endpoint | Purpose |
| :--- | :--- | :--- |
| `GET` | `/api/health` | Healthcheck for the Chrome Extension |
| `GET` | `/api/status` | Database status, active user, resume configuration, and application count |
| `POST` | `/api/resume/upload` | Multipart `.pdf`, `.txt`, or `.md` resume parsing while preserving manual additions |
| `POST` | `/api/resume/skills` | Add or remove individual indexed skills on the active Master Resume |
| `POST` | `/api/resume/profile` | Save manual target role and summary highlights synced to Discover & AI scoring |
| `POST / DELETE` | `/api/resume/entries` | Add, update, or remove structured manual entries (`Experience`, `Project`, `Education`, `Certification`) |
| `POST` | `/api/analyze` | Scores a scraped job posting against the merged resume, drafts a cover letter, and saves it to SQLite |
| `GET / POST` | `/api/discover/search` | Queries Egypt/global public feeds (or offline sample fallback), deduplicates, and scores roles |
| `POST` | `/api/discover/track` | Saves a discovered job to the tracker with duplicate prevention & cover letter drafting |
| `POST` | `/api/auth/login` & `/api/auth/signup` | JSON authentication returning a per-user Chrome Extension Bearer API token |
| `GET / POST / DELETE` | `/api/account/ai-key` & `/api/account/ai-key/test` | Save (Fernet-encrypted), test, inspect masked status, or clear your personal BYOK Gemini key |
| `GET / POST` | `/api/account/token` & `/api/account/token/rotate` | Retrieve or regenerate your personal Chrome Extension API token |
| `GET` | `/api/applications` | Lists tracked applications as JSON |
| `POST` | `/api/applications/bulk-delete` | Parameterized batch deletion by `application_ids` |

---

## Getting Started

### Prerequisites

- **Python 3.10+**
- **Google Chrome** (for loading the Manifest V3 extension)
- *(Optional)* A **Google Gemini API key** — HireWire runs cleanly in deterministic heuristic fallback mode without an API key.

### 1. Clone & Install Dependencies

```bash
git clone https://github.com/KareemMas3ud/HireWire.git
cd HireWire/backend
```

Create and activate a virtual environment:

```bash
# macOS / Linux
python3 -m venv .venv
source .venv/bin/activate

# Windows (PowerShell)
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

Install Python packages:

```bash
pip install -r requirements.txt
```

### 2. Configure Environment Variables

Copy the template and configure `backend/.env`:

```bash
# macOS / Linux
cp .env.example .env

# Windows (PowerShell)
Copy-Item .env.example .env
```

```env
FLASK_APP=app.py
FLASK_ENV=development
FLASK_DEBUG=1
PORT=5000
HIREWIRE_ENV=development
SECRET_KEY=change-this-to-a-random-secret

# HireWire uses BYOK (Bring Your Own Key) per user inside Web Account Settings.
# Leave out personal API keys from .env — built-in Heuristic Mode works out of the box.
GEMINI_MODEL=gemini-3.6-flash

DATABASE_PATH=jobhunter.db
```

### 3. Initialize the Database & Start Flask

```bash
python database.py
python app.py
```

Open **`http://127.0.0.1:5000`** in your browser.

### 4. Load the Chrome Extension (Unpacked)

1. Download **`hirewire-chrome-extension-v1.0.0.zip`** from [GitHub Releases](https://github.com/KareemMas3ud/HireWire/releases/tag/v1.0.0) and extract it (or use the local `extension/` folder directly).
2. Open Google Chrome and go to `chrome://extensions/`.
3. Toggle **Developer mode** on in the top-right corner.
4. Click **Load unpacked** and select the extracted folder (or `extension/`).
5. Pin **HireWire** to your toolbar, open the popup, sign in (switch to **Local (127.0.0.1)** in popup Settings if running locally), and click **Analyze Job Posting** on any job page.

---

## Project Structure

```text
HireWire/
├── README.md                              # Project documentation & setup guide
├── icon.png                               # 512x512 Interlock H application icon
├── docs/
│   ├── assets/
│   │   ├── hirewire-showcase-16x9.png     # 1920x1080 portfolio & repository showcase banner
│   │   └── brand/                         # Production Interlock H SVG mark, lockups & mono variants
│   └── screenshots/
│       ├── dashboard.png                  # Application Command Center
│       ├── discover-jobs.png              # Discover Jobs live auto-search & scoring
│       ├── application-detail.png         # Match breakdown, radial gauge & cover letter editor
│       ├── resume-manager.png             # Master Resume & PDF/TXT/MD dropzone
│       ├── extension-popup.png            # Chrome Extension Results overlay on a job listing
│       ├── extension-workflow.png         # Idle, Results & Developer extension states
│       └── developer-info.png             # Web Developer Profile modal
├── backend/
│   ├── .env.example                       # Environment configuration template (no shared Gemini key)
│   ├── app.py                             # Flask routes, multi-user auth, BYOK API, Discover & resume endpoints
│   ├── wsgi.py                            # PythonAnywhere WSGI entry point
│   ├── database.py                        # SQLite connection helpers & additive schema migration
│   ├── schema.sql                         # Relational schema (users, resumes, applications) & seed
│   ├── requirements.txt                   # Python dependencies (incl. cryptography & beautifulsoup4)
│   ├── services/
│   │   ├── __init__.py
│   │   ├── ai_service.py                  # BYOK Gemini JSON orchestration & shared heuristic scorer
│   │   ├── job_discovery_service.py       # Egypt/global feeds (LinkedIn, Wuzzuf, Remotive, Jobicy, Himalayas, Arbeitnow) + 12m cache
│   │   └── security_service.py            # Fernet BYOK key encryption, masking & Bearer API tokens
│   ├── static/
│   │   ├── css/style.css                  # Precision dark-slate UI stylesheet
│   │   ├── developer.jpg                  # Web-optimized developer avatar
│   │   ├── favicon.ico / .png / .svg      # Multi-format browser favicons
│   │   └── icon.png / icon.svg            # Navbar brand marks
│   └── templates/
│       ├── layout.html                    # Base layout, navbar, BYOK Account Settings & developer footer
│       ├── auth_login.html / auth_signup.html  # Multi-user authentication views
│       ├── dashboard.html                 # Application Command Center (Match Score filter & sort)
│       ├── discover.html                  # Discover Jobs search, source filters & Force Refresh UI
│       ├── detail.html                    # Role diagnostics & cover letter editor
│       └── resume.html                    # Master Resume manager, manual entries & upload dropzone
├── site/                                  # Elaris-style public landing page & 60-second install guide (Vercel)
│   ├── index.html                         # Landing page, interactive previews, install guide & FAQ
│   ├── styles.css                         # Dark-slate editorial stylesheet
│   ├── app.js                             # Interactive preview tabs & Copy chrome://extensions helper
│   ├── vercel.json                        # /api/* rewrite proxy to PythonAnywhere backend
│   └── assets/                            # Self-contained Interlock H brand icons & UI previews
└── extension/
    ├── manifest.json                      # Manifest V3 config (storage + hirewire.kareemmas3ud.me & localhost)
    ├── content.js                         # LinkedIn + universal semantic DOM scraper
    ├── popup.html                         # Multi-state popup (Auth, Onboarding, Idle, Results, Settings, Dev Info)
    ├── popup.css                          # Self-contained dark-slate extension stylesheet
    ├── popup.js                           # Cloud/Local server toggle, Bearer token auth & Flask API bridge
    ├── icon-16.png / icon-48.png / icon-128.png / icon.png
    └── DSC_72971.jpg                      # Developer headshot for Dev Info state
```

---

## About the Developer

**Kareem Mas3ud**  
*Electrical & Communications Engineer | AI & Full-Stack Developer*

- **Portfolio:** [kareemmas3ud.me](https://kareemmas3ud.me/)
- **Academic Honors:** Dual Degree Scholar at The British University in Egypt (BUE) & London South Bank University (LSBU)
- **Leadership & Fellowships:** Vice Chair of IEEE BUE & COP31 UNDP Fellow
- **Focus Areas:** AI-driven systems, real-time web dashboards, cloud microservices, and bridging hardware instrumentation with intelligent software
- **Links:** [Portfolio](https://kareemmas3ud.me/) · [LinkedIn](https://www.linkedin.com/in/kareemmasoud) · [GitHub](https://github.com/KareemMas3ud/HireWire) · [Email](mailto:kareemmas3ud@ieee.org)
