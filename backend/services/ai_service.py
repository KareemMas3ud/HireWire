"""
AI Service layer for Job Analysis and Cover Letter Generation using Google Gemini.
CS50x Final Project
"""

import json
import os
import re
import warnings
from typing import Dict, Any

warnings.filterwarnings("ignore", category=FutureWarning)

# Attempt import of Google Generative AI
try:
    import google.generativeai as genai
    GENAI_AVAILABLE = True
except ImportError:
    GENAI_AVAILABLE = False


def clean_json_response(raw_text: str) -> str:
    """
    Cleans markdown code fences and extraneous whitespace from LLM response.
    Ensures strict JSON parseability.
    """
    cleaned = raw_text.strip()
    # Strip markdown code fences if present
    if cleaned.startswith("```"):
        # Match ```json ... ``` or ``` ... ```
        pattern = r"^```(?:json)?\s*([\s\S]*?)\s*```$"
        match = re.search(pattern, cleaned, re.IGNORECASE)
        if match:
            cleaned = match.group(1).strip()
    return cleaned


def analyze_job_and_generate_cover_letter(
    resume_text: str,
    job_title: str,
    company_name: str,
    job_description: str
) -> Dict[str, Any]:
    """
    Core AI analysis routine:
    1. Compares master resume against target job description.
    2. Calculates an objective match score (0 - 100).
    3. Categorizes matched vs. missing skills.
    4. Drafts an engaging, tailored 3-paragraph cover letter.
    """
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    model_name = os.getenv("GEMINI_MODEL", "gemini-3.6-flash")

    # If no valid API key is configured or set to placeholder, use intelligent simulation mode
    is_placeholder = (not api_key) or ("your_gemini_api_key" in api_key.lower())
    if is_placeholder or not GENAI_AVAILABLE:
        print("[!] GEMINI_API_KEY not found or placeholder detected. Operating in high-fidelity simulation mode.")
        return _fallback_simulation_analysis(resume_text, job_title, company_name, job_description)

    # Configure Gemini API
    try:
        genai.configure(api_key=api_key)
        model = genai.GenerativeModel(
            model_name=model_name,
            generation_config={
                "response_mime_type": "application/json",
                "temperature": 0.4,
            }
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

        response = model.generate_content(prompt)
        raw_text = response.text
        cleaned_json = clean_json_response(raw_text)
        data = json.loads(cleaned_json)

        # Validate and sanitize fields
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
            "is_mock": False
        }

    except Exception as e:
        print(f"[!] Gemini API execution encountered an error: {e}")
        print("[*] Falling back to structured heuristic analysis to preserve user workflow.")
        fallback = _fallback_simulation_analysis(resume_text, job_title, company_name, job_description)
        fallback["api_notice"] = f"Generated via fallback due to API error: {str(e)}"
        return fallback


def _fallback_simulation_analysis(
    resume_text: str,
    job_title: str,
    company_name: str,
    job_description: str
) -> Dict[str, Any]:
    """
    Intelligent heuristic fallback analyzer.
    Performs deterministic keyword extraction & synthesis if the API key is not yet set or offline.
    """
    # Common industry tech keywords pool
    known_tech = [
        "Python", "JavaScript", "TypeScript", "Flask", "Django", "FastAPI",
        "React", "Vue", "Node.js", "Express", "SQL", "SQLite", "PostgreSQL",
        "MySQL", "Redis", "Docker", "Kubernetes", "AWS", "GCP", "Azure",
        "Git", "REST APIs", "GraphQL", "Tailwind CSS", "Bootstrap", "HTML5",
        "CSS3", "CI/CD", "Machine Learning", "Microservices", "Agile"
    ]

    resume_lower = resume_text.lower()
    job_lower = job_description.lower()

    # Extract matched and missing
    matched = []
    missing = []

    for tech in known_tech:
        tech_in_job = tech.lower() in job_lower
        tech_in_resume = tech.lower() in resume_lower

        if tech_in_job and tech_in_resume:
            matched.append(tech)
        elif tech_in_job and not tech_in_resume:
            missing.append(tech)

    # If job description didn't match standard keywords, grab some general matches from resume
    if not matched:
        matched = [tech for tech in known_tech if tech.lower() in resume_lower][:6]
    if not missing:
        missing = ["System Architecture", "Cloud Orchestration", "Cross-functional Leadership"]

    # Compute a realistic score
    total_detected = len(matched) + len(missing)
    if total_detected > 0:
        ratio = len(matched) / total_detected
        score = int(55 + (ratio * 40))  # Scale between 55% and 95%
    else:
        score = 82

    # Extract candidate name if available on line 1
    first_line = resume_text.strip().split("\n")[0]
    candidate_name = first_line.split("|")[0].strip() if "|" in first_line else "Alex Mercer"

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
        "is_mock": True
    }
