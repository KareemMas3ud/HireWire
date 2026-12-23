<div align="center">
  <img src="icon.png" width="76" alt="HireWire Icon" />
  <h1>HireWire</h1>
  <p><strong>AI Job Match Scoring, Skills Gap Diagnostics &amp; Tailored Cover Letter Studio</strong></p>
  <p><em>Harvard CS50x Final Project — Full-Stack Flask Command Center &amp; Chrome Extension (Manifest V3)</em></p>

  <p>
    <a href="https://www.python.org/"><img src="https://img.shields.io/badge/Python-3.10%2B-3776AB?style=flat-square&logo=python&logoColor=white" alt="Python 3.10+" /></a>
    <a href="https://flask.palletsprojects.com/"><img src="https://img.shields.io/badge/Flask-3.x-090D16?style=flat-square&logo=flask&logoColor=white" alt="Flask" /></a>
    <a href="https://www.sqlite.org/"><img src="https://img.shields.io/badge/SQLite-3-003B57?style=flat-square&logo=sqlite&logoColor=white" alt="SQLite" /></a>
    <a href="https://developer.chrome.com/docs/extensions/develop/migrate/what-is-mv3"><img src="https://img.shields.io/badge/Chrome%20Extension-Manifest%20V3-4285F4?style=flat-square&logo=googlechrome&logoColor=white" alt="Chrome Manifest V3" /></a>
    <a href="https://ai.google.dev/"><img src="https://img.shields.io/badge/Google%20Gemini-AI%20%2B%20Fallback-10B981?style=flat-square&logo=googlegemini&logoColor=white" alt="Google Gemini API" /></a>
    <a href="https://tailwindcss.com/"><img src="https://img.shields.io/badge/Tailwind%20CSS-Dark%20UI-06B6D4?style=flat-square&logo=tailwindcss&logoColor=white" alt="Tailwind CSS" /></a>
  </p>

  <p>
    <a href="https://drive.google.com/file/d/1rDE4sNTu5JmqkgRp5Syd-KKjvKL8X4Ul/view?usp=sharing"><strong>▶ Watch Video Demo</strong></a>
    &nbsp;·&nbsp;
    <a href="#screenshots-gallery"><strong>Screenshots</strong></a>
    &nbsp;·&nbsp;
    <a href="#architecture--tech-stack"><strong>Architecture</strong></a>
    &nbsp;·&nbsp;
    <a href="#getting-started"><strong>Getting Started</strong></a>
  </p>

  <br />

  <img src="docs/assets/hirewire-showcase-16x9.png" alt="HireWire — Web Command Center & Chrome Extension Showcase" width="100%" />
</div>

---

## Overview

**HireWire** pairs a **Chrome Extension (Manifest V3)** with a local **Flask + SQLite Web Dashboard** to turn slow, repetitive job applications into a single-click workflow. While browsing job listings on LinkedIn (or general job boards), HireWire scrapes the role requirements directly from the page, scores them against your indexed Master Resume, surfaces matched qualifications and target skill gaps, drafts a tailored three-paragraph cover letter, and saves everything into a searchable application pipeline.

### Key Features

- **Frictionless Resume Onboarding & Parsing** — Upload a `.PDF`, `.TXT`, or `.MD` Master Resume directly inside the Chrome extension's onboarding state or via the dashboard drag-and-drop uploader. `PyPDF2` extracts text in memory (with UTF-8 fallback decoding) and automatically indexes technical skills into SQLite.
- **One-Click DOM Job Scraping** — `extension/content.js` uses prioritized LinkedIn DOM selectors alongside a universal semantic fallback (`<article>`, `<main>`, OpenGraph metadata, and paragraph extraction) to capture job title, company, location, URL, and full description across job portals.
- **AI Qualification Scoring & Tailored Cover Letters** — Powered by Google Gemini (`google-generativeai`) with structured JSON output (`response_mime_type: application/json`) to return a `0–100%` match score, matched skills, missing skill gaps, and a bespoke three-paragraph cover letter.
- **Built-In Heuristic Fallback Mode** — If `GEMINI_API_KEY` is omitted, set to a placeholder, or hits a network/API error, `backend/services/ai_service.py` automatically falls back to a deterministic keyword-matching and cover-letter synthesis engine so the app remains 100% usable offline.
- **Web Application Command Center** — Track total applications, average match score, active pipeline momentum, and indexed resume skills. Filter by status (`Saved`, `Applied`, `Interviewing`, `Offer`, `Rejected`), search roles/companies in real time, edit and copy generated cover letters, update your candidate profile via modal, and remove entries individually or via parameterized bulk deletion.
- **Multi-State Extension Popup** — Linear/Raycast-inspired dark interface (`extension/popup.html`) featuring six structured states: **Onboarding**, **Idle**, **Loading**, **Results** (with animated SVG radial score gauge), **Developer Info**, and **Error**.

