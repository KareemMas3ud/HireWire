/**
 * Popup Script for HireWire (Manifest V3)
 * Supports production cloud server (https://hirewire.kareemmas3ud.me) and local development
 * (http://127.0.0.1:5000), per-user Bearer token authentication, resume upload, tab scraping,
 * BYOK status awareness, and developer profile attribution.
 */

const CLOUD_SERVER_URL = "https://hirewire.kareemmas3ud.me";
const LOCAL_SERVER_URL = "http://127.0.0.1:5000";
const PORTFOLIO_URL = "https://kareemmas3ud.me/";
const LINKEDIN_URL = "https://www.linkedin.com/in/kareemmasoud";

// State Containers
const stateAuth = document.getElementById("state-auth");
const stateOnboarding = document.getElementById("state-onboarding");
const stateIdle = document.getElementById("state-idle");
const stateLoading = document.getElementById("state-loading");
const stateResults = document.getElementById("state-results");
const stateSettings = document.getElementById("state-settings");
const stateDeveloper = document.getElementById("state-developer");
const stateError = document.getElementById("state-error");

// Header Elements
const statusBadge = document.getElementById("status-badge");
const statusText = document.getElementById("status-text");
const btnShowSettings = document.getElementById("btn-show-settings");
const btnShowDeveloper = document.getElementById("btn-show-developer");
const btnFooterDev = document.getElementById("btn-footer-dev");
const btnFooterPortfolio = document.getElementById("btn-footer-portfolio");

// Auth Form Elements
const authLoginForm = document.getElementById("auth-login-form");
const authEmailInput = document.getElementById("auth-email");
const authPasswordInput = document.getElementById("auth-password");
const authErrorEl = document.getElementById("auth-error");
const btnAuthSubmit = document.getElementById("btn-auth-submit");
const btnAuthSignup = document.getElementById("btn-auth-signup");
const btnAuthSettings = document.getElementById("btn-auth-settings");

// Settings Elements
const btnPresetCloud = document.getElementById("btn-preset-cloud");
const btnPresetLocal = document.getElementById("btn-preset-local");
const settingsServerUrl = document.getElementById("settings-server-url");
const settingsApiToken = document.getElementById("settings-api-token");
const settingsFeedback = document.getElementById("settings-feedback");
const btnSaveSettings = document.getElementById("btn-save-settings");
const btnSettingsSignout = document.getElementById("btn-settings-signout");
const btnSettingsBack = document.getElementById("btn-settings-back");

// Target & Resume Overview Elements
const domainBadge = document.getElementById("domain-badge");
const pageTitlePreview = document.getElementById("page-title-preview");
const resumeProfileName = document.getElementById("resume-profile-name");
const resumeSkillsCount = document.getElementById("resume-skills-count");
const aiModeNote = document.getElementById("ai-mode-note");
const serverModePill = document.getElementById("server-mode-pill");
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
const btnOpenDiscover = document.getElementById("btn-open-discover");
const btnResultsDashboard = document.getElementById("btn-results-dashboard");
const btnCopyLetter = document.getElementById("btn-copy-letter");
const btnReset = document.getElementById("btn-reset");
const btnErrorRetry = document.getElementById("btn-error-retry");
const btnErrorSettings = document.getElementById("btn-error-settings");
const btnDeveloperBack = document.getElementById("btn-developer-back");
const btnDevPortfolio = document.getElementById("btn-dev-portfolio");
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

const RING_CIRCUMFERENCE = 175.93;

let serverUrl = CLOUD_SERVER_URL;
let dashboardUrl = CLOUD_SERVER_URL;
let apiToken = "";
let currentActiveTab = null;
let currentGeneratedLetter = "";
let previousState = "idle";
let currentState = "idle";

function normalizeBaseUrl(url) {
  return String(url || CLOUD_SERVER_URL).trim().replace(/\/+$/, "");
}

