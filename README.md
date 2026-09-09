<div align="center">
  <img src="extension/icon.png" width="120" alt="HireWire Logo" />
</div>

# HireWire - AI Job Hunter & Cover Letter Generator

#### Video Demo: <https://drive.google.com/file/d/1rDE4sNTu5JmqkgRp5Syd-KKjvKL8X4Ul/view?usp=sharing>

---

## 1. Description

**HireWire** is a dual-component, full-stack career acceleration platform designed to eliminate the friction, fatigue, and generic nature of modern technical job applications. In today's competitive job market, candidates often spend hours manually parsing dense job postings, identifying qualification alignments, and agonizing over drafting bespoke cover letters that resonate with hiring teams.

HireWire streamlines this workflow through an integrated **Chrome Extension (Manifest V3)** coupled with a high-performance **Python/Flask Backend API and Web Dashboard**.

### Frictionless Onboarding & Ingestion
A key pillar of HireWire is its zero-friction onboarding architecture. Users never need to format or manually copy-paste raw text into obscure forms. Upon launching the extension for the first time, if no profile exists, the extension automatically transitions into an **Onboarding State** where users can drag and drop their Master Resume (PDF, TXT, or Markdown) directly inside the popup. The backend's document parsing engine automatically extracts the raw text and indexes technical competencies into the candidate's persistent profile. Alternatively, candidates can manage and update multiple credentials via a drag-and-drop dropzone on the web dashboard.

### Real-Time Qualification Scoring & Tailored Cover Letters
When a candidate navigates to any job listing on LinkedIn (or other supported job platforms), they can trigger an evaluation with a single click:
1. The extension's content scraper extracts the job title, company name, location, and complete job description directly from the DOM.
2. The payload is securely transmitted to the local Flask backend, where an LLM orchestration layer powered by Google Gemini evaluates the candidate’s indexed Master Resume against the extracted role requirements.
3. In seconds, the system computes an objective **Match Score (0–100%)**, categorizes verified technical competencies into **Matched Qualifications** versus **Target Skill Gaps**, and generates a tailored, articulate, 3-paragraph **Cover Letter** that highlights the candidate's actual accomplishments in direct alignment with the company's stated technical mission.
4. Every analyzed job is automatically saved to a local SQLite database and synchronized with a modern Web Command Center, allowing candidates to track application statuses, edit generated letters, manage applications in bulk, and dynamically customize their candidate profile.

---

## 2. Tech Stack

- **Frontend Browser Extension**: HTML5, CSS3, Vanilla JavaScript (ES6+), Chrome Extensions API (Manifest V3: Content Scripts, Active Tab Messaging, Host Permissions).
- **Web UI & Styling**: Tailwind CSS, Inter Typeface, Monochromatic Linear/Raycast Design System (Flat Slate Surfaces, Hairline Borders, CSS Custom Properties, SVG Radial Micro-Animations).
- **Backend Server & REST API**: Python 3, Flask, Flask-CORS (Cross-Origin Resource Sharing), Python-Dotenv.
- **Document Text Parsing**: PyPDF2 (in-memory binary stream extraction with defensive text decoding fallbacks).
- **Database Layer**: SQLite3 with row factories (`sqlite3.Row`), foreign key integrity constraints, indexed queries.
- **Artificial Intelligence Layer**: Google Gemini API (`gemini-3.6-flash`) with structured JSON schema enforcement, recruiter prompt engineering, and deterministic heuristic fallback modeling.

---

## 3. File Structure & Component Breakdown

