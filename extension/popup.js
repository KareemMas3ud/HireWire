/**
 * Popup Script for HireWire - Linear / Raycast Style
 * Handles UI state transitions, onboarding file upload, tab communication, developer profile, and API orchestration.
 */

const BACKEND_URL = "http://127.0.0.1:5000";

// State Containers
const stateOnboarding = document.getElementById("state-onboarding");
const stateIdle = document.getElementById("state-idle");
const stateLoading = document.getElementById("state-loading");
const stateResults = document.getElementById("state-results");
const stateDeveloper = document.getElementById("state-developer");
const stateError = document.getElementById("state-error");

// Header Elements
const statusBadge = document.getElementById("status-badge");
const statusText = document.getElementById("status-text");
const btnShowDeveloper = document.getElementById("btn-show-developer");
const btnFooterDev = document.getElementById("btn-footer-dev");

// Target Elements
const domainBadge = document.getElementById("domain-badge");
const pageTitlePreview = document.getElementById("page-title-preview");

// Resume Overview Elements
const resumeProfileName = document.getElementById("resume-profile-name");
const resumeSkillsCount = document.getElementById("resume-skills-count");
const btnReplaceResume = document.getElementById("btn-replace-resume");

// Onboarding Elements
const onboardingDropzone = document.getElementById("onboarding-dropzone");
const onboardingFileInput = document.getElementById("onboarding-file-input");
const btnOnboardingSelect = document.getElementById("btn-onboarding-select");
const onboardingLabel = document.getElementById("onboarding-label");
const onboardingSub = document.getElementById("onboarding-sub");

// Action Buttons
const btnAnalyze = document.getElementById("btn-analyze");
const btnOpenDashboard = document.getElementById("btn-open-dashboard");
const btnResultsDashboard = document.getElementById("btn-results-dashboard");
const btnCopyLetter = document.getElementById("btn-copy-letter");
const btnReset = document.getElementById("btn-reset");
const btnErrorRetry = document.getElementById("btn-error-retry");
const btnDeveloperBack = document.getElementById("btn-developer-back");
const btnDevLinkedin = document.getElementById("btn-dev-linkedin");

// Dynamic Steps & Error
const loadingStep = document.getElementById("loading-step");
const errorMessageText = document.getElementById("error-message-text");

// Result Elements
const resultJobTitle = document.getElementById("result-job-title");
const resultCompany = document.getElementById("result-company");
const resultScoreNumber = document.getElementById("result-score-number");
const resultMatchBadge = document.getElementById("result-match-badge");
const scoreRing = document.getElementById("score-ring");
const matchedSkillsContainer = document.getElementById("matched-skills-container");
const missingSkillsContainer = document.getElementById("missing-skills-container");
const resultCoverLetter = document.getElementById("result-cover-letter");

let currentActiveTab = null;
let currentGeneratedLetter = "";
let previousState = "idle";
let currentState = "idle";

// ==============================================================================
// State Switcher
// ==============================================================================

function switchState(state) {
  if (state !== "developer") {
    previousState = state;
  }
  currentState = state;

  stateOnboarding.classList.add("hidden");
  stateIdle.classList.add("hidden");
  stateLoading.classList.add("hidden");
  stateResults.classList.add("hidden");
  stateDeveloper.classList.add("hidden");
  stateError.classList.add("hidden");

  if (state === "onboarding") stateOnboarding.classList.remove("hidden");
  else if (state === "idle") stateIdle.classList.remove("hidden");
  else if (state === "loading") stateLoading.classList.remove("hidden");
  else if (state === "results") stateResults.classList.remove("hidden");
  else if (state === "developer") stateDeveloper.classList.remove("hidden");
  else if (state === "error") stateError.classList.remove("hidden");
}

// ==============================================================================
// Backend Diagnostics & Status Check
// ==============================================================================

async function checkBackendAndResume() {
  try {
    const response = await fetch(`${BACKEND_URL}/api/status`, {
      method: "GET",
      headers: { "Accept": "application/json" }
    });

    if (response.ok) {
      const data = await response.json();
      statusBadge.className = "header-status online";
      statusText.textContent = "API Ready";

      if (data.resume_status && data.resume_status.configured) {
        resumeProfileName.textContent = data.resume_status.resume_title || "Master Resume Active";
        resumeSkillsCount.textContent = `${data.resume_status.skills_count} skills indexed`;
        switchState("idle");
      } else {
        switchState("onboarding");
      }
      return true;
    }
  } catch (err) {
    statusBadge.className = "header-status offline";
    statusText.textContent = "Offline";
    return false;
  }
  return false;
}

// ==============================================================================
// Active Tab Detection
// ==============================================================================

