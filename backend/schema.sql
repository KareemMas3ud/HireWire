-- ==============================================================================
-- AI Job Hunter & Cover Letter Generator - Database Schema
-- CS50x Final Project
-- ==============================================================================

DROP TABLE IF EXISTS applications;
DROP TABLE IF EXISTS resumes;
DROP TABLE IF EXISTS users;

-- 1. Users Profile & Auth Table
CREATE TABLE users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    full_name TEXT NOT NULL,
    name TEXT,
    email TEXT UNIQUE NOT NULL,
    password_hash TEXT,
    encrypted_gemini_key TEXT,
    api_token TEXT UNIQUE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- 2. Master Resume Table
CREATE TABLE resumes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    title TEXT DEFAULT 'Master Resume',
    raw_content TEXT NOT NULL,
    parsed_skills TEXT, -- JSON array of detected skills
    manual_profile TEXT DEFAULT '{}', -- JSON object: target_role, summary, manual_skills, removed_skills, entries
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);

-- 3. Job Applications & AI Analyses Table
CREATE TABLE applications (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    job_title TEXT NOT NULL,
    company_name TEXT NOT NULL,
    job_url TEXT,
    job_description TEXT NOT NULL,
    match_score INTEGER NOT NULL DEFAULT 0,
    skills_matched TEXT,  -- JSON string array, e.g. ["Python", "Flask"]
    skills_missing TEXT,  -- JSON string array, e.g. ["Kubernetes", "AWS"]
    cover_letter TEXT NOT NULL,
    status TEXT CHECK(status IN ('Saved', 'Applied', 'Interviewing', 'Offer', 'Rejected')) DEFAULT 'Saved',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);

-- Indexes for performance
CREATE INDEX idx_applications_user_id ON applications(user_id);
CREATE INDEX idx_applications_status ON applications(status);
CREATE INDEX idx_resumes_user_id ON resumes(user_id);

-- ==============================================================================
-- Initial Seed Data
-- ==============================================================================

INSERT INTO users (id, full_name, name, email)
VALUES (1, 'Alex Mercer', 'Alex Mercer', 'alex.mercer@example.com');

INSERT INTO resumes (id, user_id, title, raw_content, parsed_skills)
VALUES (
    1,
    1,
    'Full-Stack Software Engineer Resume',
    'Alex Mercer | Software Engineer | alex.mercer@example.com | San Francisco, CA

SUMMARY
Versatile Full-Stack Engineer with 3+ years of experience building modern web applications, RESTful APIs, and scalable database systems. Proficient in Python, JavaScript, Flask, React, and relational database modeling. Passionate about AI-assisted workflows and intuitive UX design.

TECHNICAL SKILLS
- Languages: Python, JavaScript (ES6+), TypeScript, SQL, HTML5, CSS3
- Frameworks & Libraries: Flask, Django, React, Node.js, Express, Tailwind CSS, Bootstrap
- Databases & Tools: SQLite, PostgreSQL, Redis, Git, GitHub Actions, Docker, Postman
- Concepts: RESTful API Design, Microservices, CI/CD, Responsive Design, MVC Architecture

EXPERIENCE
Software Engineer - Apex Technologies (2022 - Present)
- Architected and delivered high-throughput Flask REST APIs serving 50k+ daily requests with <80ms response times.
- Redesigned user onboarding flow with React and Tailwind CSS, improving user conversion rates by 28%.
- Optimized complex SQL queries in PostgreSQL, reducing query latency by 45%.

Associate Developer - ByteWave Labs (2021 - 2022)
- Built interactive client dashboard modules using modern vanilla JavaScript and modular CSS.
- Developed automated data collection scrapers with Python and BeautifulSoup to aggregate market signals.

EDUCATION
B.S. in Computer Science - Tech University (2017 - 2021)',
    '["Python", "JavaScript", "TypeScript", "SQL", "HTML5", "CSS3", "Flask", "Django", "React", "Node.js", "Express", "Tailwind CSS", "Bootstrap", "SQLite", "PostgreSQL", "Redis", "Git", "Docker", "RESTful API Design", "Responsive Design"]'
);

INSERT INTO applications (
    id,
    user_id,
    job_title,
    company_name,
    job_url,
    job_description,
    match_score,
    skills_matched,
    skills_missing,
    cover_letter,
    status
) VALUES (
    1,
    1,
    'Full Stack Python Engineer',
    'Stripe',
    'https://www.linkedin.com/jobs/view/123456789',
    'We are looking for a Full Stack Python Engineer to build payment automation pipelines. Requirements: Python, Flask or Django, JavaScript/React, SQL, Docker, and experience building clean REST APIs.',
    92,
    '["Python", "Flask", "JavaScript", "React", "SQL", "Docker", "REST APIs"]',
    '["Payment Gateways", "High-Volume Message Queues"]',
    'Dear Stripe Hiring Team,

I am writing to express my strong enthusiasm for the Full Stack Python Engineer position at Stripe. Having spent the last three years designing robust Flask-based microservices and reactive user interfaces, I have long admired Stripe''s legendary developer experience and engineering standards.

At Apex Technologies, I architected high-performance REST APIs serving over 50,000 requests daily with sub-80ms latencies, while partnering closely with frontend engineers to build streamlined onboarding experiences using React and Tailwind CSS. My deep technical foundation in Python, relational SQL databases, and containerized Docker environments closely mirrors the core stack your team utilizes to empower global commerce.

I would welcome the opportunity to discuss how my hands-on full-stack engineering experience and dedication to developer-centric products can contribute to Stripe''s mission. Thank you for your time and consideration.

Sincerely,
Alex Mercer',
    'Saved'
);