```text
CS50/Project/
├── README.md                      # Comprehensive project documentation & user guide
├── icon.png                       # Primary application brand icon asset
├── backend/
│   ├── .env                       # Environment configuration (API keys, ports, secrets)
│   ├── .env.example               # Template for environment configuration
│   ├── app.py                     # Main Flask application, routing, error handling, bulk delete, file parsing
│   ├── database.py                # SQLite connection pool, query execution helpers, auto-initialization
│   ├── jobhunter.db               # SQLite relational database storage
│   ├── requirements.txt           # Python dependencies manifest (Flask, PyPDF2, Gemini SDK)
│   ├── schema.sql                 # Relational database schema, table definitions, and initial seed data
│   ├── services/
│   │   ├── __init__.py            # Package initialization marker
│   │   └── ai_service.py          # Google Gemini LLM integration, prompt engineering, fallback simulation
│   ├── static/
│   │   └── css/
│   │       └── style.css          # Custom styling enhancements
│   └── templates/
│       ├── layout.html            # Base Jinja2 layout with navigation bar, profile modal, and extension guide
│       ├── dashboard.html         # Main command center: analytics metrics, pipeline tabs, bulk delete, application table
│       ├── detail.html            # Application detail: skills gap diagnostics, job details, cover letter editor
│       └── resume.html            # Master resume management with interactive drag-and-drop file dropzone
└── extension/
    ├── icon.png                   # Extension toolbar and web store brand icon (16x16, 48x48, 128x128)
    ├── DSC_72971.jpg              # Developer profile headshot for in-extension showcase
    ├── manifest.json              # Chrome Manifest V3 configuration, permissions, content script rules, icons
    ├── content.js                 # DOM scraper targeting LinkedIn job layouts with universal semantic fallback
    ├── popup.html                 # Extension popup interface with multi-state views (Onboarding, Idle, Loading, Results, Developer, Error)
    ├── popup.css                  # Monochromatic Linear/Raycast design system, circular gauge, and micro-interactions
    └── popup.js                   # Popup controller: onboarding upload, developer info modal, tab messaging, API requests
```

### Component Roles

- **`backend/app.py`**: The primary entry point for the backend service. It initializes Flask, loads environment variables, configures CORS for extension origin access, manages database teardowns, and registers both dashboard views (`/`, `/application/<id>`, `/resume`) and API endpoints (`/api/analyze`, `/api/resume/upload`, `/api/applications/bulk-delete`, `/profile/update`, `/api/health`, `/api/status`, `/api/applications`). It integrates PDF/text parsing logic (`extract_text_from_file`, `extract_skills`) to handle document uploads, features custom Jinja2 date filters, dynamically injects user context (`current_user`, `user_initials`), and provides secure, parameterized bulk application deletion.
- **`backend/services/ai_service.py`**: The core AI analysis service. It constructs an executive career strategist system prompt that instructs the LLM to perform a strict gap analysis and draft a tailored 3-paragraph narrative. It utilizes structured JSON response modes (`response_mime_type: application/json`) and contains an intelligent fallback analyzer to maintain continuous operation if network or quota limitations occur.
- **`backend/database.py` & `schema.sql`**: The data persistence layer. `schema.sql` defines normalized tables for `users`, `resumes`, and `applications` with cascade deletes and indexed foreign keys. `database.py` manages connections within Flask's request context (`g.db`), provides `query_db()` and `execute_db()` utility functions, and features a standalone initialization runner.
- **`extension/content.js`**: Injected into web pages to scrape job posting metadata. It features cascading DOM selectors tailored specifically to LinkedIn's varying desktop layouts (standard view, split-pane search view, collections) alongside a universal semantic parser that inspects `<article>`, `<main>`, and header tags on alternative job boards.
- **`extension/popup.html` & `popup.js`**: The extension's client interface. `popup.html` defines six distinct view states: `#state-onboarding` (direct resume upload), `#state-idle` (target analysis trigger), `#state-loading` (shimmer indicator), `#state-results` (score gauge and cover letter), `#state-developer` (interactive profile showcase), and `#state-error`. `popup.js` detects whether a resume is configured, handles in-popup `FormData` file uploads to `/api/resume/upload`, toggles the developer info view, queries active tabs, coordinates with `content.js`, makes asynchronous requests to Flask, animates the radial SVG match score gauge, and interfaces with the Clipboard API.
- **`backend/templates/` (`layout.html`, `dashboard.html`, `detail.html`, `resume.html`)**: The responsive web application dashboard. Styled using Tailwind CSS to match the extension's monochromatic slate aesthetic, these templates offer status filtering, real-time client-side search, an in-browser cover letter editor, a dynamic Profile modal for immediate candidate metadata customization, master and row-level checkboxes for batch application deletions, and a drag-and-drop resume upload dropzone.

---

## 4. Design Choices & Engineering Decisions