async function initTabContext() {
  try {
    const tabs = await chrome.tabs.query({ active: true, currentWindow: true });
    if (tabs && tabs.length > 0) {
      currentActiveTab = tabs[0];
      const url = new URL(currentActiveTab.url || "about:blank");
      
      domainBadge.textContent = url.hostname.replace("www.", "") || "local";
      pageTitlePreview.textContent = currentActiveTab.title || "Ready to inspect job";

      if (url.hostname.includes("linkedin.com")) {
        domainBadge.className = "text-[11px] bg-slate-800 text-slate-200 px-2 py-0.5 rounded border border-slate-600 font-mono";
      }
    }
  } catch (e) {
    domainBadge.textContent = "active tab";
    pageTitlePreview.textContent = "Ready to inspect job";
  }
}

// ==============================================================================
// Resume Upload Handler (Onboarding)
// ==============================================================================

async function handleResumeUpload(file) {
  if (!file) return;

  onboardingLabel.textContent = `Uploading ${file.name}...`;
  onboardingSub.textContent = "Parsing text and indexing technical skills...";

  const formData = new FormData();
  formData.append("file", file);

  try {
    const response = await fetch(`${BACKEND_URL}/api/resume/upload`, {
      method: "POST",
      headers: { "X-Requested-With": "XMLHttpRequest" },
      body: formData
    });

    const result = await response.json();
    if (!response.ok) {
      throw new Error(result.error || `Upload failed with HTTP ${response.status}`);
    }

    resumeProfileName.textContent = result.title || "Master Resume Active";
    resumeSkillsCount.textContent = `${result.skills_count} skills indexed`;

    onboardingLabel.textContent = "Resume Saved!";
    onboardingSub.textContent = "Redirecting to workspace...";

    setTimeout(() => {
      switchState("idle");
      onboardingLabel.textContent = "Upload Master Resume";
      onboardingSub.textContent = "Click to select .PDF or .TXT";
    }, 800);

  } catch (err) {
    console.error("Resume Upload Error:", err);
    alert(`Upload failed: ${err.message}`);
    onboardingLabel.textContent = "Upload Master Resume";
    onboardingSub.textContent = "Click to select .PDF or .TXT";
  }
}

// ==============================================================================
// Content Script Scrape Trigger
// ==============================================================================

async function triggerScrape() {
  if (!currentActiveTab || !currentActiveTab.id) {
    throw new Error("No active tab detected.");
  }

  try {
    const response = await chrome.tabs.sendMessage(currentActiveTab.id, { action: "SCRAPE_JOB" });
    if (response && response.data) {
      return response;
    }
  } catch (msgError) {
    console.log("[HireWire] Dynamically injecting content script...");
  }

  try {
    await chrome.scripting.executeScript({
      target: { tabId: currentActiveTab.id },
      files: ["content.js"]
    });

    const response = await chrome.tabs.sendMessage(currentActiveTab.id, { action: "SCRAPE_JOB" });
    return response;
  } catch (injectError) {
    console.error("Injection failed:", injectError);
    throw new Error("Unable to read this page. Make sure you are viewing an active job listing.");
  }
}

// ==============================================================================
// Core Analysis Pipeline
// ==============================================================================

async function handleAnalyze() {
  switchState("loading");
  loadingStep.textContent = "Extracting job specifications...";

  try {
    const scrapeResult = await triggerScrape();
    
    if (!scrapeResult || !scrapeResult.success || !scrapeResult.data.job_description) {
      throw new Error(
        scrapeResult?.error || 
        "Could not detect job details on this page. Please ensure you are viewing a job posting."
      );
    }

    loadingStep.textContent = "Evaluating match against Master Resume...";

    const response = await fetch(`${BACKEND_URL}/api/analyze`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "Accept": "application/json"
      },
      body: JSON.stringify(scrapeResult.data)
    });

    if (!response.ok) {
      const errorData = await response.json().catch(() => ({}));
      throw new Error(errorData.error || `Server responded with HTTP ${response.status}`);
    }

    const result = await response.json();
    renderResults(result);
    switchState("results");

  } catch (err) {
    console.error("Analysis Error:", err);
    errorMessageText.textContent = err.message || "An unexpected error occurred.";
    switchState("error");
  }
}

// ==============================================================================
// Render Results UI
// ==============================================================================

