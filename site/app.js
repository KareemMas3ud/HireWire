/**
 * Interactive Preview Tabs, Copy chrome://extensions helper,
 * and centralized public Web App / GitHub Release configuration for HireWire.
 */

const HIREWIRE_CONFIG = {
  appUrl: "https://kareemhirewire.pythonanywhere.com",
  extensionZipUrl:
    "https://github.com/KareemMas3ud/HireWire/releases/download/v1.0.0/hirewire-chrome-extension-v1.0.0.zip",
  githubRepoUrl: "https://github.com/KareemMas3ud/HireWire",
};

const FEATURE_PREVIEWS = {
  dashboard: {
    url: "hirewire.kareemmas3ud.me / Applications",
    badge: "Pipeline Command Center",
    title: "Track every role, score, and status in one place",
    description:
      "Review match alignment across your entire pipeline without messy spreadsheets. Combine status tabs, match score tiers, live search, and instant sorting.",
    points: [
      "Filter by Strong (80%+), Good (60–79%), or Low (<60%) match scores",
      "Sort ascending or descending by match score or newest date",
      "Edit tailored cover letters and update statuses inline",
    ],
    image: "assets/dashboard.png",
    alt: "HireWire Application Command Center Dashboard",
  },
  discover: {
    url: "hirewire.kareemmas3ud.me / Discover Jobs",
    badge: "Egypt + Global Live Feeds",
    title: "Auto-discover roles scored against your resume",
    description:
      "Search Egypt and global public tech feeds in one click. Every opening is deduplicated, cached for 12 minutes to prevent rate limits, and ranked against your active skills.",
    points: [
      "Egypt default via LinkedIn Public Guest Search + best-effort Wuzzuf",
      "Global remote feeds via Remotive, Jobicy, Himalayas & Arbeitnow",
      "One-click Track Job with duplicate protection & offline Egypt fallback",
    ],
    image: "assets/discover-jobs.png",
    alt: "HireWire Discover Jobs Egypt & Global Search",
  },
  resume: {
    url: "hirewire.kareemmas3ud.me / Master Resume",
    badge: "PDF Upload + Manual Builder",
    title: "Keep your Master Resume sharp without re-uploading",
    description:
      "Drop a PDF, TXT, or Markdown resume—or add skills, target role focus, projects, experience, and certifications directly. Every edit feeds scoring immediately.",
    points: [
      "Add or remove individual skill tags in one click",
      "Manage structured Experience, Project, Education & Certification entries",
      "Manual additions stay preserved whenever you upload a new CV file",
    ],
    image: "assets/resume-manager.png",
    alt: "HireWire Master Resume Manager and Manual Entries",
  },
  extension: {
    url: "linkedin.com/jobs/view/... · Manifest V3 Popup",
    badge: "1-Click Chrome Extension",
    title: "Analyze any job posting without leaving the tab",
    description:
      "Open a job listing on LinkedIn or another career portal, click the HireWire toolbar icon, and receive an instant match gauge, skill breakdown, and cover letter.",
    points: [
      "Connects to hirewire.kareemmas3ud.me or localhost:5000 via Settings",
      "Per-user account sign-in or personal API token authentication",
      "Works free in Heuristic Mode or with your own BYOK Gemini key",
    ],
    image: "assets/extension-popup.png",
    alt: "HireWire Chrome Extension Popup Live Overlay",
  },
};

function selectPreviewTab(key) {
  const data = FEATURE_PREVIEWS[key];
  if (!data) return;

  document.querySelectorAll(".preview-tab").forEach((btn) => {
    const active = btn.getAttribute("data-preview") === key;
    btn.classList.toggle("active", active);
    btn.setAttribute("aria-selected", active ? "true" : "false");
  });

  const urlEl = document.getElementById("preview-window-url");
  const badgeEl = document.getElementById("preview-window-badge");
  const titleEl = document.getElementById("preview-title");
  const descEl = document.getElementById("preview-desc");
  const pointsEl = document.getElementById("preview-points");
  const imgEl = document.getElementById("preview-img");

  if (urlEl) urlEl.textContent = data.url;
  if (badgeEl) badgeEl.textContent = data.badge;
  if (titleEl) titleEl.textContent = data.title;
  if (descEl) descEl.textContent = data.description;
  if (imgEl) {
    imgEl.src = data.image;
    imgEl.alt = data.alt;
  }
  if (pointsEl) {
    pointsEl.innerHTML = data.points
      .map(
        (pt) => `
        <li>
          <span class="point-check" aria-hidden="true">
            <svg width="11" height="11" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"><path d="M20 6 9 17l-5-5"/></svg>
          </span>
          <span>${pt}</span>
        </li>`
      )
      .join("");
  }
}

async function copyChromeExtensionsUrl(btn) {
  const target = "chrome://extensions";
  let copied = false;
  try {
    if (navigator.clipboard && navigator.clipboard.writeText) {
      await navigator.clipboard.writeText(target);
      copied = true;
    }
  } catch (_) {}

  if (!copied) {
    try {
      const ta = document.createElement("textarea");
      ta.value = target;
      ta.setAttribute("readonly", "");
      ta.style.position = "fixed";
      ta.style.opacity = "0";
      document.body.appendChild(ta);
      ta.select();
      copied = document.execCommand("copy");
      document.body.removeChild(ta);
    } catch (_) {}
  }

  if (copied) {
    const label = btn.querySelector("[data-copy-label]");
    btn.classList.add("copied");
    if (label) label.textContent = "Copied!";
    setTimeout(() => {
      btn.classList.remove("copied");
      if (label) label.textContent = "Copy URL";
    }, 2200);
  } else {
    window.prompt("Copy this Chrome URL:", target);
  }
}

document.addEventListener("DOMContentLoaded", () => {
  // Bind centralized URLs to all launch/download links
  document.querySelectorAll("[data-app-link]").forEach((el) => {
    el.setAttribute("href", HIREWIRE_CONFIG.appUrl);
  });
  document.querySelectorAll("[data-zip-link]").forEach((el) => {
    el.setAttribute("href", HIREWIRE_CONFIG.extensionZipUrl);
  });

  // Wire interactive feature preview tabs
  const tabs = Array.from(document.querySelectorAll(".preview-tab"));
  tabs.forEach((btn, index) => {
    btn.addEventListener("click", () => selectPreviewTab(btn.getAttribute("data-preview")));
    btn.addEventListener("keydown", (e) => {
      if (e.key === "ArrowRight") {
        const next = tabs[(index + 1) % tabs.length];
        next.focus();
        selectPreviewTab(next.getAttribute("data-preview"));
      } else if (e.key === "ArrowLeft") {
        const prev = tabs[(index - 1 + tabs.length) % tabs.length];
        prev.focus();
        selectPreviewTab(prev.getAttribute("data-preview"));
      }
    });
  });

  // Wire Copy chrome://extensions buttons
  document.querySelectorAll("[data-copy-chrome]").forEach((btn) => {
    btn.addEventListener("click", () => copyChromeExtensionsUrl(btn));
  });

  selectPreviewTab("dashboard");
});