### 1. Monochromatic "Linear / Raycast" Design Language
Rather than relying on generic AI styling with loud gradients and oversaturated accent colors, HireWire adopts an understated, precision-engineered visual system inspired by modern developer platforms like Linear, Raycast, and Vercel:
- **Surface Contrast**: Built on deep monochromatic slate backgrounds (`#0B0E14`) paired with elevated dark card surfaces (`#121620`).
- **Hairline Precision**: Clean 1px borders (`rgba(255, 255, 255, 0.06)`) define structural boundaries without visual clutter.
- **High-Contrast Solid Action Controls**: Replaced glowing gradient buttons with crisp, solid-contrast interactive elements (`#F8FAFC` on `#090D16`), providing definitive click affordances and subtle 1px hover lifts.
- **Hairline Data Visualizations**: The circular match score indicator uses a clean 5px stroke geometry with precision trigonometric SVG `stroke-dashoffset` animations.
- **Tight Typography Tracking**: Tight letter-spacing (`-0.01em` to `-0.02em`) on Inter typography ensures compact legibility across both the 380px extension window and desktop views.

### 2. Multi-Channel Resume Ingestion & Resilient Stream Parsing
To eliminate the friction of manual data entry, the platform implements a unified document parsing endpoint (`POST /api/resume/upload`):
- **In-Memory Binary Parsing**: Uses `PyPDF2` with `io.BytesIO` streams to extract textual content from uploaded PDF resumes without writing temporary files to disk, preserving security and execution speed.
- **Defensive Fallback Decoding**: If a PDF stream contains non-standard encodings or corrupt headers, the parser automatically falls back to raw UTF-8 string decoding to prevent request aborts.
- **Automated Skill Indexing**: Once text is parsed, a heuristic keyword extraction pipeline catalogs core programming languages, frameworks, cloud tools, and architectural patterns, instantly indexing them into SQLite.
- **Dual-Surface Availability**: Uploads can be performed directly inside the extension popup during initial onboarding or through the dashboard dropzone at any point.

### 3. Resilient Dual-Engine AI Architecture (Gemini LLM + Heuristic Fallback)
A major engineering priority when integrating third-party AI APIs into production workflows is handling unexpected network failures, quota limitations, or model deprecations without degrading the user experience. To ensure total availability, `ai_service.py` was architected with a **Graceful Fallback Simulation Engine**:
- When a valid `GEMINI_API_KEY` is present, the application invokes Google Gemini (`gemini-3.6-flash`) with strict JSON schema constraints.
- If the API key is absent, expired, or rate-limited, the system automatically activates an internal heuristic analyzer that computes keyword overlap, extracts skill tags, and drafts an authentic cover letter using the candidate's actual credentials. This guarantees continuous operational readiness without application failure.

### 4. Dynamic Candidate Profiles & Parameterized Bulk Deletions
To ensure high usability as a candidate's pipeline scales to dozens or hundreds of positions:
- **Dynamic Context Injection**: Through Flask's `@app.context_processor`, the active candidate profile (`current_user`, `user_initials`) is globally accessible across all views, eliminating redundant database calls and enabling dynamic name updates without restarting the application.
- **Interactive Profile Modal**: Candidates can click their avatar at any time to open a backdrop-blurred modal and edit their identity, updating cover letter attribution in real time.
- **SQL-Injection-Safe Bulk Delete**: The dashboard incorporates a master checkbox with tri-state logic (checked, unchecked, indeterminate) coupled with row-level checkboxes. When multiple applications are selected, an asynchronous bulk deletion request is dispatched to `POST /api/applications/bulk-delete`. The backend dynamically creates parameterized SQL placeholders (`WHERE user_id = ? AND id IN (?, ?, ...)`) guaranteeing immunity against SQL injection while sanitizing every target ID.

### 5. Standard SQLite with Dict-Mapped Row Factories
While complex ORMs can introduce substantial configuration overhead, we selected Python’s standard library **`sqlite3`** augmented with `sqlite3.Row` and foreign key PRAGMA enforcement:
- **Portability**: Ensures zero external binary compilation dependencies across Windows, macOS, and Linux.
- **Dictionary Access & Serialization**: `sqlite3.Row` allows columns to be accessed by attribute name and converted directly into standard Python dictionaries via `dict(row)`, simplifying JSON API serialization.
- **Transaction Safety**: Standard SQLite provides reliable transaction boundaries (`commit`/`rollback`), guaranteeing data integrity across concurrent extension requests.