async function loadStoredConfig() {
  try {
    if (typeof chrome !== "undefined" && chrome.storage && chrome.storage.local) {
      const items = await new Promise((resolve) =>
        chrome.storage.local.get(["hirewire_server_url", "hirewire_api_token"], resolve)
      );
      if (items && items.hirewire_server_url) serverUrl = normalizeBaseUrl(items.hirewire_server_url);
      if (items && items.hirewire_api_token) apiToken = String(items.hirewire_api_token).trim();
      return;
    }
  } catch (_) {}

  try {
    const savedUrl = localStorage.getItem("hirewire_server_url");
    const savedToken = localStorage.getItem("hirewire_api_token");
    if (savedUrl) serverUrl = normalizeBaseUrl(savedUrl);
    if (savedToken) apiToken = savedToken.trim();
  } catch (_) {}
}

async function saveStoredConfig(newUrl, newToken) {
  serverUrl = normalizeBaseUrl(newUrl || CLOUD_SERVER_URL);
  apiToken = String(newToken || "").trim();
  try {
    if (typeof chrome !== "undefined" && chrome.storage && chrome.storage.local) {
      await new Promise((resolve) =>
        chrome.storage.local.set(
          { hirewire_server_url: serverUrl, hirewire_api_token: apiToken },
          resolve
        )
      );
    }
  } catch (_) {}
  try {
    localStorage.setItem("hirewire_server_url", serverUrl);
    localStorage.setItem("hirewire_api_token", apiToken);
  } catch (_) {}
  syncSettingsUi();
}

function getAuthHeaders(extra = {}) {
  const headers = { Accept: "application/json", ...extra };
  if (apiToken) {
    headers.Authorization = `Bearer ${apiToken}`;
  }
  return headers;
}

function syncSettingsUi() {
  if (settingsServerUrl) settingsServerUrl.value = serverUrl;
  if (settingsApiToken) settingsApiToken.value = apiToken;
  const isLocal = serverUrl.includes("127.0.0.1") || serverUrl.includes("localhost");
  if (btnPresetCloud) btnPresetCloud.classList.toggle("active", !isLocal);
  if (btnPresetLocal) btnPresetLocal.classList.toggle("active", isLocal);
  if (serverModePill) serverModePill.textContent = isLocal ? "Local" : "Cloud";
}

function openExternal(url) {
  if (typeof chrome !== "undefined" && chrome.tabs && chrome.tabs.create) {
    chrome.tabs.create({ url });
  } else {
    window.open(url, "_blank", "noopener,noreferrer");
  }
}

function switchState(state) {
  if (state !== "developer" && state !== "settings") {
    previousState = state;
  }
  currentState = state;

  [
    stateAuth,
    stateOnboarding,
    stateIdle,
    stateLoading,
    stateResults,
    stateSettings,
    stateDeveloper,
    stateError,
  ].forEach((el) => {
    if (el) el.classList.add("hidden");
  });

  if (state === "auth" && stateAuth) stateAuth.classList.remove("hidden");
  else if (state === "onboarding" && stateOnboarding) stateOnboarding.classList.remove("hidden");
  else if (state === "idle" && stateIdle) stateIdle.classList.remove("hidden");
  else if (state === "loading" && stateLoading) stateLoading.classList.remove("hidden");
  else if (state === "results" && stateResults) stateResults.classList.remove("hidden");
  else if (state === "settings" && stateSettings) stateSettings.classList.remove("hidden");
  else if (state === "developer" && stateDeveloper) stateDeveloper.classList.remove("hidden");
  else if (state === "error" && stateError) stateError.classList.remove("hidden");
}