---

## Screenshots Gallery

### Application Command Center (`/`)
Track analyzed roles, average qualification fit, active pipeline counts, status filters, inline status dropdowns, and batch actions from one dark-mode dashboard.

![HireWire Application Command Center Dashboard](docs/screenshots/dashboard.png)

### Application Detail, AI Skills Gap Analysis & Cover Letter Editor (`/application/<id>`)
Inspect matched qualifications vs. missing skill gaps alongside the scraped job description, edit the generated cover letter in place, copy it to the clipboard, or persist revisions to SQLite.

![HireWire Application Detail and Cover Letter Editor](docs/screenshots/application-detail.png)

### Master Resume Manager (`/resume`)
View all indexed technical skills, import a `.PDF`, `.TXT`, or `.MD` resume via drag-and-drop, or refine your raw master resume text and re-index skills on save.

![HireWire Master Resume Manager](docs/screenshots/resume-manager.png)

### Chrome Extension Live Overlay
Analyze any active job listing directly in the browser toolbar to get an instant radial match score, skill breakdown, and copy-ready cover letter—then jump straight to the web dashboard.

![HireWire Chrome Extension Popup on Job Listing](docs/screenshots/extension-popup.png)

### Extension Multi-State Workflow
Guided progression from initial resume onboarding (`#state-onboarding`) to active tab detection (`#state-idle`) and live AI analysis (`#state-results`).

![HireWire Chrome Extension Multi-State Workflow](docs/screenshots/extension-workflow.png)

---

## Architecture & Tech Stack

HireWire runs locally with a clean separation between browser scraping, REST orchestration, AI/fallback scoring, and relational storage:

```mermaid
flowchart LR
    subgraph Browser["Google Chrome (Manifest V3)"]
        JobPage["Job Listing DOM<br/>(LinkedIn / Job Boards)"] -->|SCRAPE_JOB| Content["content.js<br/>DOM Scraper"]
        Content --> Popup["popup.html / popup.js<br/>Multi-State Popup UI"]
    end

    subgraph Backend["Local Flask Backend (127.0.0.1:5000)"]
        API["app.py<br/>REST API + Jinja2 Views"]
        Parser["PyPDF2 Stream Parser<br/>& Skill Indexer"]
        AI["services/ai_service.py<br/>Gemini JSON Mode +<br/>Heuristic Fallback"]
        DB[("SQLite3<br/>jobhunter.db<br/>users · resumes · applications")]
    end

    Popup -->|"GET /api/status<br/>POST /api/resume/upload<br/>POST /api/analyze"| API
    WebUI["Web Dashboard<br/>(/, /application/&lt;id&gt;, /resume)"] <--> API
    API --> Parser
    API --> AI
    AI -.->|"Optional API Key"| Gemini["Google Gemini API"]
    Parser --> DB
    API <--> DB
```

### Core Stack

| Layer | Technologies |
| :--- | :--- |
| **Chrome Extension** | Manifest V3, Vanilla ES6+ JavaScript, HTML5, Custom Dark CSS (`popup.css`), Active Tab & Scripting APIs |
| **Web Dashboard UI** | Jinja2 Templates, Tailwind CSS, Inter Typography, Monochromatic Slate Design System |
| **Backend & API** | Python 3.10+, Flask, Flask-CORS, `python-dotenv`, `PyPDF2` |
| **AI & Fallback Layer** | `google-generativeai` (structured JSON output, default `gemini-3.6-flash`) + deterministic heuristic fallback |
| **Database** | SQLite3 (`sqlite3.Row`, foreign key `PRAGMA` enforcement, indexed `users`, `resumes`, and `applications` tables) |

### Key API Endpoints

| Method | Endpoint | Purpose |
| :--- | :--- | :--- |
| `GET` | `/api/health` | Lightweight healthcheck for the Chrome extension |
| `GET` | `/api/status` | Database status, active user, resume configuration, and application count |
| `POST` | `/api/resume/upload` | Multipart `.pdf`, `.txt`, or `.md` resume parsing and skill indexing |
| `POST` | `/api/analyze` | Runs Gemini AI (or heuristic fallback) match scoring & saves the application |
| `GET` | `/api/applications` | Returns saved applications as JSON |
| `POST` | `/api/applications/bulk-delete` | Parameterized batch deletion by `application_ids` |