function renderResults(data) {
  resultJobTitle.textContent = data.job_title || "Position Title";
  resultCompany.textContent = data.company_name || "Company";
  currentGeneratedLetter = data.cover_letter || "";
  resultCoverLetter.textContent = currentGeneratedLetter;

  const score = data.match_score || 0;
  resultScoreNumber.textContent = `${score}%`;

  const circumference = 188.5;
  scoreRing.style.strokeDasharray = `${circumference}`;
  const offset = circumference - (score / 100) * circumference;

  if (score >= 80) {
    scoreRing.style.stroke = "#10b981";
    resultMatchBadge.textContent = "High Match";
    resultMatchBadge.className = "badge-pill badge-matched";
  } else if (score >= 60) {
    scoreRing.style.stroke = "#f59e0b";
    resultMatchBadge.textContent = "Moderate Match";
    resultMatchBadge.className = "badge-pill badge-missing";
  } else {
    scoreRing.style.stroke = "#f43f5e";
    resultMatchBadge.textContent = "Low Match";
    resultMatchBadge.className = "badge-pill bg-rose-950/40 text-rose-400 border border-rose-500/20";
  }

  setTimeout(() => {
    scoreRing.style.strokeDashoffset = `${offset}`;
  }, 50);

  matchedSkillsContainer.innerHTML = "";
  const matched = data.skills_matched || [];
  if (matched.length === 0) {
    matchedSkillsContainer.innerHTML = `<span class="text-[11px] text-slate-500 italic">No direct keyword matches</span>`;
  } else {
    matched.forEach(skill => {
      const span = document.createElement("span");
      span.className = "badge-pill badge-matched";
      span.textContent = `✓ ${skill}`;
      matchedSkillsContainer.appendChild(span);
    });
  }

  missingSkillsContainer.innerHTML = "";
  const missing = data.skills_missing || [];
  if (missing.length === 0) {
    missingSkillsContainer.innerHTML = `<span class="text-[11px] text-slate-500 italic">No major skill gaps identified</span>`;
  } else {
    missing.forEach(skill => {
      const span = document.createElement("span");
      span.className = "badge-pill badge-missing";
      span.textContent = `+ ${skill}`;
      missingSkillsContainer.appendChild(span);
    });
  }
}

// ==============================================================================
// Event Listeners
// ==============================================================================

// Onboarding File Upload Triggers
onboardingDropzone.addEventListener("click", () => onboardingFileInput.click());
btnOnboardingSelect.addEventListener("click", () => onboardingFileInput.click());

onboardingFileInput.addEventListener("change", (e) => {
  if (e.target.files && e.target.files.length > 0) {
    handleResumeUpload(e.target.files[0]);
  }
});

onboardingDropzone.addEventListener("dragover", (e) => {
  e.preventDefault();
  onboardingDropzone.style.borderColor = "rgba(255, 255, 255, 0.4)";
});

onboardingDropzone.addEventListener("dragleave", (e) => {
  e.preventDefault();
  onboardingDropzone.style.borderColor = "";
});

onboardingDropzone.addEventListener("drop", (e) => {
  e.preventDefault();
  onboardingDropzone.style.borderColor = "";
  if (e.dataTransfer.files && e.dataTransfer.files.length > 0) {
    handleResumeUpload(e.dataTransfer.files[0]);
  }
});

btnReplaceResume.addEventListener("click", () => {
  switchState("onboarding");
});

// Developer Info Modal Triggers
if (btnShowDeveloper) {
  btnShowDeveloper.addEventListener("click", () => {
    switchState("developer");
  });
}

if (btnFooterDev) {
  btnFooterDev.addEventListener("click", () => {
    switchState("developer");
  });
}

if (btnDeveloperBack) {
  btnDeveloperBack.addEventListener("click", () => {
    switchState(previousState || "idle");
  });
}

if (btnDevLinkedin) {
  btnDevLinkedin.addEventListener("click", () => {
    chrome.tabs.create({ url: "https://www.linkedin.com/in/kareemmasoud" });
  });
}

// Analysis & Action Triggers
btnAnalyze.addEventListener("click", handleAnalyze);
btnErrorRetry.addEventListener("click", handleAnalyze);

btnReset.addEventListener("click", () => {
  switchState("idle");
  scoreRing.style.strokeDashoffset = "188.5";
});

btnCopyLetter.addEventListener("click", async () => {
  if (!currentGeneratedLetter) return;
  try {
    await navigator.clipboard.writeText(currentGeneratedLetter);
    const copyText = document.getElementById("copy-text");
    const copyIcon = document.getElementById("copy-icon");

    copyText.textContent = "Copied!";
    copyIcon.textContent = "✓";
    btnCopyLetter.classList.add("text-emerald-400");

    setTimeout(() => {
      copyText.textContent = "Copy";
      copyIcon.textContent = "📋";
      btnCopyLetter.classList.remove("text-emerald-400");
    }, 2000);
  } catch (err) {
    console.error("Failed to copy:", err);
  }
});

btnOpenDashboard.addEventListener("click", () => {
  chrome.tabs.create({ url: BACKEND_URL });
});

btnResultsDashboard.addEventListener("click", () => {
  chrome.tabs.create({ url: BACKEND_URL });
});

// ==============================================================================
// Bootstrap
// ==============================================================================

document.addEventListener("DOMContentLoaded", async () => {
  await checkBackendAndResume();
  await initTabContext();
});