async function checkBackendAndResume() {
  syncSettingsUi();
  try {
    const response = await fetch(`${serverUrl}/api/status`, {
      method: "GET",
      headers: getAuthHeaders(),
    });

    if (response.ok) {
      const data = await response.json();
      if (data.dashboard_url) {
        dashboardUrl = normalizeBaseUrl(data.dashboard_url);
      } else {
        dashboardUrl = serverUrl;
      }

      statusBadge.className = "header-status online";

      if (data.authenticated === false) {
        statusText.textContent = "Sign in";
        switchState("auth");
        return true;
      }

      statusText.textContent = "API Ready";
      if (aiModeNote) {
        aiModeNote.textContent = data.has_api_key
          ? "Gemini BYOK Active · Personal API key"
          : "Heuristic Mode · Add your Gemini key in Web Settings";
      }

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
    errorMessageText.textContent = `Could not reach ${serverUrl}. Switch server URL in Settings or check your connection.`;
    switchState("error");
    return false;
  }
  return false;
}

async function initTabContext() {
  try {
    const tabs = await chrome.tabs.query({ active: true, currentWindow: true });
    if (tabs && tabs.length > 0) {
      currentActiveTab = tabs[0];
      const url = new URL(currentActiveTab.url || "about:blank");
      domainBadge.textContent = url.hostname.replace("www.", "") || "local";
      pageTitlePreview.textContent = currentActiveTab.title || "Ready to inspect job";
    }
  } catch (e) {
    domainBadge.textContent = "active tab";
    pageTitlePreview.textContent = "Ready to inspect job";
  }
}

async function handleExtensionLogin(e) {
  e.preventDefault();
  if (authErrorEl) authErrorEl.classList.add("hidden");
  btnAuthSubmit.disabled = true;
  btnAuthSubmit.textContent = "Signing in...";

  try {
    const res = await fetch(`${serverUrl}/api/auth/login`, {
      method: "POST",
      headers: { "Content-Type": "application/json", Accept: "application/json" },
      body: JSON.stringify({
        email: authEmailInput.value.trim(),
        password: authPasswordInput.value,
      }),
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok || !data.api_token) {
      throw new Error(data.error || `Login failed (HTTP ${res.status})`);
    }

    await saveStoredConfig(serverUrl, data.api_token);
    authPasswordInput.value = "";
    await checkBackendAndResume();
  } catch (err) {
    if (authErrorEl) {
      authErrorEl.textContent = err.message || "Could not sign in.";
      authErrorEl.classList.remove("hidden");
    }
  } finally {
    btnAuthSubmit.disabled = false;
    btnAuthSubmit.textContent = "Sign in & Connect";
  }
}

async function handleResumeUpload(file) {
  if (!file) return;

  onboardingLabel.textContent = `Uploading ${file.name}...`;
  onboardingSub.textContent = "Parsing text and indexing skills...";

  const formData = new FormData();
  formData.append("file", file);

  try {
    const response = await fetch(`${serverUrl}/api/resume/upload`, {
      method: "POST",
      headers: getAuthHeaders({ "X-Requested-With": "XMLHttpRequest" }),
      body: formData,
    });

    const result = await response.json();
    if (response.status === 401) {
      switchState("auth");
      return;
    }
    if (!response.ok) {
      throw new Error(result.error || `Upload failed with HTTP ${response.status}`);
    }

    resumeProfileName.textContent = result.title || "Master Resume Active";
    resumeSkillsCount.textContent = `${result.skills_count} skills indexed`;

    onboardingLabel.textContent = "Resume saved";
    onboardingSub.textContent = "Returning to workspace...";

    setTimeout(() => {
      switchState("idle");
      onboardingLabel.textContent = "Upload Master Resume";
      onboardingSub.textContent = "Click or drop a .PDF, .TXT, or .MD file";
    }, 700);
  } catch (err) {
    console.error("Resume Upload Error:", err);
    alert(`Upload failed: ${err.message}`);
    onboardingLabel.textContent = "Upload Master Resume";
    onboardingSub.textContent = "Click or drop a .PDF, .TXT, or .MD file";
  }
}

async function triggerScrape() {
  if (!currentActiveTab || !currentActiveTab.id) {
    throw new Error("No active tab detected.");
  }

  try {
    const response = await chrome.tabs.sendMessage(currentActiveTab.id, { action: "SCRAPE_JOB" });
    if (response && response.data) {
      return response;
    }
  } catch (_) {}

  try {
    await chrome.scripting.executeScript({
      target: { tabId: currentActiveTab.id },
      files: ["content.js"],
    });
    return await chrome.tabs.sendMessage(currentActiveTab.id, { action: "SCRAPE_JOB" });
  } catch (injectError) {
    console.error("Injection failed:", injectError);
    throw new Error("Unable to read this page. Make sure you are viewing an active job listing.");
  }
}

async function handleAnalyze() {
  switchState("loading");
  loadingStep.textContent = "Extracting job specifications...";

  try {
    const scrapeResult = await triggerScrape();
    if (!scrapeResult || !scrapeResult.success || !scrapeResult.data.job_description) {
      throw new Error(
        scrapeResult?.error ||
          "Could not detect job details on this page. Open a full job listing and try again."
      );
    }

    loadingStep.textContent = "Scoring alignment with Master Resume...";

    const response = await fetch(`${serverUrl}/api/analyze`, {
      method: "POST",
      headers: getAuthHeaders({ "Content-Type": "application/json" }),
      body: JSON.stringify(scrapeResult.data),
    });

    if (response.status === 401) {
      switchState("auth");
      return;
    }

    if (!response.ok) {
      const errorData = await response.json().catch(() => ({}));
      throw new Error(errorData.error || `Server responded with HTTP ${response.status}`);
    }

    const result = await response.json();
    if (result.dashboard_url) dashboardUrl = normalizeBaseUrl(result.dashboard_url);
    renderResults(result);
    switchState("results");
  } catch (err) {
    console.error("Analysis Error:", err);
    errorMessageText.textContent = err.message || "An unexpected error occurred.";
    switchState("error");
  }
}

function renderResults(data) {
  resultJobTitle.textContent = data.job_title || "Position Title";
  resultCompany.textContent = data.company_name || "Company";
  currentGeneratedLetter = data.cover_letter || "";
  resultCoverLetter.textContent = currentGeneratedLetter;

  const score = Number(data.match_score || 0);
  resultScoreNumber.textContent = `${score}%`;

  scoreRing.style.strokeDasharray = `${RING_CIRCUMFERENCE}`;
  const offset = RING_CIRCUMFERENCE - (score / 100) * RING_CIRCUMFERENCE;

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
    resultMatchBadge.textContent = "Low Fit";
    resultMatchBadge.className = "badge-pill badge-low";
  }

  setTimeout(() => {
    scoreRing.style.strokeDashoffset = `${offset}`;
  }, 50);

  matchedSkillsContainer.innerHTML = "";
  const matched = data.skills_matched || [];
  if (matched.length === 0) {
    matchedSkillsContainer.innerHTML = `<span class="card-sub">No direct keyword matches</span>`;
  } else {
    matched.forEach((skill) => {
      const span = document.createElement("span");
      span.className = "badge-pill badge-matched";
      span.textContent = skill;
      matchedSkillsContainer.appendChild(span);
    });
  }

  missingSkillsContainer.innerHTML = "";
  const missing = data.skills_missing || [];
  if (missing.length === 0) {
    missingSkillsContainer.innerHTML = `<span class="card-sub">No major skill gaps identified</span>`;
  } else {
    missing.forEach((skill) => {
      const span = document.createElement("span");
      span.className = "badge-pill badge-missing";
      span.textContent = `+ ${skill}`;
      missingSkillsContainer.appendChild(span);
    });
  }
}

// Event Listeners
if (authLoginForm) authLoginForm.addEventListener("submit", handleExtensionLogin);
if (btnAuthSignup) btnAuthSignup.addEventListener("click", () => openExternal(`${dashboardUrl}/signup`));
if (btnAuthSettings) btnAuthSettings.addEventListener("click", () => { syncSettingsUi(); switchState("settings"); });

if (btnShowSettings) btnShowSettings.addEventListener("click", () => { syncSettingsUi(); switchState("settings"); });
if (btnErrorSettings) btnErrorSettings.addEventListener("click", () => { syncSettingsUi(); switchState("settings"); });
if (btnSettingsBack) btnSettingsBack.addEventListener("click", () => switchState(previousState || "idle"));

if (btnPresetCloud) {
  btnPresetCloud.addEventListener("click", () => {
    settingsServerUrl.value = CLOUD_SERVER_URL;
    btnPresetCloud.classList.add("active");
    btnPresetLocal.classList.remove("active");
  });
}
if (btnPresetLocal) {
  btnPresetLocal.addEventListener("click", () => {
    settingsServerUrl.value = LOCAL_SERVER_URL;
    btnPresetLocal.classList.add("active");
    btnPresetCloud.classList.remove("active");
  });
}

if (btnSaveSettings) {
  btnSaveSettings.addEventListener("click", async () => {
    const newUrl = settingsServerUrl.value.trim() || CLOUD_SERVER_URL;
    const newToken = settingsApiToken.value.trim();
    await saveStoredConfig(newUrl, newToken);
    if (settingsFeedback) {
      settingsFeedback.textContent = "Saved! Reconnecting...";
      settingsFeedback.classList.remove("hidden");
    }
    setTimeout(async () => {
      if (settingsFeedback) settingsFeedback.classList.add("hidden");
      await checkBackendAndResume();
    }, 350);
  });
}

if (btnSettingsSignout) {
  btnSettingsSignout.addEventListener("click", async () => {
    await saveStoredConfig(serverUrl, "");
    await checkBackendAndResume();
  });
}

onboardingDropzone.addEventListener("click", () => onboardingFileInput.click());
btnOnboardingSelect.addEventListener("click", () => onboardingFileInput.click());
onboardingFileInput.addEventListener("change", (e) => {
  if (e.target.files && e.target.files.length > 0) handleResumeUpload(e.target.files[0]);
});

onboardingDropzone.addEventListener("dragover", (e) => {
  e.preventDefault();
  onboardingDropzone.style.borderColor = "#6366f1";
});
onboardingDropzone.addEventListener("dragleave", (e) => {
  e.preventDefault();
  onboardingDropzone.style.borderColor = "";
});
onboardingDropzone.addEventListener("drop", (e) => {
  e.preventDefault();
  onboardingDropzone.style.borderColor = "";
  if (e.dataTransfer.files && e.dataTransfer.files.length > 0) handleResumeUpload(e.dataTransfer.files[0]);
});

btnReplaceResume.addEventListener("click", () => switchState("onboarding"));
if (btnShowDeveloper) btnShowDeveloper.addEventListener("click", () => switchState("developer"));
if (btnFooterDev) btnFooterDev.addEventListener("click", () => switchState("developer"));
if (btnDeveloperBack) btnDeveloperBack.addEventListener("click", () => switchState(previousState || "idle"));

if (btnFooterPortfolio) btnFooterPortfolio.addEventListener("click", () => openExternal(PORTFOLIO_URL));
if (btnDevPortfolio) btnDevPortfolio.addEventListener("click", () => openExternal(PORTFOLIO_URL));
if (btnDevLinkedin) btnDevLinkedin.addEventListener("click", () => openExternal(LINKEDIN_URL));

btnAnalyze.addEventListener("click", handleAnalyze);
btnErrorRetry.addEventListener("click", handleAnalyze);

btnReset.addEventListener("click", () => {
  switchState("idle");
  scoreRing.style.strokeDashoffset = `${RING_CIRCUMFERENCE}`;
});

btnCopyLetter.addEventListener("click", async () => {
  if (!currentGeneratedLetter) return;
  try {
    await navigator.clipboard.writeText(currentGeneratedLetter);
    const copyText = document.getElementById("copy-text");
    copyText.textContent = "Copied";
    btnCopyLetter.classList.add("copied");
    setTimeout(() => {
      copyText.textContent = "Copy";
      btnCopyLetter.classList.remove("copied");
    }, 1800);
  } catch (err) {
    console.error("Failed to copy:", err);
  }
});

btnOpenDashboard.addEventListener("click", () => openExternal(dashboardUrl));
if (btnOpenDiscover) btnOpenDiscover.addEventListener("click", () => openExternal(`${dashboardUrl}/discover`));
btnResultsDashboard.addEventListener("click", () => openExternal(dashboardUrl));

document.addEventListener("DOMContentLoaded", async () => {
  await loadStoredConfig();
  await checkBackendAndResume();
  await initTabContext();
});
