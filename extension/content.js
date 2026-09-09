/**
 * Content Script for HireWire - Job Hunter & Cover Letter
 * Handles DOM scraping for LinkedIn job listings with a universal fallback.
 */

function extractText(selectors) {
  for (const selector of selectors) {
    const el = document.querySelector(selector);
    if (el && el.innerText && el.innerText.trim().length > 0) {
      return el.innerText.trim();
    }
  }
  return "";
}

function scrapeJobPosting() {
  const isLinkedIn = window.location.hostname.includes("linkedin.com");

  let jobTitle = "";
  let companyName = "";
  let location = "";
  let jobDescription = "";

  if (isLinkedIn) {
    // 1. LinkedIn Job Title Selectors
    jobTitle = extractText([
      ".job-details-jobs-unified-top-card__job-title h1",
      ".job-details-jobs-unified-top-card__job-title",
      ".jobs-unified-top-card__job-title",
      ".jobs-details__main-content h1",
      "h1.t-24",
      "h1.job-details-jobs-unified-top-card__job-title--link",
      "h1"
    ]);

    // 2. LinkedIn Company Name Selectors
    companyName = extractText([
      ".job-details-jobs-unified-top-card__company-name a",
      ".job-details-jobs-unified-top-card__company-name",
      ".jobs-unified-top-card__company-name a",
      ".jobs-unified-top-card__company-name",
      ".jobs-details__main-content .jobs-unified-top-card__primary-description a",
      "a[href*='/company/']",
      ".job-details-jobs-unified-top-card__subtitle a"
    ]);

    // 3. LinkedIn Location Selectors
    location = extractText([
      ".job-details-jobs-unified-top-card__bullet",
      ".jobs-unified-top-card__bullet",
      ".jobs-unified-top-card__workplace-type",
      ".jobs-details__main-content .jobs-unified-top-card__primary-description span"
    ]);

    // 4. LinkedIn Job Description Selectors
    jobDescription = extractText([
      "#job-details",
      ".jobs-description__content",
      ".jobs-box__html-content",
      ".jobs-description-content__text",
      "article.jobs-description__container",
      ".jobs-description"
    ]);
  }

  // Universal Fallback for other sites (Indeed, Lever, Greenhouse, etc.) or altered LinkedIn DOM
  if (!jobTitle) {
    const h1 = document.querySelector("h1");
    if (h1 && h1.innerText) {
      jobTitle = h1.innerText.trim();
    } else {
      jobTitle = document.title.split("-")[0].split("|")[0].trim();
    }
  }

  if (!companyName) {
    const metaCompany = document.querySelector('meta[property="og:site_name"]');
    if (metaCompany && metaCompany.content) {
      companyName = metaCompany.content.trim();
    } else {
      const companyCandidate = document.querySelector("[class*='company'], [class*='employer'], [id*='company']");
      if (companyCandidate && companyCandidate.innerText) {
        companyName = companyCandidate.innerText.trim().split("\n")[0];
      } else {
        companyName = "Hiring Team";
      }
    }
  }

  if (!jobDescription) {
    const container = document.querySelector(
      "article, [role='main'], main, #job-description, .job-description, #content, .description"
    );
    if (container && container.innerText && container.innerText.length > 100) {
      jobDescription = container.innerText.trim();
    } else {
      // Collect readable paragraphs
      const paragraphs = Array.from(document.querySelectorAll("p"))
        .map(p => p.innerText.trim())
        .filter(t => t.length > 50);
      jobDescription = paragraphs.join("\n\n");
    }
  }

  // Clean up noisy whitespace
  jobDescription = jobDescription.replace(/\s+/g, " ").trim();

  const success = Boolean(jobTitle && jobDescription && jobDescription.length > 40);

  return {
    success: success,
    data: {
      job_title: jobTitle || "Unknown Position",
      company_name: companyName || "Target Company",
      location: location || "Remote / On-site",
      job_description: jobDescription,
      job_url: window.location.href
    },
    error: success ? null : "Could not identify full job details on this page. Please ensure you are viewing an active job listing."
  };
}

// Listen for messages from popup.js
chrome.runtime.onMessage.addListener((request, sender, sendResponse) => {
  if (request.action === "SCRAPE_JOB") {
    const result = scrapeJobPosting();
    sendResponse(result);
  }
  return true; // Keep message channel open for async responses
});

// Attach to window for direct execution if needed
window.__hireWireScrape = scrapeJobPosting;