---

## Getting Started

### Prerequisites

- **Python 3.10+**
- **Google Chrome** (for loading the Manifest V3 extension)
- *(Optional)* A **Google Gemini API key** — HireWire runs out of the box in heuristic fallback mode even without an API key.

### 1. Clone & Set Up the Backend

```bash
git clone https://github.com/KareemMas3ud/HireWire.git
cd HireWire/backend
```

Create and activate an isolated Python virtual environment:

```bash
# macOS / Linux
python3 -m venv .venv
source .venv/bin/activate

# Windows (PowerShell)
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

Install Python dependencies:

```bash
pip install -r requirements.txt
```

### 2. Configure Environment Variables

Copy the example environment file and add your settings:

```bash
# macOS / Linux
cp .env.example .env

# Windows (PowerShell)
Copy-Item .env.example .env
```

Edit `backend/.env`:

```env
FLASK_APP=app.py
FLASK_ENV=development
FLASK_DEBUG=1
PORT=5000
SECRET_KEY=change-this-to-a-random-secret

# Optional: leave as placeholder to use the built-in heuristic fallback mode
GEMINI_API_KEY=your_gemini_api_key_here
GEMINI_MODEL=gemini-3.6-flash

DATABASE_PATH=jobhunter.db
```

### 3. Initialize the Database & Run the Server

```bash
python database.py
python app.py
```

The Flask backend and web dashboard will be live at **`http://127.0.0.1:5000`**.

### 4. Load the Chrome Extension (Unpacked)

1. Open Google Chrome and navigate to `chrome://extensions/`.
2. Toggle **Developer mode** on (top-right corner).
3. Click **Load unpacked** and select the `extension/` folder from this repository.
4. Pin **HireWire** to your Chrome toolbar.
5. Open any job listing on LinkedIn (or another job board), click the **HireWire** icon, and press **Analyze Job Posting**.

---

## Project Structure

```text
HireWire/
├── README.md                          # Project documentation & setup guide
├── icon.png                           # Application brand icon
├── docs/
│   ├── assets/
│   │   └── hirewire-showcase-16x9.png # 1920x1080 portfolio & repository showcase banner
│   └── screenshots/
│       ├── dashboard.png              # Main Application Command Center
│       ├── application-detail.png     # Skills gap diagnostics & cover letter editor
│       ├── resume-manager.png         # Master Resume & drag-and-drop uploader
│       ├── extension-popup.png        # Extension results overlay on a job listing
│       └── extension-workflow.png     # Onboarding, Idle & Results extension states
├── backend/
│   ├── .env.example                   # Environment configuration template
│   ├── app.py                         # Flask routes, REST API, resume upload & bulk delete
│   ├── database.py                    # SQLite connection management & query helpers
│   ├── schema.sql                     # Relational schema (users, resumes, applications) & seed
│   ├── requirements.txt               # Python dependencies
│   ├── services/
│   │   ├── __init__.py
│   │   └── ai_service.py              # Gemini LLM orchestration & heuristic fallback engine
│   ├── static/
│   │   ├── css/style.css
│   │   └── icon.png
│   └── templates/
│       ├── layout.html                # Base layout, navigation, profile & extension modals
│       ├── dashboard.html             # Command center KPIs, filters & applications table
│       ├── detail.html                # Role diagnostics & interactive cover letter editor
│       └── resume.html                # Indexed skills, dropzone & resume text editor
└── extension/
    ├── manifest.json                  # Chrome Extension Manifest V3 configuration
    ├── content.js                     # LinkedIn + universal semantic job scraper
    ├── popup.html                     # Multi-state extension popup markup
    ├── popup.css                      # Linear/Raycast-inspired dark theme & radial gauge CSS
    ├── popup.js                       # Extension controller, uploads & backend API bridge
    └── icon.png                       # Toolbar & extension icon
```

---

## About the Developer

**Kareem Mas3ud**  
*Electrical & Communications Engineer | AI & Full-Stack Developer*

- **Academic Honors**: Dual Degree Scholar at The British University in Egypt (BUE) & London South Bank University (LSBU)
- **Leadership & Fellowships**: Vice Chair of IEEE BUE & COP31 UNDP Fellow
- **Focus Areas**: AI-driven systems, real-time web dashboards, cloud microservices, and bridging hardware instrumentation with intelligent software
- **Contact**: [kareemmas3ud@ieee.org](mailto:kareemmas3ud@ieee.org) · [LinkedIn](https://linkedin.com/in/kareemmasoud)