### 6. Manifest V3 Security Compliance & Self-Contained Extension Styling
Manifest V3 enforces a strict Content Security Policy (CSP) that prohibits executing remotely hosted JavaScript. To deliver a modern dark-mode UI inside the extension without violating CSP or requiring an intrusive build pipeline, a hybrid architecture was designed:
- External CDN stylesheet links provide base utilities.
- A custom, standalone stylesheet (`extension/popup.css`) delivers the complete visual system: dark surface themes, custom micro-scrollbars, SVG circular progress gauge trigonometry, and CSS custom properties. This ensures the extension renders smoothly at 60 FPS and remains fully compliant with Chrome Web Store security guidelines.

### 7. Dynamic DOM Scraper with Universal Fallbacks
Modern web applications frequently update or obfuscate their DOM hierarchies. Rather than relying on a single static query selector, `content.js` evaluates an array of prioritized selector queries for each field (e.g., checking `.job-details-jobs-unified-top-card__job-title`, `h1.t-24`, and semantic `h1` tags in sequence). If none of the specialized LinkedIn selectors match, the scraper engages a universal heuristic algorithm that inspects OpenGraph metadata, `<article>` tags, and paragraph density. This enables the extension to work reliably across different LinkedIn layouts and standard job boards like Indeed, Greenhouse, or Lever.

---

## 5. Setup & Installation Guide

### Prerequisites
- Python 3.10+ installed
- Google Chrome browser

### 1. Backend Setup
1. Navigate to the backend directory:
   ```bash
   cd backend
   ```
2. Install the required Python packages:
   ```bash
   python -m pip install -r requirements.txt
   ```
3. Initialize the SQLite database and seed data:
   ```bash
   python database.py
   ```
4. Verify your `.env` file contains your configuration:
   ```env
   FLASK_APP=app.py
   FLASK_ENV=development
   FLASK_DEBUG=1
   SECRET_KEY=super-secret-key-cs50-2026
   GEMINI_API_KEY=your_gemini_api_key_here
   DATABASE_PATH=jobhunter.db
   ```
5. Start the Flask server:
   ```bash
   python app.py
   ```
   The backend API and web dashboard will be available at `http://127.0.0.1:5000`.

### 2. Chrome Extension Setup
1. Open Google Chrome and navigate to `chrome://extensions/`.
2. Enable **Developer mode** using the toggle in the top-right corner.
3. Click the **Load unpacked** button in the top-left corner.
4. Select the `CS50/Project/extension/` folder from this repository.
5. Pin the **HireWire** extension to your browser toolbar.

### 3. Usage Workflow
1. Click the **HireWire** extension icon on your browser toolbar.
2. If opening for the first time, drop or select your Master Resume (PDF or TXT) in the **Onboarding State**. The extension will automatically parse and save your credentials.
3. Visit any job posting on LinkedIn (or other job platforms).
4. Click **Analyze Job Posting** in the extension popup.
5. View your instant **Match Score (%)**, matched qualifications, and tailored cover letter.
6. Click **Copy** to copy the letter to your clipboard, or click **Open in Dashboard** to view detailed gap diagnostics, edit generated letters, manage applications in bulk, or update your candidate profile.
7. Click the **Dev Info** button in the extension header or footer to view creator credentials, background, and social links.

---

## 6. About the Developer

**Kareem Mas3ud**  
*Electrical & Communications Engineer | AI & Full-Stack Developer*

- **Academic Honors**: Dual Degree Scholar at The British University in Egypt (BUE) & London South Bank University (LSBU).
- **Leadership & Fellowships**: Vice Chair of IEEE BUE & COP31 UNDP Fellow.
- **Focus Areas**: Architecting AI-driven systems, scalable real-time dashboards, cloud microservices, and bridging hardware instrumentation with intelligent software solutions.
- **Email**: [kareemmas3ud@ieee.org](mailto:kareemmas3ud@ieee.org)
- **LinkedIn**: [linkedin.com/in/kareemmasoud](https://linkedin.com/in/kareemmasoud)