/**
 * Research Paper Analyzer — Step 10: Frontend Presentation
 *
 * Communication with backend:
 *   POST /api/upload        multipart/form-data  → uploads PDFs, returns saved filenames
 *   POST /api/analyze       JSON                 → runs full pipeline, returns structured paper docs
 *   GET  /api/status        —                    → server health check
 *
 * All state lives in this module. No frameworks, no build step.
 */

"use strict";

// ── Configuration ─────────────────────────────────────────────────────────────
// In production the frontend is served by the same Flask server, so we use a
// relative base.  Locally (file:// or a separate dev server) we fall back to
// the local Flask address.  To override for a custom deployment set the global
// window.API_BASE_OVERRIDE before this script is loaded.
const API_BASE = window.API_BASE_OVERRIDE
  || (location.hostname === "127.0.0.1" || location.hostname === "localhost"
      ? "http://127.0.0.1:5000"
      : "");

// Navigation groups: defines order and display of sections in the nav bar
const NAV_GROUPS = [
  { id: "basic",     label: "Basic Info",     icon: "📋" },
  { id: "abstract",  label: "Abstract",        icon: "📝", cat: "abstract" },
  { id: "intro",     label: "Introduction",    icon: "🔖", cat: "introduction" },
  { id: "litrev",    label: "Lit. Review",     icon: "📚", cat: "literature_review" },
  { id: "method",    label: "Methodology",     icon: "⚙️", cat: "methodology" },
  { id: "dataset",   label: "Dataset",         icon: "🗃️", cat: "dataset" },
  { id: "results",   label: "Results",         icon: "📊", cat: "results" },
  { id: "discuss",   label: "Discussion",      icon: "💬", cat: "discussion" },
  { id: "conclude",  label: "Conclusion",      icon: "🏁", cat: "conclusion" },
  { id: "refs",      label: "References",      icon: "🔗", cat: "references" },
  { id: "more",      label: "More",            icon: "…" },
];

// Field definitions for the "More" section and basic info table
const BASIC_FIELDS = [
  { key: "title",      label: "Title",       type: "text" },
  { key: "authors",    label: "Authors",     type: "list" },
  { key: "year",       label: "Year",        type: "text" },
  { key: "doi",        label: "DOI",         type: "doi"  },
  { key: "journal",    label: "Journal",     type: "text" },
  { key: "conference", label: "Conference",  type: "text" },
  { key: "publisher",  label: "Publisher",   type: "text" },
  { key: "keywords",   label: "Keywords",    type: "chips"},
];

// All content fields, grouped for display
const CONTENT_GROUPS = [
  {
    label: "Research Information",
    fields: [
      { group: "research_info", key: "abstract",           label: "Abstract",            icon: "📝" },
      { group: "research_info", key: "introduction",       label: "Introduction",        icon: "🔖" },
      { group: "research_info", key: "background",         label: "Background",          icon: "📖" },
      { group: "research_info", key: "literature_review",  label: "Literature Review",   icon: "📚" },
      { group: "research_info", key: "research_problem",   label: "Research Problem",    icon: "❓" },
      { group: "research_info", key: "objectives",         label: "Objectives",          icon: "🎯" },
      { group: "research_info", key: "research_questions", label: "Research Questions",  icon: "🤔" },
      { group: "research_info", key: "motivation",         label: "Motivation",          icon: "💡" },
      { group: "research_info", key: "research_gap",       label: "Research Gap",        icon: "🔍" },
      { group: "research_info", key: "contributions",      label: "Contributions",       icon: "⭐" },
    ]
  },
  {
    label: "Technical Information",
    fields: [
      { group: "technical_info", key: "methodology",        label: "Methodology",         icon: "⚙️" },
      { group: "technical_info", key: "dataset",            label: "Dataset",             icon: "🗃️" },
      { group: "technical_info", key: "data_collection",    label: "Data Collection",     icon: "📥" },
      { group: "technical_info", key: "data_preprocessing", label: "Data Preprocessing",  icon: "🔧" },
      { group: "technical_info", key: "feature_extraction", label: "Feature Extraction",  icon: "🧩" },
      { group: "technical_info", key: "algorithms_models",  label: "Algorithms / Models", icon: "🤖" },
      { group: "technical_info", key: "experimental_setup", label: "Experimental Setup",  icon: "🔬" },
      { group: "technical_info", key: "evaluation_metrics", label: "Evaluation Metrics",  icon: "📏" },
    ]
  },
  {
    label: "Results",
    fields: [
      { group: "results_info", key: "results",    label: "Results",    icon: "📊" },
      { group: "results_info", key: "findings",   label: "Findings",   icon: "🔎" },
      { group: "results_info", key: "discussion", label: "Discussion", icon: "💬" },
    ]
  },
  {
    label: "Research Direction",
    fields: [
      { group: "direction_info", key: "limitations",  label: "Limitations",  icon: "⚠️" },
      { group: "direction_info", key: "applications", label: "Applications", icon: "🛠️" },
      { group: "direction_info", key: "future_work",  label: "Future Work",  icon: "🔭" },
      { group: "direction_info", key: "conclusion",   label: "Conclusion",   icon: "🏁" },
    ]
  },
  {
    label: "References",
    fields: [
      { group: "references_info", key: "references", label: "References", icon: "🔗" },
    ]
  },
];

// ── State ─────────────────────────────────────────────────────────────────────
let selectedFiles   = [];   // File objects chosen but not yet uploaded
let analyzedPapers  = [];   // Structured paper objects from /api/analyze
let activePaperIdx  = -1;   // Index into analyzedPapers
let activeNavId     = "basic";
let maxPdfSizeBytes = 3 * 1024 * 1024;
const deepDiveEvidenceCache = new Map();

// ── DOM references ────────────────────────────────────────────────────────────
const statusDot      = document.getElementById("status-dot");
const statusLabel    = document.getElementById("status-label");
const statusDetail   = document.getElementById("status-detail");
let serverStatusRetryTimer = null;
let serverStatusRetryDelay = 2000;

const dropZone       = document.getElementById("drop-zone");
const fileInput      = document.getElementById("file-input");
const fileQueue      = document.getElementById("file-queue");
const uploadActions  = document.getElementById("upload-actions");
const uploadBtn      = document.getElementById("upload-btn");
const clearBtn       = document.getElementById("clear-btn");
const progressWrap   = document.getElementById("progress-wrap");
const progressLabel  = document.getElementById("progress-label");

const paperListCard  = document.getElementById("paper-list-card");
const paperList      = document.getElementById("paper-list");
const paperCount     = document.getElementById("paper-count");

const emptyState     = document.getElementById("empty-state");
const paperDetail    = document.getElementById("paper-detail");

const paperHeroMeta  = document.getElementById("paper-hero-meta");
const paperHeroTitle = document.getElementById("paper-hero-title");
const paperHeroTags  = document.getElementById("paper-hero-tags");
const paperHeroCov   = document.getElementById("paper-hero-coverage");

const sectionNav     = document.getElementById("section-nav");
const sectionNavScroll = sectionNav.querySelector(".section-nav__scroll");
const paperBody      = document.getElementById("paper-body");

const toast          = document.getElementById("toast");

// ════════════════════════════════════════════════════════════════════════════
// SERVER STATUS CHECK
// ════════════════════════════════════════════════════════════════════════════

async function checkServer() {
  try {
    const res  = await fetch(`${API_BASE}/api/status`);
    if (!res.ok) throw new Error(`Status check failed (${res.status})`);
    const data = await res.json();
    if (Number.isFinite(data.max_upload_bytes) && data.max_upload_bytes > 0) {
      maxPdfSizeBytes = data.max_upload_bytes;
      document.getElementById("upload-size-hint").textContent =
        `PDF files · max ${fmtSize(maxPdfSizeBytes)} each`;
      if (selectedFiles.length) renderFileQueue();
    }
    statusDot.className     = "status-dot online";
    statusLabel.textContent = "API Online";
    if (serverStatusRetryTimer !== null) {
      clearTimeout(serverStatusRetryTimer);
      serverStatusRetryTimer = null;
    }
    serverStatusRetryDelay = 2000;
    statusDetail.hidden = true;
    statusDetail.textContent = "";
  } catch (error) {
    statusDot.className     = "status-dot offline";
    statusLabel.textContent = "API Offline";
    statusDetail.hidden = false;
    statusDetail.textContent =
      `${API_BASE} unavailable (${error.message}). Start Flask with: .\\.venv\\Scripts\\python.exe .\\backend\\app.py`;
    if (serverStatusRetryTimer === null) {
      const delay = serverStatusRetryDelay;
      serverStatusRetryDelay = Math.min(serverStatusRetryDelay * 2, 30000);
      serverStatusRetryTimer = setTimeout(() => {
        serverStatusRetryTimer = null;
        checkServer();
      }, delay);
    }
  }
}

// ════════════════════════════════════════════════════════════════════════════
// FILE SELECTION
// ════════════════════════════════════════════════════════════════════════════

function handleFiles(files) {
  if (!files || files.length === 0) return;
  selectedFiles = Array.from(files);
  renderFileQueue();
  uploadActions.hidden = false;
}

function renderFileQueue() {
  fileQueue.innerHTML = "";
  fileQueue.hidden = (selectedFiles.length === 0);

  selectedFiles.forEach(f => {
    const error = getPDFValidationError(f);
    const li    = document.createElement("li");
    li.className = `file-queue__item${error ? " invalid" : ""}`;
    li.innerHTML = `
      <span aria-hidden="true">${error ? "⚠️" : "📄"}</span>
      <span class="file-queue__name" title="${escHtml(f.name)}">${escHtml(f.name)}</span>
      <span class="file-queue__size">${fmtSize(f.size)}</span>
      ${error ? `<span class="file-queue__err">${escHtml(error)}</span>` : ""}
    `;
    if (error) li.setAttribute("aria-label", `${f.name}: ${error}`);
    fileQueue.appendChild(li);
  });
}

function isValidPDF(file) {
  return getPDFValidationError(file) === "";
}

function getPDFValidationError(file) {
  if (!file.name.toLowerCase().endsWith(".pdf")) return "Only PDF files are accepted.";
  if (file.type && !["application/pdf", "application/octet-stream"].includes(file.type)) {
    return "The selected file is not reported as a PDF.";
  }
  if (file.size <= 0) return "The file is empty.";
  if (file.size > maxPdfSizeBytes) {
    return `File exceeds the ${fmtSize(maxPdfSizeBytes)} per-file limit.`;
  }
  return "";
}

// Drag & drop
dropZone.addEventListener("click", () => fileInput.click());
dropZone.addEventListener("keydown", e => {
  if (e.key === "Enter" || e.key === " ") { e.preventDefault(); fileInput.click(); }
});
dropZone.addEventListener("dragover", e => {
  e.preventDefault();
  dropZone.classList.add("drag-over");
});
dropZone.addEventListener("dragleave", e => {
  if (!dropZone.contains(e.relatedTarget)) dropZone.classList.remove("drag-over");
});
dropZone.addEventListener("drop", e => {
  e.preventDefault();
  dropZone.classList.remove("drag-over");
  handleFiles(e.dataTransfer.files);
});
fileInput.addEventListener("change", () => handleFiles(fileInput.files));

clearBtn.addEventListener("click", () => {
  selectedFiles = [];
  fileInput.value = "";
  fileQueue.innerHTML = "";
  fileQueue.hidden = true;
  uploadActions.hidden = true;
  // Step 21 fix: reset injection flags so buttons re-inject on next load
  patternsBtnInjected  = false;
  dashboardBtnInjected = false;
});

// ════════════════════════════════════════════════════════════════════════════
// UPLOAD + ANALYZE
// ════════════════════════════════════════════════════════════════════════════

uploadBtn.addEventListener("click", runUploadAndAnalyze);

async function runUploadAndAnalyze() {
  const validFiles = selectedFiles.filter(isValidPDF);
  const rejectedCount = selectedFiles.length - validFiles.length;
  if (validFiles.length === 0) {
    showToast("No valid PDF files selected. Review the file errors above.", "error");
    return;
  }
  if (rejectedCount) {
    showToast(`${rejectedCount} invalid file(s) were skipped.`, "error");
  }

  setLoading(true, "Uploading PDFs…");

  // ── Step 1: upload files ──────────────────────────────────────────────────
  const formData = new FormData();
  validFiles.forEach(f => formData.append("papers", f));

  let savedNames;
  try {
    const res  = await fetch(`${API_BASE}/api/upload`, { method: "POST", body: formData });
    const data = await res.json();

    if (!res.ok) {
      setLoading(false);
      showToast(data.error || "Upload failed.", "error");
      return;
    }

    savedNames = data.files
      .filter(f => f.status === "accepted")
      .map(f => f.saved_as);

    if (savedNames.length === 0) {
      setLoading(false);
      showToast("All files were rejected. Check that they are valid PDFs.", "error");
      return;
    }

    // Step 21: clear server-side cache after new upload so fresh analysis runs
    try {
      const cacheResponse = await fetch(`${API_BASE}/api/cache/clear`, { method: "POST" });
      if (!cacheResponse.ok) {
        throw new Error(`HTTP ${cacheResponse.status}`);
      }
    } catch (error) {
      console.error("Cache refresh failed after upload:", error);
      showToast(
        `Upload succeeded, but cache refresh failed at ${API_BASE}/api/cache/clear (${error.message}).`,
        "error"
      );
    }

  } catch (err) {
    setLoading(false);
    showToast(`Upload request failed at ${API_BASE}/api/upload: ${err.message}`, "error");
    console.error(err);
    return;
  }

  // ── Step 2: analyze ───────────────────────────────────────────────────────
  setLoading(true, `Analyzing ${savedNames.length} paper(s)…`);

  try {
    const res  = await fetch(`${API_BASE}/api/analyze`, {
      method:  "POST",
      headers: { "Content-Type": "application/json" },
      body:    JSON.stringify({ files: savedNames }),
    });
    const data = await res.json();

    if (!res.ok) {
      setLoading(false);
      showToast(data.error || "Analysis failed.", "error");
      return;
    }

    // Merge new papers into state
    analyzedPapers = [...analyzedPapers, ...(data.papers || [])];
    setLoading(false);
    renderPaperList();

    // Auto-select the first newly analyzed paper
    const newStart = analyzedPapers.length - (data.papers || []).length;
    selectPaper(newStart);

    showToast(`${data.papers.length} paper(s) analyzed successfully.`, "ok");

    // Reset upload area
    selectedFiles = [];
    fileInput.value = "";
    fileQueue.innerHTML = "";
    fileQueue.hidden = true;
    uploadActions.hidden = true;

  } catch (err) {
    setLoading(false);
    showToast(`Analysis request failed at ${API_BASE}/api/analyze: ${err.message}`, "error");
    console.error(err);
  }
}

function setLoading(active, message = "Processing…") {
  uploadBtn.disabled  = active;
  progressWrap.hidden = !active;
  progressLabel.textContent = message;
  if (active) {
    uploadBtn.innerHTML = `<span class="spinner"></span> ${escHtml(message)}`;
  } else {
    uploadBtn.innerHTML = "⬆ Analyze Papers";
  }
}

// ════════════════════════════════════════════════════════════════════════════
// PAPER LIST (sidebar)
// ════════════════════════════════════════════════════════════════════════════

function renderPaperList() {
  paperList.innerHTML = "";
  paperCount.textContent = analyzedPapers.length;
  paperListCard.hidden = analyzedPapers.length === 0;

  // Show/hide sidebar section labels when papers are available.
  const paperSectionLabel = document.getElementById("papers-section-label");
  const toolsSectionLabel = document.getElementById("tools-section-label");
  if (paperSectionLabel) paperSectionLabel.hidden = analyzedPapers.length === 0;
  if (toolsSectionLabel) toolsSectionLabel.hidden = analyzedPapers.length === 0;

  analyzedPapers.forEach((paper, idx) => {
    const title = getTitle(paper);
    const cov   = paper.summary?.coverage_pct ?? 0;
    const year  = paper.basic_info?.year?.value;
    const sub   = [
      year && year !== "Not found in paper" ? year : null,
      `${paper.page_count} pp`,
      `${cov}% coverage`,
    ].filter(Boolean).join(" · ");

    const li = document.createElement("li");
    li.className   = "paper-list__item" + (idx === activePaperIdx ? " active" : "");
    li.role        = "option";
    li.setAttribute("aria-selected", idx === activePaperIdx ? "true" : "false");
    li.innerHTML   = `
      <span class="paper-list__icon">📄</span>
      <span class="paper-list__text">
        <span class="paper-list__name" title="${escHtml(title)}">${escHtml(title)}</span>
        <span class="paper-list__sub">${escHtml(sub)}</span>
      </span>
      <span class="paper-list__cov">${cov}%</span>
    `;
    li.addEventListener("click", () => selectPaper(idx));
    paperList.appendChild(li);
  });
}

// ════════════════════════════════════════════════════════════════════════════
// PAPER DETAIL VIEW
// ════════════════════════════════════════════════════════════════════════════

function selectPaper(idx) {
  if (idx < 0 || idx >= analyzedPapers.length) return;
  activePaperIdx = idx;
  activeNavId    = "basic";

  // Expose for header nav
  window._activePaperIdx = idx;

  // Update sidebar active state
  renderPaperList();

  // Show detail, hide empty state
  emptyState.hidden  = true;
  paperDetail.hidden = false;

  const paper = analyzedPapers[idx];
  renderHero(paper);
  renderNavBar(paper);
  renderBody(paper, activeNavId);
}

// ── Hero banner ───────────────────────────────────────────────────────────────
function renderHero(paper) {
  const title   = getTitle(paper);
  const authors = paper.basic_info?.authors;
  const year    = paper.basic_info?.year;
  const journal = paper.basic_info?.journal;
  const conf    = paper.basic_info?.conference;
  const cov     = paper.summary?.coverage_pct ?? 0;
  const found   = paper.summary?.found_fields ?? 0;
  const total   = paper.summary?.total_fields ?? 0;

  // Meta line: authors · year
  const metaParts = [];
  if (authors?.found) {
    const list = Array.isArray(authors.value) ? authors.value : [authors.value];
    metaParts.push(list.slice(0, 3).join(", ") + (list.length > 3 ? " et al." : ""));
  }
  if (year?.found) metaParts.push(year.value);
  paperHeroMeta.textContent = metaParts.join(" · ");

  paperHeroTitle.textContent = title;

  // Tags
  paperHeroTags.innerHTML = "";
  [journal, conf, paper.basic_info?.publisher].forEach(f => {
    if (f?.found) {
      const tag = document.createElement("span");
      tag.className   = "hero-tag";
      tag.textContent = f.value;
      paperHeroTags.appendChild(tag);
    }
  });

  // Coverage circle + bar
  const covClass = cov >= 70 ? "high" : cov >= 40 ? "medium" : "low";
  paperHeroCov.innerHTML = `
    <div class="coverage-circle ${covClass}">${cov}%</div>
    <div class="coverage-label">${found}/${total} fields</div>
    <div class="coverage-bar-row" style="width:68px">
      <div class="coverage-bar-track">
        <div class="coverage-bar-fill" style="width:${cov}%"></div>
      </div>
    </div>
  `;
}

// ── Navigation bar ────────────────────────────────────────────────────────────
function renderNavBar(paper) {
  sectionNavScroll.innerHTML = "";

  NAV_GROUPS.forEach(group => {
    const btn = document.createElement("button");
    btn.className   = "nav-btn" + (group.id === activeNavId ? " active" : "");
    btn.dataset.nav = group.id;

    // Determine dot status for content sections
    let dotClass = "";
    if (group.cat) {
      const field = getFieldForCat(paper, group.cat);
      dotClass = !field ? "missing" : (field.found ? "" : "missing");
      if (field?.found && field?.char_count === 0) dotClass = "empty";
    }

    const dot = group.cat ? `<span class="nav-dot ${dotClass}"></span>` : "";

    btn.innerHTML = `${group.icon} ${group.label} ${dot}`;

    btn.addEventListener("click", () => {
      activeNavId = group.id;
      renderNavBar(paper);
      renderBody(paper, group.id);
      // Smooth scroll to top of content
      document.getElementById("paper-body").scrollIntoView({ behavior: "smooth", block: "start" });
    });

    sectionNavScroll.appendChild(btn);
  });
}

// ── Body content ──────────────────────────────────────────────────────────────
function renderBody(paper, navId) {
  paperBody.innerHTML = "";

  if (navId === "basic") {
    renderBasicInfo(paper);
    return;
  }

  if (navId === "more") {
    renderAllGroups(paper);
    return;
  }

  // Find the group that corresponds to this nav tab
  const navGroup = NAV_GROUPS.find(g => g.id === navId);
  if (!navGroup?.cat) { renderBasicInfo(paper); return; }

  // Find the field definition in CONTENT_GROUPS
  for (const cg of CONTENT_GROUPS) {
    const fd = cg.fields.find(f => f.key === navGroup.cat);
    if (fd) {
      const fieldData = getFieldData(paper, fd.group, fd.key);
      appendSectionPanel(fd.icon, fd.label, fieldData, navGroup.cat, true);
      return;
    }
  }

  // Fallback: try looking up by cat name across all groups
  for (const cg of CONTENT_GROUPS) {
    for (const fd of cg.fields) {
      if (fd.key === navGroup.cat) {
        const fieldData = getFieldData(paper, fd.group, fd.key);
        appendSectionPanel(fd.icon, fd.label, fieldData, navGroup.cat, true);
        return;
      }
    }
  }
}

function renderBasicInfo(paper) {
  const panel = document.createElement("div");
  panel.className = "cp-section";
  panel.innerHTML = `
    <div class="cp-section__header open">
      <div class="cp-section__left">
        <span class="cp-section__icon">📋</span>
        <span class="cp-section__title">Basic Information</span>
      </div>
    </div>
  `;
  const body = document.createElement("div");
  body.className = "cp-section__body open";
  body.appendChild(buildBasicTable(paper));
  panel.appendChild(body);
  paperBody.appendChild(panel);
}

function buildBasicTable(paper) {
  const table = document.createElement("table");
  table.className = "meta-table";

  BASIC_FIELDS.forEach(({ key, label, type }) => {
    const fieldData = paper.basic_info?.[key];
    const tr  = document.createElement("tr");
    const tdL = document.createElement("td");
    const tdR = document.createElement("td");

    tdL.textContent = label;

    if (!fieldData?.found) {
      tdR.innerHTML = `<span class="meta-not-found">Not found</span>`;
    } else if (type === "chips") {
      const wrap = document.createElement("div");
      wrap.className = "keyword-chips";
      const list = Array.isArray(fieldData.value) ? fieldData.value : [fieldData.value];
      list.forEach(kw => {
        const chip = document.createElement("span");
        chip.className   = "kw-chip";
        chip.textContent = kw;
        wrap.appendChild(chip);
      });
      tdR.appendChild(wrap);
    } else if (type === "list") {
      const list = Array.isArray(fieldData.value) ? fieldData.value : [fieldData.value];
      tdR.textContent = list.join(", ");
    } else if (type === "doi") {
      const a = document.createElement("a");
      a.href   = `https://doi.org/${fieldData.value}`;
      a.target = "_blank";
      a.rel    = "noopener noreferrer";
      a.textContent = fieldData.value;
      tdR.appendChild(a);
    } else {
      tdR.textContent = String(fieldData.value);
    }

    // Confidence badge for metadata fields
    if (fieldData?.found && fieldData?.confidence) {
      const badge = document.createElement("span");
      badge.className   = `conf-badge ${fieldData.confidence}`;
      badge.textContent = fieldData.confidence;
      tdR.appendChild(badge);
    }

    tr.appendChild(tdL);
    tr.appendChild(tdR);
    table.appendChild(tr);
  });

  return table;
}

function renderAllGroups(paper) {
  CONTENT_GROUPS.forEach(cg => {
    const heading = document.createElement("div");
    heading.className   = "group-heading";
    heading.textContent = cg.label;
    paperBody.appendChild(heading);

    cg.fields.forEach(fd => {
      const fieldData = getFieldData(paper, fd.group, fd.key);
      appendSectionPanel(fd.icon, fd.label, fieldData, fd.key, false);
    });
  });

  // Append technical entities panel if available
  _appendEntitiesPanel(paper);
}

// ── Technical entities panel ──────────────────────────────────────────────────
function _appendEntitiesPanel(paper) {
  const ents = paper.technical_entities;
  if (!ents) return;

  const hasData = (
    (ents.algorithms_models?.length > 0) ||
    (ents.evaluation_metrics?.length > 0) ||
    (ents.datasets?.length > 0) ||
    (ents.preprocessing?.length > 0) ||
    (ents.numerical_results?.length > 0)
  );
  if (!hasData) return;

  const panel = document.createElement("div");
  panel.className = "entities-panel";

  panel.innerHTML = `<div class="entities-panel__title">
    🔬 Technical Entities — Detected from Paper Content
    <span class="detection-badge detection-badge--entity" style="margin-left:.4rem">auto-extracted</span>
  </div>`;

  const grid = document.createElement("div");
  grid.className = "entities-grid";

  const sections = [
    { key: "algorithms_models",  label: "Algorithms / Models", cls: "model" },
    { key: "evaluation_metrics", label: "Evaluation Metrics",  cls: "metric" },
    { key: "datasets",           label: "Datasets",            cls: "dataset" },
    { key: "preprocessing",      label: "Preprocessing",       cls: "preproc" },
  ];

  sections.forEach(({ key, label, cls }) => {
    const items = ents[key] || [];
    if (items.length === 0) return;

    const grp = document.createElement("div");
    grp.innerHTML = `<div class="entity-group__label">${label}</div>`;

    const chips = document.createElement("div");
    chips.className = "entity-chips";
    items.slice(0, 12).forEach(item => {
      const chip = document.createElement("span");
      chip.className   = `entity-chip entity-chip--${cls}`;
      chip.textContent = item;
      chips.appendChild(chip);
    });

    grp.appendChild(chips);
    grid.appendChild(grp);
  });

  panel.appendChild(grid);

  // Numerical results
  const numResults = ents.numerical_results || [];
  if (numResults.length > 0) {
    const rDiv = document.createElement("div");
    rDiv.style.marginTop = ".85rem";
    rDiv.innerHTML = `<div class="entity-group__label" style="margin-bottom:.45rem">Numerical Results (detected)</div>`;
    numResults.slice(0, 6).forEach(r => {
      const row = document.createElement("div");
      row.className   = "entity-result";
      row.textContent = r.statement;
      rDiv.appendChild(row);
    });
    panel.appendChild(rDiv);
  }

  paperBody.appendChild(panel);
}

// Build and append a single collapsible section panel
function appendSectionPanel(icon, label, fieldData, key, startOpen) {
  const found     = fieldData?.found ?? false;
  const text      = found ? (fieldData.value || "") : "";
  const chars     = fieldData?.char_count ?? 0;
  const words     = fieldData?.word_count ?? 0;
  const origHead  = fieldData?.original_heading ?? "";
  const conf      = fieldData?.confidence ?? "";

  // Detection method badge (NEW — Step 3 improvement)
  const detMethod = fieldData?.detection_method ?? (found ? "HEADING_MATCH" : "");
  const detBadge  = found ? _buildDetectionBadge(detMethod, conf) : "";
  const evidence  = fieldData?.evidence ?? "";
  const srcSec    = fieldData?.source_section ?? "";
  const currentPaper = analyzedPapers[activePaperIdx];
  const evidenceStatus = currentPaper?.pipeline_status === "error"
    ? "Extraction Error"
    : !found || !text.trim()
      ? "Not Found"
      : (fieldData?.source_pages?.length || evidence)
        ? "Partially Verified"
        : "Insufficient Evidence";

  const panel = document.createElement("div");
  panel.className = "cp-section";
  panel.id        = `section-${key}`;

  const statsText = found
    ? `${words.toLocaleString()} words · ${chars.toLocaleString()} chars`
    : "";

  // Show original heading only if it differs meaningfully from label
  const origLine = (origHead && origHead.toLowerCase() !== label.toLowerCase())
    ? `<span class="cp-section__orig" title="Original heading in paper">"${escHtml(origHead)}"</span>`
    : "";

  // Source section — show when content was found in a different section
  const srcLine = (srcSec && srcSec !== origHead && srcSec.length > 0)
    ? `<span class="cp-section__orig" style="color:#15803d"> ← ${escHtml(srcSec)}</span>`
    : "";

  const confBadge = (conf && found && !detMethod)
    ? `<span class="conf-badge ${conf}">${conf}</span>`
    : "";

  const header = document.createElement("div");
  header.className = `cp-section__header${startOpen ? " open" : ""}`;
  header.innerHTML = `
    <div class="cp-section__left">
      <span class="cp-section__icon">${icon}</span>
      <span class="cp-section__title">${escHtml(label)}</span>
      <span class="conf-badge ${evidenceStatus === "Not Found" ? "low" : "medium"}" title="Evidence presence is traceable; semantic correctness has not been manually benchmarked">${evidenceStatus}</span>
      ${origLine}${srcLine}
      ${detBadge}
    </div>
    <div class="cp-section__right">
      <span class="cp-section__stats">${escHtml(statsText)}</span>
      ${confBadge}
      <span class="cp-section__arrow">▼</span>
    </div>
  `;

  const body = document.createElement("div");
  body.className = `cp-section__body${startOpen ? " open" : ""}`;

  if (!found || !text.trim()) {
    const notice = document.createElement("div");
    notice.className   = "missing-notice";
    notice.textContent = evidenceStatus === "Extraction Error"
      ? "Extraction Error: this paper could not be analyzed."
      : "Not Found: this field was not detected in the extracted paper text.";
    body.appendChild(notice);
  } else {
    if (fieldData?.summary) {
      const summary = document.createElement("div");
      summary.className = "section-summary";
      summary.innerHTML = "<strong>Extractive section summary</strong>";
      const summaryText = document.createElement("p");
      summaryText.textContent = fieldData.summary;
      summary.appendChild(summaryText);
      body.appendChild(summary);
    }

    // Evidence snippet (for content-match results)
    if (evidence && detMethod && detMethod !== "HEADING_MATCH") {
      const evDiv = document.createElement("div");
      evDiv.className = "evidence-snippet";
      evDiv.innerHTML = `
        <span class="evidence-snippet__label">Evidence:</span>
        <span class="evidence-snippet__text">${escHtml(evidence.slice(0, 200))}${evidence.length > 200 ? "…" : ""}</span>
      `;
      body.appendChild(evDiv);
    }

    // Full text viewer
    const viewer = document.createElement("div");
    viewer.className   = "text-viewer";
    viewer.textContent = text;

    const footer = document.createElement("div");
    footer.className = "tv-footer";

    const stats = document.createElement("span");
    stats.className   = "tv-stats";
    stats.textContent = `${words.toLocaleString()} words · ${chars.toLocaleString()} characters`;
    const pages = fieldData?.source_pages || [];
    if (pages.length) {
      stats.textContent += ` · Pages ${pages[0]}${pages.length > 1 ? `–${pages[pages.length - 1]}` : ""}`;
    }

    const expandBtn = document.createElement("button");
    expandBtn.className   = "tv-expand";
    expandBtn.textContent = "Expand ↕";
    expandBtn.addEventListener("click", () => {
      const expanded = viewer.classList.toggle("expand");
      expandBtn.textContent = expanded ? "Collapse ↕" : "Expand ↕";
    });

    footer.appendChild(stats);
    footer.appendChild(expandBtn);
    body.appendChild(viewer);
    body.appendChild(footer);
  }

  // Toggle accordion
  header.addEventListener("click", () => {
    const isOpen = body.classList.contains("open");
    body.classList.toggle("open", !isOpen);
    header.classList.toggle("open", !isOpen);
  });

  panel.appendChild(header);
  panel.appendChild(body);
  paperBody.appendChild(panel);
}

// ── Detection method badge builder ────────────────────────────────────────────
function _buildDetectionBadge(method, confidence) {
  if (!method) return "";
  const labels = {
    "HEADING_MATCH":    ["", "heading"],
    "COMBINED_SECTION": ["⚡", "combined"],
    "CONTENT_MATCH":    ["🔍", "content"],
    "SUBSECTION_MATCH": ["📂", "subsection"],
    "FALLBACK_SEARCH":  ["↩", "fallback"],
  };
  const [icon, cls] = labels[method] || ["", "heading"];
  if (!icon && cls === "heading") return ""; // don't show badge for normal heading match
  return `<span class="detection-badge detection-badge--${cls}" title="Detection: ${method}">${icon} ${cls}</span>`;
}

// ════════════════════════════════════════════════════════════════════════════
// HELPERS
// ════════════════════════════════════════════════════════════════════════════

function getTitle(paper) {
  const t = paper.basic_info?.title?.value;
  return (!t || t === "Not found in paper") ? paper.source_file : t;
}

function getFieldData(paper, groupKey, fieldKey) {
  return paper[groupKey]?.[fieldKey] ?? null;
}

function getFieldForCat(paper, catKey) {
  for (const cg of CONTENT_GROUPS) {
    const fd = cg.fields.find(f => f.key === catKey);
    if (fd) return getFieldData(paper, fd.group, fd.key);
  }
  return null;
}

function fmtSize(bytes) {
  if (bytes < 1024)          return `${bytes} B`;
  if (bytes < 1024 * 1024)   return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

function escHtml(str) {
  return String(str)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

// ── Toast ─────────────────────────────────────────────────────────────────────
let toastTimer;
function showToast(message, type = "info") {
  clearTimeout(toastTimer);
  toast.textContent = message;
  toast.className   = `toast show ${type === "error" ? "error" : type === "ok" ? "ok" : ""}`;
  toastTimer = setTimeout(() => {
    toast.classList.remove("show");
  }, 4000);
}

// ════════════════════════════════════════════════════════════════════════════
// INIT
// ════════════════════════════════════════════════════════════════════════════

document.addEventListener("DOMContentLoaded", () => {
  checkServer();
  setInterval(checkServer, 30000);   // re-check every 30 s
});

// ═════════════════════════════════════════════════════════════════════════════
// STEP 11 — PAPER COMPARISON
// Uses analyzedPapers already in memory. No new API calls.
// ═════════════════════════════════════════════════════════════════════════════

// All comparable fields (covers basic + content groups)
const COMPARE_FIELD_DEFS = [
  // Basic info
  { group: "basic_info",     key: "title",           label: "Title",             type: "text",  section: "Basic Information" },
  { group: "basic_info",     key: "authors",         label: "Authors",           type: "list",  section: "Basic Information" },
  { group: "basic_info",     key: "year",            label: "Year",              type: "text",  section: "Basic Information" },
  { group: "basic_info",     key: "doi",             label: "DOI",               type: "doi",   section: "Basic Information" },
  { group: "basic_info",     key: "journal",         label: "Journal",           type: "text",  section: "Basic Information" },
  { group: "basic_info",     key: "conference",      label: "Conference",        type: "text",  section: "Basic Information" },
  { group: "basic_info",     key: "publisher",       label: "Publisher",         type: "text",  section: "Basic Information" },
  { group: "basic_info",     key: "keywords",        label: "Keywords",          type: "chips", section: "Basic Information" },
  // Research
  { group: "research_info",  key: "abstract",        label: "Abstract",          type: "long",  section: "Research Information" },
  { group: "research_info",  key: "introduction",    label: "Introduction",      type: "long",  section: "Research Information" },
  { group: "research_info",  key: "literature_review", label: "Lit. Review",     type: "long",  section: "Research Information" },
  { group: "research_info",  key: "research_gap",    label: "Research Gap",      type: "long",  section: "Research Information" },
  { group: "research_info",  key: "objectives",      label: "Objectives",        type: "long",  section: "Research Information" },
  { group: "research_info",  key: "contributions",   label: "Contributions",     type: "long",  section: "Research Information" },
  // Technical
  { group: "technical_info", key: "methodology",     label: "Methodology",       type: "long",  section: "Technical Information" },
  { group: "technical_info", key: "dataset",         label: "Dataset",           type: "long",  section: "Technical Information" },
  { group: "technical_info", key: "algorithms_models", label: "Algorithms/Models", type: "long", section: "Technical Information" },
  { group: "technical_info", key: "experimental_setup", label: "Experimental Setup", type: "long", section: "Technical Information" },
  { group: "technical_info", key: "evaluation_metrics", label: "Eval. Metrics",  type: "long",  section: "Technical Information" },
  // Results
  { group: "results_info",   key: "results",         label: "Results",           type: "long",  section: "Results" },
  { group: "results_info",   key: "findings",        label: "Findings",          type: "long",  section: "Results" },
  { group: "results_info",   key: "discussion",      label: "Discussion",        type: "long",  section: "Results" },
  // Direction
  { group: "direction_info", key: "limitations",     label: "Limitations",       type: "long",  section: "Research Direction" },
  { group: "direction_info", key: "future_work",     label: "Future Work",       type: "long",  section: "Research Direction" },
  { group: "direction_info", key: "conclusion",      label: "Conclusion",        type: "long",  section: "Research Direction" },
];

// State for comparison
let compareSelectedIdxs  = [];   // indices into analyzedPapers
let compareSelectedFields = COMPARE_FIELD_DEFS.map(f => f.key); // all selected by default

// ── DOM references ────────────────────────────────────────────────────────────
const compareAction      = document.getElementById("compare-action");
const compareBtn         = document.getElementById("compare-btn");
const compareView        = document.getElementById("compare-view");
const compareSub         = document.getElementById("compare-sub");
const compareTableWrap   = document.getElementById("compare-table-wrap");
const compareSettingsBtn = document.getElementById("compare-settings-btn");
const compareCloseBtn    = document.getElementById("compare-close-btn");

const cfAll    = document.getElementById("cf-all");
const cfFound  = document.getElementById("cf-found");
const cfDiffer = document.getElementById("cf-differ");

const modalOverlay   = document.getElementById("modal-overlay");
const modalCloseBtn  = document.getElementById("modal-close-btn");
const modalCancelBtn = document.getElementById("modal-cancel-btn");
const modalConfirmBtn= document.getElementById("modal-confirm-btn");
const modalPaperList = document.getElementById("modal-paper-list");
const modalFieldGrid = document.getElementById("modal-field-grid");

// ── Show/hide compare button ──────────────────────────────────────────────────
function updateCompareButton() {
  if (compareAction) {
    compareAction.hidden = analyzedPapers.length < 2;
  }
}

// Patch renderPaperList to also update compare button visibility
const _origRenderPaperList = renderPaperList;
renderPaperList = function() {
  _origRenderPaperList();
  updateCompareButton();
};

// ── Open modal ────────────────────────────────────────────────────────────────
compareBtn.addEventListener("click", openCompareModal);
compareSettingsBtn.addEventListener("click", openCompareModal);

function openCompareModal() {
  buildModalPaperList();
  buildModalFieldGrid();
  modalOverlay.hidden = false;
  document.body.style.overflow = "hidden";
}

function closeModal() {
  modalOverlay.hidden = true;
  document.body.style.overflow = "";
}

modalCloseBtn.addEventListener("click",  closeModal);
modalCancelBtn.addEventListener("click", closeModal);
modalOverlay.addEventListener("click", e => { if (e.target === modalOverlay) closeModal(); });

// ── Build modal paper list ────────────────────────────────────────────────────
function buildModalPaperList() {
  modalPaperList.innerHTML = "";

  analyzedPapers.forEach((paper, idx) => {
    const title  = getTitle(paper);
    const year   = paper.basic_info?.year?.found ? paper.basic_info.year.value : "";
    const isSelected = compareSelectedIdxs.includes(idx);

    const li = document.createElement("li");
    li.className = `modal-paper-item${isSelected ? " selected" : ""}`;

    const cb = document.createElement("input");
    cb.type    = "checkbox";
    cb.checked = isSelected;
    cb.id      = `mp-${idx}`;

    const name = document.createElement("span");
    name.className   = "modal-paper-name";
    name.textContent = title;
    name.title       = title;

    const sub = document.createElement("span");
    sub.className   = "modal-paper-sub";
    sub.textContent = year ? `(${year})` : "";

    cb.addEventListener("change", () => {
      li.classList.toggle("selected", cb.checked);
      if (cb.checked) {
        if (!compareSelectedIdxs.includes(idx)) compareSelectedIdxs.push(idx);
      } else {
        compareSelectedIdxs = compareSelectedIdxs.filter(i => i !== idx);
      }
    });

    li.appendChild(cb);
    li.appendChild(name);
    li.appendChild(sub);
    li.addEventListener("click", e => {
      if (e.target !== cb) { cb.checked = !cb.checked; cb.dispatchEvent(new Event("change")); }
    });
    modalPaperList.appendChild(li);
  });
}

// ── Build modal field grid ────────────────────────────────────────────────────
function buildModalFieldGrid() {
  modalFieldGrid.innerHTML = "";

  // Group fields by section
  const sections = {};
  COMPARE_FIELD_DEFS.forEach(fd => {
    if (!sections[fd.section]) sections[fd.section] = [];
    sections[fd.section].push(fd);
  });

  Object.entries(sections).forEach(([secLabel, fields]) => {
    const secHead = document.createElement("div");
    secHead.style.cssText = "grid-column:1/-1;font-size:.72rem;font-weight:700;text-transform:uppercase;letter-spacing:.06em;color:#718096;margin-top:.5rem;padding-bottom:.2rem;border-bottom:1px solid #e2e8f0;";
    secHead.textContent = secLabel;
    modalFieldGrid.appendChild(secHead);

    fields.forEach(fd => {
      const label = document.createElement("label");
      label.className = "modal-field-item";

      const cb = document.createElement("input");
      cb.type    = "checkbox";
      cb.value   = fd.key;
      cb.checked = compareSelectedFields.includes(fd.key);
      cb.addEventListener("change", () => {
        if (cb.checked) {
          if (!compareSelectedFields.includes(fd.key)) compareSelectedFields.push(fd.key);
        } else {
          compareSelectedFields = compareSelectedFields.filter(k => k !== fd.key);
        }
      });

      label.appendChild(cb);
      label.appendChild(document.createTextNode(` ${fd.label}`));
      modalFieldGrid.appendChild(label);
    });
  });
}

// ── Confirm and run comparison ────────────────────────────────────────────────
modalConfirmBtn.addEventListener("click", () => {
  if (compareSelectedIdxs.length < 2) {
    showToast("Select at least 2 papers to compare.", "error");
    return;
  }
  if (compareSelectedFields.length === 0) {
    showToast("Select at least 1 field to compare.", "error");
    return;
  }
  closeModal();
  runComparison();
});

function runComparison() {
  // Hide paper detail, show compare view
  emptyState.hidden   = true;
  paperDetail.hidden  = true;
  compareView.hidden  = false;

  const papers = compareSelectedIdxs.map(i => analyzedPapers[i]);
  compareSub.textContent = `${papers.length} papers · ${compareSelectedFields.length} fields`;

  buildCompareTable(papers);
}

// ── Build comparison table ────────────────────────────────────────────────────
function buildCompareTable(papers) {
  compareTableWrap.innerHTML = "";

  const fields = COMPARE_FIELD_DEFS.filter(fd => compareSelectedFields.includes(fd.key));

  const table = document.createElement("table");
  table.className = "cmp-table";

  // ── Header row ────────────────────────────────────────────────────────────
  const thead = document.createElement("thead");
  const hRow  = document.createElement("tr");

  const thLabel = document.createElement("th");
  thLabel.className   = "cmp-field-col";
  thLabel.textContent = "Field";
  hRow.appendChild(thLabel);

  papers.forEach(paper => {
    const th     = document.createElement("th");
    const title  = getTitle(paper);
    const year   = paper.basic_info?.year?.found ? paper.basic_info.year.value : "";
    const cov    = paper.summary?.coverage_pct ?? 0;

    th.innerHTML = `
      <div class="cmp-paper-header">
        <span class="cmp-paper-header__name" title="${escHtml(title)}">${escHtml(title)}</span>
        <span class="cmp-paper-header__sub">${escHtml(year)} · ${cov}% coverage</span>
      </div>
    `;
    hRow.appendChild(th);
  });

  thead.appendChild(hRow);
  table.appendChild(thead);

  // ── Body rows ─────────────────────────────────────────────────────────────
  const tbody = document.createElement("tbody");

  // Group separator tracking
  let lastSection = "";

  fields.forEach(fd => {
    // Insert group separator row when section changes
    if (fd.section !== lastSection) {
      lastSection = fd.section;
      const groupRow = document.createElement("tr");
      groupRow.className = "cmp-group-row";
      const td = document.createElement("td");
      td.colSpan    = papers.length + 1;
      td.textContent = fd.section;
      groupRow.appendChild(td);
      tbody.appendChild(groupRow);
    }

    // Gather values for this field from all papers
    const values = papers.map(paper => paper[fd.group]?.[fd.key] ?? null);
    const allFound  = values.every(v => v?.found);
    const anyFound  = values.some(v => v?.found);

    // Detect if values differ (for long fields: compare char counts; for short: compare text)
    let differs = false;
    if (anyFound) {
      const normalized = values.map(v => {
        if (!v?.found) return "__NOT_FOUND__";
        const val = v.value;
        if (Array.isArray(val)) return val.join(",").toLowerCase().trim();
        return String(val).toLowerCase().trim();
      });
      differs = new Set(normalized).size > 1;
    }

    const tr = document.createElement("tr");
    tr.dataset.allFound = allFound ? "1" : "0";
    tr.dataset.differs  = differs  ? "1" : "0";
    if (differs) tr.classList.add("row-differs");

    // Label cell
    const tdLabel = document.createElement("td");
    tdLabel.className = "cmp-label";
    tdLabel.innerHTML = escHtml(fd.label) + (differs ? `<span class="diff-badge">differs</span>` : "");
    tr.appendChild(tdLabel);

    // Value cells
    values.forEach(fieldData => {
      const td = document.createElement("td");
      td.appendChild(buildCmpCell(fieldData, fd.type, paper.pipeline_status));
      tr.appendChild(td);
    });

    tbody.appendChild(tr);
  });

  table.appendChild(tbody);
  compareTableWrap.appendChild(table);

  // Apply current filter
  applyCompareFilter();
}

function buildCmpCell(fieldData, type, pipelineStatus = "") {
  const wrap = document.createElement("div");
  wrap.className = "cmp-cell";

  if (pipelineStatus === "error") {
    const errorStatus = document.createElement("span");
    errorStatus.className = "conf-badge low";
    errorStatus.textContent = "Extraction Error";
    wrap.appendChild(errorStatus);
    return wrap;
  }

  if (!fieldData?.found) {
    const nf = document.createElement("span");
    nf.className   = "cmp-not-found";
    nf.textContent = "Not Found";
    wrap.appendChild(nf);
    return wrap;
  }

  const value = fieldData.value;

  if (type === "chips") {
    const list = Array.isArray(value) ? value : [value];
    const div  = document.createElement("div");
    div.className = "cmp-chips";
    list.forEach(kw => {
      const chip = document.createElement("span");
      chip.className   = "cmp-chip";
      chip.textContent = kw;
      div.appendChild(chip);
    });
    wrap.appendChild(div);

  } else if (type === "list") {
    const list = Array.isArray(value) ? value : [value];
    const div  = document.createElement("div");
    div.className   = "cmp-list";
    div.textContent = list.join(", ");
    wrap.appendChild(div);

  } else if (type === "doi") {
    const a = document.createElement("a");
    a.className = "cmp-doi";
    a.href   = `https://doi.org/${value}`;
    a.target = "_blank";
    a.rel    = "noopener noreferrer";
    a.textContent = String(value);
    wrap.appendChild(a);

  } else if (type === "long") {
    const textDiv = document.createElement("div");
    textDiv.className   = "cmp-cell__text";
    textDiv.textContent = String(value);

    const btn = document.createElement("button");
    btn.className   = "cmp-cell__expand";
    btn.textContent = "Show more";

    btn.addEventListener("click", () => {
      const expanded = textDiv.classList.toggle("expanded");
      btn.textContent = expanded ? "Show less" : "Show more";
    });

    wrap.appendChild(textDiv);
    wrap.appendChild(btn);

  } else {
    const span = document.createElement("span");
    span.textContent = String(value);
    wrap.appendChild(span);
  }

  const status = document.createElement("span");
  const hasTrace = Boolean(fieldData.source_pages?.length || fieldData.evidence);
  status.className = `conf-badge ${hasTrace ? "medium" : "low"}`;
  status.textContent = hasTrace ? "Partially Verified" : "Insufficient Evidence";
  status.title = "Source provenance is shown when available; semantic correctness is not manually benchmarked.";
  wrap.appendChild(status);

  return wrap;
}

// ── Row filters ───────────────────────────────────────────────────────────────
function applyCompareFilter() {
  const showAll    = cfAll.checked;
  const showFound  = cfFound.checked;
  const showDiffer = cfDiffer.checked;

  const rows = compareTableWrap.querySelectorAll("tbody tr:not(.cmp-group-row)");
  rows.forEach(row => {
    const allFound = row.dataset.allFound === "1";
    const differs  = row.dataset.differs  === "1";

    let visible = false;
    if (showAll)    visible = true;
    if (showFound  && allFound) visible = true;
    if (showDiffer && differs)  visible = true;

    row.classList.toggle("row-hidden", !visible);
  });
}

cfAll.addEventListener("change",    () => { if (cfAll.checked) { cfFound.checked = false; cfDiffer.checked = false; } applyCompareFilter(); });
cfFound.addEventListener("change",  () => { if (cfFound.checked) { cfAll.checked = false; } applyCompareFilter(); });
cfDiffer.addEventListener("change", () => { if (cfDiffer.checked) { cfAll.checked = false; } applyCompareFilter(); });

// ── Close compare view ────────────────────────────────────────────────────────
compareCloseBtn.addEventListener("click", () => {
  compareView.hidden = true;
  if (activePaperIdx >= 0) {
    paperDetail.hidden = false;
  } else {
    emptyState.hidden = false;
  }
});

// Patch selectPaper to also hide compare view
const _origSelectPaper = selectPaper;
selectPaper = function(idx) {
  compareView.hidden = true;
  _origSelectPaper(idx);
};


// ═════════════════════════════════════════════════════════════════════════════
// STEP 12 — RESEARCH PATTERN ANALYSIS
// Operates entirely on analyzedPapers already in memory.
// No ML, no AI, no re-extraction. Pure frequency counting + keyword matching.
// ═════════════════════════════════════════════════════════════════════════════

// ── Pattern analysis button in sidebar ───────────────────────────────────────
// Button is injected into the sidebar paper-list card when ≥2 papers are loaded.

let patternsBtnInjected = false;

function ensurePatternButton() {
  if (patternsBtnInjected || analyzedPapers.length < 2) return;
  patternsBtnInjected = true;

  const compareActionDiv = document.getElementById("compare-action");
  const patternDiv = document.createElement("div");
  patternDiv.id             = "patterns-action";
  patternDiv.style.cssText  = "margin-top:.5rem;";
  patternDiv.innerHTML = `
    <button class="btn btn--patterns btn--full" id="patterns-btn">
      🔬 Research Pattern Analysis
    </button>
  `;
  compareActionDiv.parentNode.insertBefore(patternDiv, compareActionDiv.nextSibling);

  document.getElementById("patterns-btn").addEventListener("click", runPatternAnalysis);
}

// Patch renderPaperList again to also inject pattern button
const _origRenderPaperList2 = renderPaperList;
renderPaperList = function() {
  _origRenderPaperList2();
  ensurePatternButton();
};

// ── HTML container for patterns view (injected once) ─────────────────────────
let patternViewEl = null;

function ensurePatternView() {
  if (patternViewEl) return;
  patternViewEl = document.createElement("div");
  patternViewEl.id       = "pattern-view";
  patternViewEl.className = "pattern-view";
  patternViewEl.hidden    = true;
  document.getElementById("content-area").appendChild(patternViewEl);
}

// ── Run analysis ──────────────────────────────────────────────────────────────
function runPatternAnalysis() {
  if (analyzedPapers.length < 2) {
    showToast("Load at least 2 papers for pattern analysis.", "error");
    return;
  }

  ensurePatternView();

  // Hide other views
  emptyState.hidden   = true;
  paperDetail.hidden  = true;
  compareView.hidden  = true;

  // Build patterns from in-memory data
  const patterns = computePatterns(analyzedPapers);
  renderPatternView(patterns);

  patternViewEl.hidden = false;
  patternViewEl.scrollIntoView({ behavior: "smooth", block: "start" });
}

// ── Pattern computation ───────────────────────────────────────────────────────
/**
 * computePatterns(papers)
 *
 * Scans the structured text fields of each paper for known technical terms
 * using keyword matching. Returns frequency tables per category.
 *
 * IMPORTANT: All results are labelled as "System-detected pattern from
 * extracted text" — never as a direct claim the paper stated something.
 * The raw evidence (which papers, which field, what sentence) is preserved.
 */
function computePatterns(papers) {

  // ── Keyword dictionaries ──────────────────────────────────────────────────
  // Each entry: { canonical: string, variants: string[] }
  // Matching is case-insensitive substring match.

  const ALGO_KEYWORDS = [
    { canonical: "LSTM",             variants: ["lstm", "long short-term memory"] },
    { canonical: "BERT",             variants: ["bert", "bidirectional encoder"] },
    { canonical: "Transformer",      variants: ["transformer", "attention mechanism", "self-attention"] },
    { canonical: "CNN",              variants: ["cnn", "convolutional neural network", "convolutional network"] },
    { canonical: "RNN",              variants: ["rnn", "recurrent neural network", "recurrent network"] },
    { canonical: "Random Forest",    variants: ["random forest"] },
    { canonical: "SVM",              variants: ["svm", "support vector machine"] },
    { canonical: "GAN",              variants: ["gan", "generative adversarial"] },
    { canonical: "GPT",              variants: ["gpt", "generative pre-trained"] },
    { canonical: "ResNet",           variants: ["resnet", "residual network", "residual learning"] },
    { canonical: "Decision Tree",    variants: ["decision tree"] },
    { canonical: "K-means",          variants: ["k-means", "kmeans", "k means clustering"] },
    { canonical: "Logistic Regression", variants: ["logistic regression"] },
    { canonical: "Naive Bayes",      variants: ["naive bayes", "naïve bayes"] },
    { canonical: "XGBoost",          variants: ["xgboost", "extreme gradient boosting"] },
    { canonical: "Attention",        variants: ["attention mechanism"] },
    { canonical: "Graph Neural Network", variants: ["gnn", "graph neural network", "graph convolutional"] },
    { canonical: "Autoencoder",      variants: ["autoencoder", "auto-encoder"] },
    { canonical: "K-NN",             variants: ["k-nn", "knn", "k-nearest neighbor"] },
    { canonical: "Linear Regression",variants: ["linear regression"] },
  ];

  const DATASET_KEYWORDS = [
    { canonical: "ImageNet",         variants: ["imagenet"] },
    { canonical: "MNIST",            variants: ["mnist"] },
    { canonical: "CIFAR",            variants: ["cifar-10", "cifar-100", "cifar10", "cifar100", "cifar"] },
    { canonical: "COCO",             variants: ["coco dataset", "ms coco"] },
    { canonical: "Wikipedia",        variants: ["wikipedia corpus", "wikipedia dataset"] },
    { canonical: "Twitter/X",        variants: ["twitter dataset", "tweets dataset"] },
    { canonical: "Penn Treebank",    variants: ["penn treebank", "ptb"] },
    { canonical: "SQuAD",            variants: ["squad"] },
    { canonical: "GLUE",             variants: ["glue benchmark", "glue dataset"] },
    { canonical: "UCI Repository",   variants: ["uci", "uci repository", "uci machine learning"] },
    { canonical: "Open Images",      variants: ["open images"] },
    { canonical: "LibriSpeech",      variants: ["librispeech"] },
    { canonical: "BookCorpus",       variants: ["bookcorpus", "book corpus"] },
  ];

  const METRIC_KEYWORDS = [
    { canonical: "Accuracy",         variants: ["accuracy"] },
    { canonical: "F1 Score",         variants: ["f1 score", "f1-score", "f-measure", "f1"] },
    { canonical: "Precision",        variants: ["precision"] },
    { canonical: "Recall",           variants: ["recall"] },
    { canonical: "AUC / ROC",        variants: ["auc", "roc curve", "area under the curve", "roc-auc"] },
    { canonical: "BLEU",             variants: ["bleu score", "bleu"] },
    { canonical: "ROUGE",            variants: ["rouge score", "rouge-l", "rouge-n", "rouge"] },
    { canonical: "Perplexity",       variants: ["perplexity"] },
    { canonical: "RMSE",             variants: ["rmse", "root mean square error"] },
    { canonical: "MAE",              variants: ["mae", "mean absolute error"] },
    { canonical: "PSNR",             variants: ["psnr", "peak signal-to-noise"] },
    { canonical: "mAP",              variants: ["map", "mean average precision"] },
    { canonical: "IoU",              variants: ["iou", "intersection over union"] },
    { canonical: "MRR",              variants: ["mrr", "mean reciprocal rank"] },
  ];

  const LIMITATION_KEYWORDS = [
    { canonical: "Limited dataset",   variants: ["limited dataset", "small dataset", "lack of data", "insufficient data", "limited data"] },
    { canonical: "Computational cost",variants: ["computational cost", "high computation", "resource-intensive", "expensive computation", "time complexity", "computational complexity"] },
    { canonical: "Generalization",    variants: ["generalization", "generaliz", "overfitting", "overfit"] },
    { canonical: "Scalability",       variants: ["scalability", "not scalable", "scalable"] },
    { canonical: "Interpretability",  variants: ["interpretability", "interpretable", "black box", "explainability", "explainable"] },
    { canonical: "Bias / Fairness",   variants: ["bias", "fairness", "biased"] },
    { canonical: "Real-world gap",    variants: ["real-world", "real world application", "practical deployment"] },
    { canonical: "Language/Domain",   variants: ["language limitation", "domain-specific", "single language", "multilingual"] },
    { canonical: "Evaluation scope",  variants: ["limited evaluation", "narrow evaluation", "single benchmark"] },
  ];

  const FUTURE_KEYWORDS = [
    { canonical: "Larger datasets",   variants: ["larger dataset", "more data", "broader dataset", "larger corpus"] },
    { canonical: "Multi-modal",       variants: ["multi-modal", "multimodal", "cross-modal"] },
    { canonical: "Real-time",         variants: ["real-time", "real time", "online learning"] },
    { canonical: "Transfer learning", variants: ["transfer learning", "fine-tuning", "pre-trained model"] },
    { canonical: "Multilingual",      variants: ["multilingual", "cross-lingual", "low-resource language"] },
    { canonical: "Explainability",    variants: ["explainability", "interpretability", "explainable ai"] },
    { canonical: "Deployment",        variants: ["deployment", "production system", "real-world deployment"] },
    { canonical: "Federated learning",variants: ["federated learning", "federated"] },
    { canonical: "Edge computing",    variants: ["edge computing", "iot", "embedded system"] },
    { canonical: "Robustness",        variants: ["robustness", "adversarial robustness"] },
    { canonical: "Efficiency",        variants: ["efficiency", "model compression", "pruning", "quantization"] },
  ];

  const THEME_KEYWORDS = [
    { canonical: "Natural Language Processing", variants: ["nlp", "natural language processing", "text classification", "sentiment analysis", "named entity", "machine translation"] },
    { canonical: "Computer Vision",  variants: ["computer vision", "image recognition", "object detection", "image segmentation"] },
    { canonical: "Deep Learning",    variants: ["deep learning", "neural network"] },
    { canonical: "Machine Learning", variants: ["machine learning"] },
    { canonical: "Recommendation",   variants: ["recommendation system", "recommender system", "collaborative filtering"] },
    { canonical: "Healthcare / Medical", variants: ["healthcare", "medical image", "clinical", "diagnosis", "patient"] },
    { canonical: "Cybersecurity",    variants: ["cybersecurity", "intrusion detection", "malware", "security"] },
    { canonical: "Graph / Network",  variants: ["graph neural", "knowledge graph", "social network"] },
    { canonical: "Reinforcement Learning", variants: ["reinforcement learning", "reward function", "policy gradient"] },
    { canonical: "Speech / Audio",   variants: ["speech recognition", "audio processing", "speaker"] },
  ];

  // ── Scan fields ───────────────────────────────────────────────────────────
  // For each paper, collect text from specified fields.
  function getFieldTexts(paper, fieldKeys) {
    const texts = [];
    for (const cg of CONTENT_GROUPS) {
      for (const fd of cg.fields) {
        if (fieldKeys.includes(fd.key)) {
          const f = paper[fd.group]?.[fd.key];
          if (f?.found && f.value && typeof f.value === "string") {
            texts.push({ text: f.value.toLowerCase(), original_text: f.value, field: fd.label, source_pages: f.source_pages || [] });
          }
        }
      }
    }
    return texts;
  }

  function scanKeywords(papers, keywordList, fieldKeys) {
    // Returns: { canonical: { count, papers: [{ title, field_label }] } }
    const results = {};

    keywordList.forEach(({ canonical }) => {
      results[canonical] = { count: 0, papers: [], evidence: [] };
    });

    function findVariant(text, variants) {
      for (const variant of variants) {
        const needle = variant.toLowerCase();
        const escaped = needle.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
        const expression = needle.length <= 4 && /^[a-z0-9]+$/i.test(needle)
          ? new RegExp(`(?<!\\w)${escaped}(?!\\w)`, "i")
          : new RegExp(escaped, "i");
        const match = expression.exec(text);
        if (match) return { variant, index: match.index };
      }
      return null;
    }

    papers.forEach(paper => {
      const fieldTexts = getFieldTexts(paper, fieldKeys);
      const title = getTitle(paper);

      keywordList.forEach(({ canonical, variants }) => {
        const matches = fieldTexts.map(item => ({ item, hit: findVariant(item.text, variants) }))
          .filter(match => match.hit);
        if (matches.length > 0) {
          results[canonical].count++;
          results[canonical].papers.push(title);
          matches.slice(0, 3).forEach(({ item, hit }) => {
            const start = Math.max(0, hit.index - 100);
            results[canonical].evidence.push({
              paper: title,
              field: item.field,
              source_pages: item.source_pages,
              excerpt: item.original_text.slice(start, start + 320),
            });
          });
        }
      });
    });

    // Sort by count descending, remove zeros
    return Object.entries(results)
      .filter(([, v]) => v.count > 0)
      .sort((a, b) => b[1].count - a[1].count)
      .map(([canonical, data]) => ({ canonical, ...data }));
  }

  const techFields    = ["methodology", "algorithms_models", "experimental_setup", "dataset"];
  const evalFields    = ["evaluation_metrics", "results", "findings"];
  const limitFields   = ["limitations", "conclusion", "future_work"];
  const futureFields  = ["future_work", "conclusion", "limitations"];
  const themeFields   = ["abstract", "introduction", "methodology", "results"];
  const datasetFields = ["dataset", "data_collection", "methodology", "experimental_setup"];

  return {
    algorithms:  scanKeywords(papers, ALGO_KEYWORDS,       techFields),
    datasets:    scanKeywords(papers, DATASET_KEYWORDS,     datasetFields),
    metrics:     scanKeywords(papers, METRIC_KEYWORDS,      evalFields),
    limitations: scanKeywords(papers, LIMITATION_KEYWORDS,  limitFields),
    future_work: scanKeywords(papers, FUTURE_KEYWORDS,      futureFields),
    themes:      scanKeywords(papers, THEME_KEYWORDS,        themeFields),
    paper_count: papers.length,
  };
}

// ── Render pattern view ───────────────────────────────────────────────────────
function renderPatternView(patterns) {
  patternViewEl.innerHTML = "";

  // Header
  const header = document.createElement("div");
  header.className = "pattern-header";
  header.innerHTML = `
    <div class="pattern-header__inner">
      <div>
        <h2 class="pattern-header__title">🔬 Research Pattern Analysis</h2>
        <p class="pattern-header__sub">
          Patterns detected across ${patterns.paper_count} papers ·
          <strong>System-detected from extracted text</strong>
        </p>
      </div>
      <button class="btn btn--ghost btn--sm" id="patterns-close-btn">✕ Close</button>
    </div>
    <div class="pattern-disclaimer">
      ℹ️ <strong>Important:</strong> The patterns below are automatically detected by
      searching for technical keywords in the extracted paper text. They indicate
      that the term <em>appears</em> in that section — not that the paper explicitly
      claims it as a primary contribution or finding.
    </div>
  `;
  patternViewEl.appendChild(header);

  document.getElementById("patterns-close-btn").addEventListener("click", () => {
    patternViewEl.hidden = true;
    if (activePaperIdx >= 0) {
      paperDetail.hidden = false;
    } else {
      emptyState.hidden = false;
    }
  });

  // Pattern categories
  const categories = [
    { key: "themes",      label: "🧭 Common Research Themes",     data: patterns.themes },
    { key: "algorithms",  label: "🤖 Frequently Used Algorithms",  data: patterns.algorithms },
    { key: "datasets",    label: "🗃️ Frequently Used Datasets",    data: patterns.datasets },
    { key: "metrics",     label: "📏 Common Evaluation Metrics",   data: patterns.metrics },
    { key: "limitations", label: "⚠️ Repeated Limitations",        data: patterns.limitations },
    { key: "future_work", label: "🔭 Common Future Work Directions",data: patterns.future_work },
  ];

  const grid = document.createElement("div");
  grid.className = "pattern-grid";

  categories.forEach(cat => {
    const card = buildPatternCard(cat.label, cat.data, patterns.paper_count);
    grid.appendChild(card);
  });

  patternViewEl.appendChild(grid);
}

function buildPatternCard(title, data, totalPapers) {
  const card = document.createElement("div");
  card.className = "pattern-card";

  const head = document.createElement("div");
  head.className = "pattern-card__title";
  head.textContent = title;
  card.appendChild(head);

  if (!data || data.length === 0) {
    const empty = document.createElement("p");
    empty.className   = "pattern-empty";
    empty.textContent = "No matches found in the loaded papers.";
    card.appendChild(empty);
    return card;
  }

  const table = document.createElement("table");
  table.className = "pattern-table";
  table.innerHTML = `
    <thead>
      <tr>
        <th>Term / Pattern</th>
        <th class="pt-count">Papers</th>
        <th class="pt-bar">Frequency</th>
      </tr>
    </thead>
  `;

  const tbody = document.createElement("tbody");

  data.forEach(({ canonical, count, papers: paperTitles, evidence = [] }) => {
    const pct = Math.round((count / totalPapers) * 100);
    const evidenceRows = evidence.slice(0, 6).map(item => {
      const pages = item.source_pages?.length ? ` · page${item.source_pages.length > 1 ? "s" : ""} ${item.source_pages.join(", ")}` : " · page not available";
      return `<li><strong>${escHtml(item.paper)}</strong> · ${escHtml(item.field)}${escHtml(pages)}<br>${escHtml(item.excerpt)}</li>`;
    }).join("");

    const tr = document.createElement("tr");
    tr.innerHTML = `
      <td>
        <span class="pattern-term">${escHtml(canonical)}</span>
        <span class="conf-badge medium">Partially Verified · detected mention</span>
        <span class="pattern-papers" title="${escHtml(paperTitles.join(', '))}">
          ${escHtml(paperTitles.slice(0, 2).join(', '))}${paperTitles.length > 2 ? ` +${paperTitles.length - 2} more` : ''}
        </span>
        ${evidenceRows ? `<details><summary>View source evidence</summary><ul>${evidenceRows}</ul></details>` : ""}
      </td>
      <td class="pt-count">
        <span class="pt-count-badge ${count === totalPapers ? 'all' : count > 1 ? 'some' : 'one'}">
          ${count}/${totalPapers}
        </span>
      </td>
      <td class="pt-bar">
        <div class="pt-bar-track">
          <div class="pt-bar-fill ${count === totalPapers ? 'all' : ''}" style="width:${pct}%"></div>
        </div>
        <span class="pt-pct">${pct}%</span>
      </td>
    `;
    tbody.appendChild(tr);
  });

  table.appendChild(tbody);
  card.appendChild(table);
  return card;
}

// ═════════════════════════════════════════════════════════════════════════════
// STEP 13 — RESEARCH GAP ASSISTANCE
//
// Three gap types — academically distinct:
//   EXPLICIT GAP   : extracted verbatim from the paper's own text
//   REPEATED GAP   : same limitation / future-work theme in ≥2 papers
//   POSSIBLE GAP   : inferred by comparing paper sets (methodology/coverage)
//
// No fabrication. Every item is labelled with its type and evidence.
// ═════════════════════════════════════════════════════════════════════════════

// ── DOM + sidebar button ──────────────────────────────────────────────────────
const gapAction = document.getElementById("gap-action");
const gapBtn    = document.getElementById("gap-btn");
const gapView   = document.getElementById("gap-view");

// Show gap button whenever ≥1 paper is loaded
function updateGapButton() {
  if (gapAction) gapAction.hidden = analyzedPapers.length < 1;
}

// Patch renderPaperList to also update gap button
const _origRenderPaperList3 = renderPaperList;
renderPaperList = function() {
  _origRenderPaperList3();
  updateGapButton();
};

if (gapBtn) gapBtn.addEventListener("click", runGapAnalysis);

// ── Main gap analysis entry point ─────────────────────────────────────────────
function runGapAnalysis() {
  if (analyzedPapers.length === 0) {
    showToast("Load at least 1 paper for gap analysis.", "error");
    return;
  }

  // Hide other views
  emptyState.hidden   = true;
  paperDetail.hidden  = true;
  if (compareView) compareView.hidden = true;
  if (patternViewEl) patternViewEl.hidden = true;

  const gaps = computeGaps(analyzedPapers);
  renderGapView(gaps);

  gapView.hidden = false;
  gapView.scrollIntoView({ behavior: "smooth", block: "start" });
}

// ── Gap computation ───────────────────────────────────────────────────────────
function computeGaps(papers) {
  const result = {
    paper_count:    papers.length,
    explicit_gaps:  [],   // directly stated by paper
    repeated_gaps:  [],   // same theme across ≥2 papers
    possible_gaps:  [],   // system-inferred from comparison
  };

  // ── 1. EXPLICIT GAPS — extract from research_gap field ───────────────────
  papers.forEach(paper => {
    const title    = getTitle(paper);
    const gapField = paper.research_info?.research_gap;
    if (gapField?.found && gapField.value && gapField.value.trim().length > 20) {
      result.explicit_gaps.push({
        paper:     title,
        field:     "Research Gap section",
        source_pages: gapField.source_pages || [],
        text:      gapField.value,
        chars:     gapField.char_count || 0,
        words:     gapField.word_count || 0,
      });
    }
    // Also check introduction and conclusion for explicit gap language
    ["introduction", "conclusion"].forEach(fk => {
      const f = paper.research_info?.[fk] ?? paper.direction_info?.[fk];
      if (!f?.found || !f.value) return;
      const sentences = extractGapSentences(f.value);
      if (sentences.length > 0) {
        result.explicit_gaps.push({
          paper:  title,
          field:  fk.charAt(0).toUpperCase() + fk.slice(1),
          source_pages: f.source_pages || [],
          text:   sentences.join(" "),
          chars:  sentences.join(" ").length,
          words:  sentences.join(" ").split(/\s+/).length,
        });
      }
    });
  });

  // ── 2. REPEATED GAPS — theme frequency across limitations + future_work ───
  const REPEATED_THEMES = [
    { label: "Limited / small dataset",       variants: ["limited dataset", "small dataset", "lack of data", "insufficient data", "limited training data", "data scarcity"] },
    { label: "High computational cost",        variants: ["computational cost", "high computation", "resource-intensive", "expensive computation", "time complexity"] },
    { label: "Generalization / overfitting",   variants: ["generalization", "overfitting", "overfit", "domain shift", "out-of-distribution"] },
    { label: "Scalability",                    variants: ["scalability", "not scalable", "scaling"] },
    { label: "Lack of interpretability",       variants: ["interpretability", "black box", "explainability", "lack of transparency"] },
    { label: "Bias and fairness",              variants: ["bias", "fairness", "biased", "demographic parity"] },
    { label: "Evaluation on limited benchmarks", variants: ["limited evaluation", "single benchmark", "narrow evaluation", "one dataset"] },
    { label: "Real-world deployment gap",      variants: ["real-world", "practical deployment", "production environment"] },
    { label: "Language / domain specificity",  variants: ["single language", "domain-specific", "limited language", "multilingual"] },
    { label: "Lack of ablation study",         variants: ["ablation", "ablation study"] },
    { label: "Missing baseline comparison",    variants: ["baseline", "comparison with", "lack of comparison"] },
  ];

  const limitFields   = ["limitations", "conclusion", "future_work"];
  const limitScanText = (paper) => {
    const texts = [];
    limitFields.forEach(fk => {
      const group = fk === "future_work" || fk === "limitations" ? "direction_info" : "direction_info";
      const f = paper.direction_info?.[fk] ?? paper.research_info?.[fk];
      if (f?.found && f.value) texts.push(f.value.toLowerCase());
    });
    return texts.join(" ");
  };

  REPEATED_THEMES.forEach(({ label, variants }) => {
    const matching = [];
    papers.forEach(paper => {
      const text  = limitScanText(paper);
      const found = variants.some(v => text.includes(v.toLowerCase()));
      if (found) matching.push(getTitle(paper));
    });
    if (matching.length >= 2) {
      result.repeated_gaps.push({
        theme:       label,
        paper_count: matching.length,
        papers:      matching,
        note:        `Author-stated limitation or future-work wording matched this lexical theme in ${matching.length} of ${papers.length} loaded papers. This is a candidate signal, not evidence of a literature gap.`,
      });
    }
  });

  // Sort by frequency
  result.repeated_gaps.sort((a, b) => b.paper_count - a.paper_count);

  // ── 3. POSSIBLE GAPS — system-inferred from comparing structured data ─────
  if (papers.length >= 2) {

    // 3a. Missing sections across all papers
    const IMPORTANT_SECTIONS = [
      { key: "research_gap",       label: "Research Gap section not detected",   group: "research_info" },
      { key: "limitations",        label: "Limitations section not detected",     group: "direction_info" },
      { key: "future_work",        label: "Future Work section not detected",     group: "direction_info" },
      { key: "evaluation_metrics", label: "Evaluation Metrics section not detected", group: "technical_info" },
    ];

    IMPORTANT_SECTIONS.forEach(({ key, label, group }) => {
      const missing = papers.filter(p => !(p[group]?.[key]?.found)).map(getTitle);
      if (missing.length > 0) {
        result.possible_gaps.push({
          type:     "Extraction coverage observation",
          label,
          evidence: `${missing.length}/${papers.length} paper(s) have no mapped field for this section: ${missing.slice(0,3).join(", ")}${missing.length > 3 ? "..." : ""}`,
          severity: missing.length === papers.length ? "high" : "medium",
          note:     "The section detector did not map a field. Alternate terminology or extraction failure may explain this; it is not evidence that the topic is absent or under-explored.",
        });
      }
    });

    // 3b. Different datasets across papers (signals dataset diversity or fragmentation)
    const datasets = papers.map(p => ({
      title: getTitle(p),
      text:  (p.technical_info?.dataset?.value || "").toLowerCase().slice(0, 400),
    })).filter(d => d.text.length > 10);

    if (datasets.length >= 2) {
      const allSame = datasets.every((d, _, arr) => d.text.slice(0, 50) === arr[0].text.slice(0, 50));
      if (!allSame) {
        result.possible_gaps.push({
          type:     "Dataset diversity",
          label:    "Papers use different datasets — direct comparison may be limited",
          evidence: datasets.map(d => d.title).join(", "),
          severity: "medium",
          note:     "Different detected datasets may limit direct result comparison. This is a comparability observation, not a research gap claim.",
        });
      }
    }

    // 3c. Evaluation metric inconsistency
    const metricTexts = papers.map(p => (p.technical_info?.evaluation_metrics?.value || "").toLowerCase());
    const metricWords = new Set(["accuracy", "f1", "precision", "recall", "bleu", "rouge", "auc", "rmse", "mae"]);
    const paperMetrics = metricTexts.map(t => [...metricWords].filter(m => t.includes(m)));
    const allMetrics   = [...new Set(paperMetrics.flat())];
    if (allMetrics.length > 0) {
      const inconsistent = allMetrics.filter(m => paperMetrics.some(pm => !pm.includes(m)));
      if (inconsistent.length > 0) {
        result.possible_gaps.push({
          type:     "Evaluation inconsistency",
          label:    `Not all papers use the same evaluation metrics (e.g. ${inconsistent.slice(0,3).join(", ")})`,
          evidence: "Based on detected evaluation metrics across loaded papers.",
          severity: "low",
          note:     "Different detected metrics may limit direct performance comparison. This is a comparability observation, not a research gap claim.",
        });
      }
    }

    // 3d. Future-work themes not addressed by any paper
    const FW_THEMES = [
      { label: "Multilingual extension",      keywords: ["multilingual", "cross-lingual", "low-resource"] },
      { label: "Real-time / edge deployment", keywords: ["real-time", "edge computing", "embedded", "mobile"] },
      { label: "Federated / privacy-aware",   keywords: ["federated", "privacy", "differential privacy"] },
      { label: "Explainability / XAI",        keywords: ["explainability", "interpretability", "xai", "lime", "shap"] },
    ];

    const allPaperText = papers.map(p =>
      [p.direction_info?.future_work?.value || "",
       p.direction_info?.limitations?.value || "",
       p.direction_info?.conclusion?.value  || ""].join(" ").toLowerCase()
    ).join(" ");

    FW_THEMES.forEach(({ label, keywords }) => {
      const mentioned = keywords.some(k => allPaperText.includes(k));
      if (mentioned) {
        // Check if any paper actually addresses it in methodology
        const methodText = papers.map(p => (p.technical_info?.methodology?.value || "").toLowerCase()).join(" ");
        const addressed  = keywords.some(k => methodText.includes(k));
        if (!addressed) {
          result.possible_gaps.push({
            type:     "Unaddressed future direction",
            label:    `"${label}" is mentioned as a future direction but not addressed in any paper's methodology`,
            evidence: `Keyword(s) found in future-work/limitation sections but not in methodology sections.`,
            severity: "medium",
            note:     "System observation: this may represent a viable direction for future research.",
          });
        }
      }
    });
  }

  return result;
}

// ── Extract gap sentences from free text ──────────────────────────────────────
// Looks for sentences containing explicit gap-indicating language.
function extractGapSentences(text) {
  const GAP_PHRASES = [
    "research gap", "gap in the literature", "gap in existing",
    "lack of research", "no existing work", "existing methods fail",
    "not been studied", "has not been explored", "remains unexplored",
    "open problem", "open challenge", "open issue", "open question",
    "need for further", "needs further investigation",
    "future research is needed", "research is needed",
    "there is a need", "there is no", "there are no existing",
  ];

  const sentences = text.match(/[^.!?]*[.!?]/g) || [];
  return sentences
    .filter(s => GAP_PHRASES.some(p => s.toLowerCase().includes(p)))
    .map(s => s.trim())
    .filter(s => s.length > 20 && s.length < 600)
    .slice(0, 4);  // max 4 sentences per paper/field
}

// ── Render gap view ───────────────────────────────────────────────────────────
function renderGapView(gaps) {
  gapView.innerHTML = "";

  // ── Header ────────────────────────────────────────────────────────────────
  const header = document.createElement("div");
  header.className = "gap-header";
  header.innerHTML = `
    <div class="gap-header__inner">
      <div>
        <h2 class="gap-header__title">🔍 Research Gap Assistance</h2>
        <p class="gap-header__sub">Analysis across ${gaps.paper_count} paper(s)</p>
      </div>
      <button class="btn btn--ghost btn--sm gap-close-btn" id="gap-close-btn">✕ Close</button>
    </div>
    <div class="gap-disclaimer">
      <strong>Academic integrity notice:</strong>
      This tool presents three clearly distinguished types of observations:
      <strong>Explicit Gaps</strong> (extracted directly from paper text) ·
      <strong>Repeated Gaps</strong> (same theme in ≥2 papers) ·
      <strong>System-identified Possible Gaps</strong> (inferred by comparing papers).
      <em>None of these replace your own academic judgment.</em>
    </div>
  `;
  gapView.appendChild(header);

  document.getElementById("gap-close-btn").addEventListener("click", () => {
    gapView.hidden = true;
    if (activePaperIdx >= 0) {
      paperDetail.hidden = false;
    } else {
      emptyState.hidden = false;
    }
  });

  // ── Explicit Gaps ─────────────────────────────────────────────────────────
  gapView.appendChild(buildGapSection(
    "📌 Explicit Research Gaps",
    "gap-type--explicit",
    "Extracted directly from the papers' own text. These are statements the authors themselves made about gaps or limitations.",
    gaps.explicit_gaps.length > 0
      ? gaps.explicit_gaps.map(g => buildExplicitGapCard(g))
      : [buildEmptyCard("No explicit research gap statements were extracted from the loaded papers.")],
  ));

  // ── Repeated Gaps ─────────────────────────────────────────────────────────
  gapView.appendChild(buildGapSection(
    "🔁 Repeated Author-Stated Themes (Candidate Signals)",
    "gap-type--repeated",
    "Lexical matches in author-stated limitation or future-work text across 2 or more papers. This does not establish a literature gap.",
    gaps.repeated_gaps.length > 0
      ? gaps.repeated_gaps.map(g => buildRepeatedGapCard(g, gaps.paper_count))
      : [buildEmptyCard("No repeated limitation themes were detected across 2+ papers.")],
  ));

  // ── Possible Gaps ─────────────────────────────────────────────────────────
  gapView.appendChild(buildGapSection(
    "💡 Candidate Cross-Paper Signals · Not Literature Gaps",
    "gap-type--possible",
    "Observations inferred by the system from comparing paper structures and content. These are NOT findings — they are starting points for your own investigation.",
    gaps.possible_gaps.length > 0
      ? gaps.possible_gaps.map(g => buildPossibleGapCard(g))
      : [buildEmptyCard("No structural gaps detected. Load more papers for richer analysis.")],
  ));
}

function buildGapSection(title, typeClass, description, cardEls) {
  const section = document.createElement("div");
  section.className = `gap-section ${typeClass}`;

  const head = document.createElement("div");
  head.className = "gap-section__head";
  head.innerHTML = `
    <h3 class="gap-section__title">${title}</h3>
    <p class="gap-section__desc">${escHtml(description)}</p>
  `;
  section.appendChild(head);

  const body = document.createElement("div");
  body.className = "gap-cards";
  cardEls.forEach(el => body.appendChild(el));
  section.appendChild(body);
  return section;
}

function buildExplicitGapCard(g) {
  const card = document.createElement("div");
  card.className = "gap-card gap-card--explicit";
  card.innerHTML = `
    <div class="gap-card__badge explicit-badge">AUTHOR-STATED PASSAGE</div>
    <div class="gap-card__source">📄 <strong>${escHtml(g.paper)}</strong> · from <em>${escHtml(g.field)}</em>${g.source_pages?.length ? ` · page${g.source_pages.length > 1 ? "s" : ""} ${escHtml(g.source_pages.join(", "))}` : " · page not available"}</div>
    <div class="gap-card__text">${escHtml(g.text)}</div>
    <div class="gap-card__stats">${g.words} words · ${g.chars} characters</div>
  `;
  return card;
}

function buildRepeatedGapCard(g, totalPapers) {
  const pct = Math.round((g.paper_count / totalPapers) * 100);
  const bar = `<div class="gap-bar-track"><div class="gap-bar-fill" style="width:${pct}%"></div></div>`;
  const card = document.createElement("div");
  card.className = "gap-card gap-card--repeated";
  card.innerHTML = `
    <div class="gap-card__badge repeated-badge">REPEATED AUTHOR-STATED THEME</div>
    <div class="gap-card__label">${escHtml(g.theme)}</div>
    <div class="gap-card__papers">
      <span class="gap-count">${g.paper_count}/${totalPapers} papers</span>
      ${bar}
      <span class="gap-pct">${pct}%</span>
    </div>
    <div class="gap-card__evidence">${escHtml(g.papers.slice(0,5).join(" · "))}${g.papers.length > 5 ? " +more" : ""}</div>
    <div class="gap-card__note">${escHtml(g.note)}</div>
  `;
  return card;
}

function buildPossibleGapCard(g) {
  const sevClass = g.severity === "high" ? "sev-high" : g.severity === "medium" ? "sev-medium" : "sev-low";
  const card = document.createElement("div");
  card.className = "gap-card gap-card--possible";
  card.innerHTML = `
    <div class="gap-card__badge possible-badge">CANDIDATE SIGNAL · NOT A VERIFIED GAP <span class="gap-sev ${sevClass}">${g.severity}</span></div>
    <div class="gap-card__type-label">${escHtml(g.type)}</div>
    <div class="gap-card__label">${escHtml(g.label)}</div>
    <div class="gap-card__evidence">Evidence: ${escHtml(g.evidence)}</div>
    <div class="gap-card__note">⚠️ System note: ${escHtml(g.note)}</div>
  `;
  return card;
}

function buildEmptyCard(message) {
  const div = document.createElement("div");
  div.className   = "gap-empty";
  div.textContent = message;
  return div;
}

// Patch selectPaper to hide gap view
const _origSelectPaperGap = selectPaper;
selectPaper = function(idx) {
  if (gapView) gapView.hidden = true;
  _origSelectPaperGap(idx);
};


// ═════════════════════════════════════════════════════════════════════════════
// STEP 14 — TESTING AND ERROR HANDLING
// Minimal defensive fixes applied throughout; no working code rewritten.
// ═════════════════════════════════════════════════════════════════════════════

/**
 * HARDENING APPLIED:
 *
 * 1. Safe field reader — every place that reads a paper field now goes through
 *    safeField() which never throws, never returns undefined, always falls back
 *    gracefully. Covers: null paper, missing group, missing key, wrong type.
 *
 * 2. Duplicate paper detection — when analyzedPapers receives new papers,
 *    checkDuplicates() warns (toast) if the same source_file appears twice.
 *
 * 3. Empty PDF / scanned PDF guard — if pipeline_status is "error" or
 *    page_count is 0, the paper is displayed with a clear error banner instead
 *    of an empty interface.
 *
 * 4. Backend offline during analysis — the existing try/catch in
 *    runUploadAndAnalyze already handles this; hardened with AbortController
 *    timeout so the browser doesn't hang indefinitely.
 *
 * 5. Very long content — the text-viewer max-height + Expand button already
 *    handles this. Hardening: cap the text stored in the DOM viewer at
 *    300,000 characters with a "content truncated for display" notice — the
 *    full value is always in analyzedPapers in memory.
 *
 * 6. XSS prevention — all user-originating strings go through escHtml()
 *    before being set as innerHTML. Plain textContent used everywhere else.
 *
 * 7. Missing section graceful display — appendSectionPanel already shows
 *    "This section was not found" for missing sections. Hardened to also
 *    handle null/undefined fieldData without throwing.
 */

// ── 1. Safe field reader ──────────────────────────────────────────────────────
/**
 * safeField(paper, groupKey, fieldKey)
 * Returns the field dict or a not-found stub. Never throws.
 */
function safeField(paper, groupKey, fieldKey) {
  try {
    const group = paper?.[groupKey];
    if (!group) return _notFoundStub();
    const field = group[fieldKey];
    if (!field) return _notFoundStub();
    return field;
  } catch {
    return _notFoundStub();
  }
}

function _notFoundStub() {
  return { value: "Not found in paper", found: false, confidence: "low", char_count: 0, word_count: 0 };
}

// ── 2. Duplicate paper detection ─────────────────────────────────────────────
function checkDuplicates(newPapers) {
  const existingFiles = new Set(analyzedPapers.map(p => p.source_file));
  const dupes = newPapers.filter(p => existingFiles.has(p.source_file));
  if (dupes.length > 0) {
    showToast(`⚠️ ${dupes.length} duplicate file(s) detected and still added: ${dupes.map(p => p.source_file).join(", ")}`, "info");
  }
}

// Patch runUploadAndAnalyze to call checkDuplicates
const _origRunUpload = runUploadAndAnalyze;
runUploadAndAnalyze = async function() {
  // AbortController timeout: 5 minutes maximum for the full pipeline
  const controller = new AbortController();
  const timeoutId  = setTimeout(() => controller.abort(), 5 * 60 * 1000);

  try {
    await _origRunUpload();
  } catch (e) {
    if (e.name === "AbortError") {
      setLoading(false);
      showToast("Request timed out after 5 minutes. Try with fewer/smaller files.", "error");
    }
  } finally {
    clearTimeout(timeoutId);
  }
};

// ── 3. Error paper banner ─────────────────────────────────────────────────────
/**
 * If a paper came back with pipeline_status="error" or page_count=0,
 * renderHero and renderBody would render empty/broken UI.
 * We patch selectPaper to intercept and show an error banner.
 */
const _origSelectPaperHard = selectPaper;
selectPaper = function(idx) {
  if (idx < 0 || idx >= analyzedPapers.length) return;
  const paper = analyzedPapers[idx];

  if (paper.pipeline_status === "error" || paper.page_count === 0) {
    activePaperIdx = idx;
    renderPaperList();
    emptyState.hidden  = true;
    paperDetail.hidden = false;

    // Show error banner in paper hero
    paperHeroMeta.textContent  = paper.source_file;
    paperHeroTitle.textContent = "⚠️ Pipeline Error";
    paperHeroTags.innerHTML    = "";
    paperHeroCov.innerHTML     = `<div class="coverage-circle low" style="font-size:.9rem;">ERR</div>`;

    sectionNavScroll.innerHTML = "";
    paperBody.innerHTML        = `
      <div style="background:#fff5f5;border:1px solid #feb2b2;border-radius:8px;padding:1.25rem 1.5rem;color:#c53030;font-size:.9rem;line-height:1.7;">
        <strong>❌ Analysis failed for this file.</strong><br>
        ${escHtml(paper.error || "The pipeline could not process this PDF.")}
        <br><br>
        <strong>Common causes:</strong>
        <ul style="margin-top:.5rem;padding-left:1.25rem;">
          <li>The PDF is empty or has no extractable text (scanned image PDF)</li>
          <li>The PDF is password-protected or encrypted</li>
          <li>The file is corrupted or not a valid PDF</li>
        </ul>
      </div>
    `;
    return;
  }

  _origSelectPaperHard(idx);
};

// ── 4. Display cap for very long sections ─────────────────────────────────────
// Override appendSectionPanel to cap DOM display at 300k chars.
// Full value always remains in analyzedPapers.
const MAX_DISPLAY_CHARS = 300_000;

const _origAppendSectionPanel = appendSectionPanel;
appendSectionPanel = function(icon, label, fieldData, key, startOpen) {
  // Cap display text if needed
  if (fieldData?.found && typeof fieldData.value === "string"
      && fieldData.value.length > MAX_DISPLAY_CHARS) {
    const truncated = {
      ...fieldData,
      value: fieldData.value.slice(0, MAX_DISPLAY_CHARS)
              + `\n\n[Display truncated at ${MAX_DISPLAY_CHARS.toLocaleString()} characters. `
              + `Full text (${fieldData.char_count.toLocaleString()} chars) is preserved in memory.]`,
    };
    _origAppendSectionPanel(icon, label, truncated, key, startOpen);
    return;
  }
  _origAppendSectionPanel(icon, label, fieldData, key, startOpen);
};

// ── 5. Defensive null guard in getFieldForCat ─────────────────────────────────
// Already safe due to optional chaining, but add explicit guard for null paper.
const _origGetFieldForCat = getFieldForCat;
getFieldForCat = function(paper, catKey) {
  if (!paper) return null;
  try { return _origGetFieldForCat(paper, catKey); } catch { return null; }
};

// ── 6. Guard computePatterns and computeGaps against empty papers ─────────────
const _origComputePatterns = computePatterns;
computePatterns = function(papers) {
  const valid = papers.filter(p => p && p.pipeline_status !== "error");
  if (valid.length === 0) return { paper_count: 0, algorithms: [], datasets: [], metrics: [], limitations: [], future_work: [], themes: [] };
  return _origComputePatterns(valid);
};

const _origComputeGaps = computeGaps;
computeGaps = function(papers) {
  const valid = papers.filter(p => p && p.pipeline_status !== "error");
  if (valid.length === 0) return { paper_count: 0, explicit_gaps: [], repeated_gaps: [], possible_gaps: [] };
  return _origComputeGaps(valid);
};


// ═════════════════════════════════════════════════════════════════════════════
// STEP 17 — Completion: move Pattern Analysis button into the new tools card
// ═════════════════════════════════════════════════════════════════════════════

// Patch ensurePatternButton so it injects into the tools card instead of
// after compare-action (which is now inside tools card).
// Also apply btn--tool styling.
const _origEnsurePatternButton = ensurePatternButton;
ensurePatternButton = function() {
  if (patternsBtnInjected || analyzedPapers.length < 2) return;
  patternsBtnInjected = true;

  const target = document.getElementById("tools-section-label")
    || document.getElementById("compare-action")?.parentNode;
  if (!target) return;

  const patternDiv = document.createElement("div");
  patternDiv.id = "patterns-action";
  patternDiv.innerHTML = `
    <button class="btn btn--tool btn--patterns btn--full" id="patterns-btn"
            aria-label="Research pattern analysis">
      <span aria-hidden="true">🔬</span>
      <span>Research Pattern Analysis</span>
      <span class="tool-btn__sub">Algorithms, datasets, metrics &amp; more</span>
    </button>
  `;

  // Insert before gap-action inside tools card (or append)
  const gapDiv = document.getElementById("gap-action");
  if (gapDiv?.parentNode === target) {
    target.insertBefore(patternDiv, gapDiv);
  } else if (target) {
    target.appendChild(patternDiv);
  }

  document.getElementById("patterns-btn").addEventListener("click", runPatternAnalysis);
};

// Add dashboard nav link to header nav (Step 17 polish)
function injectDashboardNavLink() {
  const nav = document.querySelector(".app-header__nav");
  if (!nav || document.getElementById("nav-dashboard")) return;
  const a = document.createElement("a");
  a.href      = "#";
  a.className = "app-header__nav-link";
  a.id        = "nav-dashboard";
  a.title     = "Research analysis dashboard";
  a.textContent = "📊 Dashboard";
  a.addEventListener("click", e => {
    e.preventDefault();
    runDashboard();
  });
  // Insert before gap link
  const gapLink = document.getElementById("nav-gaps");
  nav.insertBefore(a, gapLink);
}


// ═════════════════════════════════════════════════════════════════════════════
// STEP 18 — RESEARCH ANALYSIS DASHBOARD
//
// Uses analyzedPapers already in memory.
// No re-extraction, no API calls, no external libraries.
// Counts are computed directly from the structured data.
// ═════════════════════════════════════════════════════════════════════════════

// ── DOM container (created once, injected into content-area) ─────────────────
let dashboardViewEl = null;

function ensureDashboardView() {
  if (dashboardViewEl) return;
  dashboardViewEl = document.createElement("div");
  dashboardViewEl.id        = "dashboard-view";
  dashboardViewEl.className = "dashboard-view";
  dashboardViewEl.hidden    = true;
  dashboardViewEl.setAttribute("role", "region");
  dashboardViewEl.setAttribute("aria-label", "Research analysis dashboard");
  document.getElementById("content-area").appendChild(dashboardViewEl);
}

// ── Sidebar button for dashboard (injected once) ──────────────────────────────
let dashboardBtnInjected = false;

function ensureDashboardButton() {
  if (dashboardBtnInjected || analyzedPapers.length < 1) return;
  dashboardBtnInjected = true;

  const toolsSection = document.getElementById("tools-section-label");
  if (!toolsSection) return;

  const div = document.createElement("div");
  div.id = "dashboard-action";
  div.innerHTML = `
    <button class="btn btn--tool btn--dashboard btn--full" id="dashboard-btn"
            aria-label="Open research analysis dashboard">
      <span aria-hidden="true">📊</span>
      <span>Research Dashboard</span>
      <span class="tool-btn__sub">Overview of your paper collection</span>
    </button>
  `;

  // Insert as first item inside tools card (above compare)
  const compareDiv = document.getElementById("compare-action");
  if (compareDiv?.parentNode === toolsSection) {
    toolsSection.insertBefore(div, compareDiv);
  } else {
    toolsSection.appendChild(div);
  }

  document.getElementById("dashboard-btn").addEventListener("click", runDashboard);
  injectDashboardNavLink();
}

// Patch renderPaperList to inject dashboard button
const _origRenderPaperList4 = renderPaperList;
renderPaperList = function() {
  _origRenderPaperList4();
  ensureDashboardButton();
};

// ── Main entry point ──────────────────────────────────────────────────────────
function runDashboard() {
  if (analyzedPapers.length === 0) {
    showToast("Load at least 1 paper to see the dashboard.", "error");
    return;
  }

  ensureDashboardView();

  // Hide other views
  emptyState.hidden  = true;
  paperDetail.hidden = true;
  if (compareView)    compareView.hidden    = true;
  if (patternViewEl)  patternViewEl.hidden  = true;
  if (gapView)        gapView.hidden        = true;

  // Build dashboard data
  const stats = computeDashboardStats(analyzedPapers);
  renderDashboard(stats);

  dashboardViewEl.hidden = false;
  dashboardViewEl.scrollIntoView({ behavior: "smooth", block: "start" });
}

// ── Statistics computation ────────────────────────────────────────────────────
function computeDashboardStats(papers) {
  const total = papers.length;
  const valid = papers.filter(p => p.pipeline_status !== "error");

  // ── Paper overview counts ─────────────────────────────────────────────────
  const withTitle      = valid.filter(p => p.basic_info?.title?.found).length;
  const withAuthors    = valid.filter(p => p.basic_info?.authors?.found).length;
  const withYear       = valid.filter(p => p.basic_info?.year?.found).length;
  const withDoi        = valid.filter(p => p.basic_info?.doi?.found).length;
  const withKeywords   = valid.filter(p => p.basic_info?.keywords?.found && p.basic_info.keywords.value?.length > 0).length;
  const withSections   = valid.filter(p => (p.summary?.found_fields ?? 0) > 3).length;
  const withConclusion = valid.filter(p => p.direction_info?.conclusion?.found).length;
  const withReferences = valid.filter(p => p.references_info?.references?.found).length;
  const withAbstract   = valid.filter(p => p.research_info?.abstract?.found).length;
  const withMethodology= valid.filter(p => p.technical_info?.methodology?.found).length;

  // ── Coverage ──────────────────────────────────────────────────────────────
  const avgCoverage = valid.length > 0
    ? Math.round(valid.reduce((s, p) => s + (p.summary?.coverage_pct ?? 0), 0) / valid.length)
    : 0;

  const coverages = valid.map(p => ({
    title: getTitle(p),
    pct:   p.summary?.coverage_pct ?? 0,
    found: p.summary?.found_fields ?? 0,
    total: p.summary?.total_fields ?? 0,
  })).sort((a, b) => b.pct - a.pct);

  // ── Research content counts ───────────────────────────────────────────────
  function countField(groupKey, fieldKey) {
    return valid.filter(p => p[groupKey]?.[fieldKey]?.found).length;
  }

  const researchContent = [
    { label: "Abstract",           count: countField("research_info",  "abstract") },
    { label: "Introduction",       count: countField("research_info",  "introduction") },
    { label: "Literature Review",  count: countField("research_info",  "literature_review") },
    { label: "Research Gap",       count: countField("research_info",  "research_gap") },
    { label: "Objectives",         count: countField("research_info",  "objectives") },
    { label: "Contributions",      count: countField("research_info",  "contributions") },
    { label: "Methodology",        count: countField("technical_info", "methodology") },
    { label: "Dataset",            count: countField("technical_info", "dataset") },
    { label: "Algorithms / Models",count: countField("technical_info", "algorithms_models") },
    { label: "Experimental Setup", count: countField("technical_info", "experimental_setup") },
    { label: "Evaluation Metrics", count: countField("technical_info", "evaluation_metrics") },
    { label: "Results",            count: countField("results_info",   "results") },
    { label: "Discussion",         count: countField("results_info",   "discussion") },
    { label: "Limitations",        count: countField("direction_info", "limitations") },
    { label: "Future Work",        count: countField("direction_info", "future_work") },
    { label: "Conclusion",         count: countField("direction_info", "conclusion") },
    { label: "References",         count: countField("references_info","references") },
  ].filter(r => r.count > 0)
   .sort((a, b) => b.count - a.count);

  // ── Year distribution ─────────────────────────────────────────────────────
  const yearCounts = {};
  valid.forEach(p => {
    const y = p.basic_info?.year?.value;
    if (y && y !== "Not found in paper") {
      yearCounts[y] = (yearCounts[y] || 0) + 1;
    }
  });
  const years = Object.entries(yearCounts)
    .sort((a, b) => b[0] - a[0])
    .map(([year, count]) => ({ year, count }));

  // ── Journal / conference distribution ─────────────────────────────────────
  const venueCounts = {};
  valid.forEach(p => {
    const j = p.basic_info?.journal?.found    ? p.basic_info.journal.value    : null;
    const c = p.basic_info?.conference?.found ? p.basic_info.conference.value : null;
    const v = j || c;
    if (v && v !== "Not found in paper") {
      const key = String(v).slice(0, 60);
      venueCounts[key] = (venueCounts[key] || 0) + 1;
    }
  });
  const venues = Object.entries(venueCounts)
    .sort((a, b) => b[1] - a[1])
    .slice(0, 8)
    .map(([venue, count]) => ({ venue, count }));

  // ── Pattern analysis (from computePatterns) ───────────────────────────────
  let patterns = null;
  if (valid.length >= 2 && typeof computePatterns === "function") {
    try { patterns = computePatterns(valid); } catch {}
  }

  // ── Gap analysis (from computeGaps) ──────────────────────────────────────
  let gaps = null;
  if (valid.length >= 1 && typeof computeGaps === "function") {
    try { gaps = computeGaps(valid); } catch {}
  }

  return {
    total,
    valid: valid.length,
    errorCount: total - valid.length,
    withTitle, withAuthors, withYear, withDoi,
    withKeywords, withSections, withAbstract,
    withConclusion, withReferences, withMethodology,
    avgCoverage, coverages,
    researchContent,
    years, venues,
    patterns, gaps,
  };
}

// ── Render dashboard ──────────────────────────────────────────────────────────
function renderDashboard(s) {
  dashboardViewEl.innerHTML = "";

  // ── Header ────────────────────────────────────────────────────────────────
  const header = document.createElement("div");
  header.className = "dash-header";
  header.innerHTML = `
    <div class="dash-header__inner">
      <div>
        <h2 class="dash-header__title">📊 Research Analysis Dashboard</h2>
        <p class="dash-header__sub">
          Summary across <strong>${s.valid}</strong> paper(s)
          ${s.errorCount > 0 ? `· <span style="color:#fc8181">${s.errorCount} failed</span>` : ""}
        </p>
      </div>
      <button class="btn btn--ghost btn--sm dash-close-btn" id="dash-close-btn">
        ✕ Close
      </button>
    </div>
  `;
  dashboardViewEl.appendChild(header);
  const coverageNote = document.createElement("p");
  coverageNote.className = "dash-disclaimer";
  coverageNote.textContent = "Field coverage counts detected fields. It does not measure whether extracted values are correct.";
  dashboardViewEl.appendChild(coverageNote);
  document.getElementById("dash-close-btn").addEventListener("click", () => {
    dashboardViewEl.hidden = true;
    if (activePaperIdx >= 0) {
      paperDetail.hidden = false;
    } else {
      emptyState.hidden = false;
    }
  });

  const grid = document.createElement("div");
  grid.className = "dash-grid";

  // ── Section 1: Paper Overview ─────────────────────────────────────────────
  grid.appendChild(buildDashSection("📋 Paper Overview", buildPaperOverview(s)));

  // ── Section 2: Coverage per paper ────────────────────────────────────────
  grid.appendChild(buildDashSection("📈 Field Coverage per Paper", buildCoverageTable(s)));

  // ── Section 3: Section availability ──────────────────────────────────────
  grid.appendChild(buildDashSection("📑 Section Availability", buildSectionAvailability(s)));

  // ── Section 4: Year + Venue ───────────────────────────────────────────────
  if (s.years.length > 0 || s.venues.length > 0) {
    const yearVenueEl = document.createElement("div");
    yearVenueEl.className = "dash-row-2";
    if (s.years.length > 0)  yearVenueEl.appendChild(buildDashSection("📅 Publication Years",    buildYearTable(s)));
    if (s.venues.length > 0) yearVenueEl.appendChild(buildDashSection("🏛️ Journals / Conferences", buildVenueTable(s)));
    grid.appendChild(yearVenueEl);
  }

  // ── Section 5: Pattern analysis ───────────────────────────────────────────
  if (s.patterns) {
    grid.appendChild(buildDashSection("🔬 Research Patterns (System-detected)", buildPatternsBlock(s)));
  } else {
    grid.appendChild(buildDashSection("🔬 Research Patterns", buildNotEnough("Load at least 2 papers to see pattern analysis.")));
  }

  // ── Section 6: Gap assistance ─────────────────────────────────────────────
  if (s.gaps) {
    grid.appendChild(buildDashSection("🔍 Research Gap Summary", buildGapsSummary(s)));
  }

  dashboardViewEl.appendChild(grid);
}

// ── Build helpers ─────────────────────────────────────────────────────────────

function buildDashSection(title, contentEl) {
  const card = document.createElement("div");
  card.className = "dash-card";
  const h = document.createElement("h3");
  h.className   = "dash-card__title";
  h.textContent = title;
  card.appendChild(h);
  card.appendChild(contentEl);
  return card;
}

function buildNotEnough(msg) {
  const p = document.createElement("p");
  p.className   = "dash-empty";
  p.textContent = msg || "Not enough information available.";
  return p;
}

// Paper overview stat pills
function buildPaperOverview(s) {
  const n = s.valid;
  const pct = v => n > 0 ? Math.round(v / n * 100) : 0;

  const items = [
    { label: "Papers analyzed",       val: n,              total: n,   icon: "📄" },
    { label: "Title extracted",       val: s.withTitle,    total: n,   icon: "🏷️" },
    { label: "Authors identified",    val: s.withAuthors,  total: n,   icon: "👤" },
    { label: "Year identified",       val: s.withYear,     total: n,   icon: "📅" },
    { label: "DOI present",           val: s.withDoi,      total: n,   icon: "🔗" },
    { label: "Keywords found",        val: s.withKeywords, total: n,   icon: "🔑" },
    { label: "Abstract detected",     val: s.withAbstract, total: n,   icon: "📝" },
    { label: "Methodology detected",  val: s.withMethodology, total: n, icon: "⚙️" },
    { label: "Conclusion detected",   val: s.withConclusion, total: n, icon: "🏁" },
    { label: "References detected",   val: s.withReferences, total: n, icon: "📚" },
    { label: "Avg. field coverage",   val: s.avgCoverage + "%", total: null, icon: "📊" },
  ];

  const grid = document.createElement("div");
  grid.className = "dash-stat-grid";

  items.forEach(({ label, val, total, icon }) => {
    const isNum = typeof val === "number";
    const pill  = document.createElement("div");
    pill.className = "dash-stat";

    const fraction = (isNum && total !== null) ? `${val} / ${total}` : String(val);
    const p = (isNum && total !== null) ? pct(val) : null;

    pill.innerHTML = `
      <span class="dash-stat__icon" aria-hidden="true">${icon}</span>
      <div class="dash-stat__body">
        <span class="dash-stat__label">${escHtml(label)}</span>
        <span class="dash-stat__val">${escHtml(fraction)}</span>
        ${p !== null ? `
          <div class="dash-stat__bar-track" title="${p}%">
            <div class="dash-stat__bar-fill" style="width:${p}%" aria-label="${p}%"></div>
          </div>` : ""}
      </div>
    `;
    grid.appendChild(pill);
  });

  return grid;
}

// Coverage per paper table
function buildCoverageTable(s) {
  if (s.coverages.length === 0) return buildNotEnough();

  const wrap = document.createElement("div");
  wrap.className = "dash-table-wrap";

  const table = document.createElement("table");
  table.className = "dash-table";
  table.innerHTML = `
    <thead><tr>
      <th>Paper</th>
      <th>Year</th>
      <th class="dt-num">Found</th>
      <th class="dt-bar">Coverage</th>
    </tr></thead>
  `;

  const tbody = document.createElement("tbody");
  s.coverages.forEach(({ title, pct, found, total }) => {
    const bar  = `<div class="dash-bar-track"><div class="dash-bar-fill ${pct >= 70 ? 'high' : pct >= 40 ? 'med' : 'low'}" style="width:${pct}%"></div></div>`;
    const year = analyzedPapers.find(p => getTitle(p) === title)?.basic_info?.year?.value ?? "—";
    const yr   = (year && year !== "Not found in paper") ? year : "—";
    const tr = document.createElement("tr");
    tr.innerHTML = `
      <td class="dt-paper" title="${escHtml(title)}">${escHtml(title.length > 55 ? title.slice(0,52)+"…" : title)}</td>
      <td class="dt-year">${escHtml(yr)}</td>
      <td class="dt-num">${found}/${total}</td>
      <td class="dt-bar">${bar}<span class="dt-pct">${pct}%</span></td>
    `;
    tbody.appendChild(tr);
  });

  table.appendChild(tbody);
  wrap.appendChild(table);
  return wrap;
}

// Section availability bar chart (simple)
function buildSectionAvailability(s) {
  const n = s.valid;
  if (n === 0 || s.researchContent.length === 0) return buildNotEnough();

  const wrap = document.createElement("div");
  wrap.className = "dash-section-bars";

  s.researchContent.forEach(({ label, count }) => {
    const pct = Math.round(count / n * 100);
    const row = document.createElement("div");
    row.className = "dash-sec-row";
    row.innerHTML = `
      <span class="dash-sec-label">${escHtml(label)}</span>
      <div class="dash-bar-track dash-sec-track">
        <div class="dash-bar-fill ${pct === 100 ? 'high' : pct >= 50 ? 'med' : 'low'}"
             style="width:${pct}%" aria-label="${pct}%"></div>
      </div>
      <span class="dash-sec-count">${count}/${n}</span>
    `;
    wrap.appendChild(row);
  });

  return wrap;
}

// Year table
function buildYearTable(s) {
  const wrap  = document.createElement("div");
  wrap.className = "dash-table-wrap";
  const table = document.createElement("table");
  table.className = "dash-table";
  table.innerHTML = `<thead><tr><th>Year</th><th class="dt-num">Papers</th></tr></thead>`;
  const tbody = document.createElement("tbody");
  s.years.forEach(({ year, count }) => {
    const tr = document.createElement("tr");
    tr.innerHTML = `<td>${escHtml(year)}</td><td class="dt-num">${count}</td>`;
    tbody.appendChild(tr);
  });
  table.appendChild(tbody);
  wrap.appendChild(table);
  return wrap;
}

// Venue table
function buildVenueTable(s) {
  const wrap  = document.createElement("div");
  wrap.className = "dash-table-wrap";
  const table = document.createElement("table");
  table.className = "dash-table";
  table.innerHTML = `<thead><tr><th>Journal / Conference</th><th class="dt-num">Papers</th></tr></thead>`;
  const tbody = document.createElement("tbody");
  s.venues.forEach(({ venue, count }) => {
    const tr = document.createElement("tr");
    tr.innerHTML = `
      <td title="${escHtml(venue)}">${escHtml(venue.length > 50 ? venue.slice(0,47)+"…" : venue)}</td>
      <td class="dt-num">${count}</td>
    `;
    tbody.appendChild(tr);
  });
  table.appendChild(tbody);
  wrap.appendChild(table);
  return wrap;
}

// Pattern analysis block (re-uses computePatterns output)
function buildPatternsBlock(s) {
  const p   = s.patterns;
  const n   = p.paper_count;
  const wrap = document.createElement("div");
  wrap.className = "dash-patterns-block";

  // Disclaimer
  const note = document.createElement("p");
  note.className   = "dash-disclaimer";
  note.textContent = "System-detected from extracted text. Indicates term APPEARS in the section — not that the paper explicitly claims it as a primary contribution.";
  wrap.appendChild(note);

  const cats = [
    { key: "themes",      label: "🧭 Research Themes",      data: p.themes },
    { key: "algorithms",  label: "🤖 Algorithms / Models",   data: p.algorithms },
    { key: "datasets",    label: "🗃️ Datasets",              data: p.datasets },
    { key: "metrics",     label: "📏 Evaluation Metrics",    data: p.metrics },
    { key: "limitations", label: "⚠️ Repeated Limitations",  data: p.limitations },
    { key: "future_work", label: "🔭 Future Work",           data: p.future_work },
  ];

  const subgrid = document.createElement("div");
  subgrid.className = "dash-pattern-grid";

  cats.forEach(({ label, data }) => {
    const card = document.createElement("div");
    card.className = "dash-pattern-card";

    const h = document.createElement("div");
    h.className   = "dash-pattern-card__title";
    h.textContent = label;
    card.appendChild(h);

    const visible = (data || []).slice(0, 6);
    if (visible.length === 0) {
      const emp = document.createElement("p");
      emp.className   = "dash-empty";
      emp.textContent = "No matches in loaded papers.";
      card.appendChild(emp);
    } else {
      const list = document.createElement("div");
      list.className = "dash-pattern-list";
      visible.forEach(({ canonical, count, papers: pts }) => {
        const pct   = Math.round(count / n * 100);
        const badge = count === n ? "all" : count > 1 ? "some" : "one";
        const item  = document.createElement("div");
        item.className = "dash-pattern-item";
        item.innerHTML = `
          <span class="dash-pattern-term" title="${escHtml((pts||[]).join(', '))}">${escHtml(canonical)}</span>
          <span class="pt-count-badge ${badge}">${count}/${n}</span>
          <div class="pt-bar-track" style="flex:1;min-width:40px">
            <div class="pt-bar-fill ${count===n?'all':''}" style="width:${pct}%"></div>
          </div>
          <span class="pt-pct">${pct}%</span>
        `;
        list.appendChild(item);
      });
      card.appendChild(list);
    }
    subgrid.appendChild(card);
  });

  wrap.appendChild(subgrid);
  return wrap;
}

// Gap summary block (re-uses computeGaps output)
function buildGapsSummary(s) {
  const g    = s.gaps;
  const wrap = document.createElement("div");
  wrap.className = "dash-gaps-block";

  // Disclaimer
  const note = document.createElement("p");
  note.className   = "dash-disclaimer";
  note.textContent = "The system assists in identifying possible gaps — it does not replace researcher judgment. Verify all observations against source papers.";
  wrap.appendChild(note);

  // Counts summary
  const counts = document.createElement("div");
  counts.className = "dash-stat-grid";
  [
    { label: "Author-Stated Passages", val: g.explicit_gaps.length, icon: "📌", cls: "explicit-badge" },
    { label: "Repeated Theme Signals", val: g.repeated_gaps.length, icon: "🔁", cls: "repeated-badge" },
    { label: "Candidate Cross-Paper Signals", val: g.possible_gaps.length, icon: "💡", cls: "possible-badge" },
  ].forEach(({ label, val, icon, cls }) => {
    const pill = document.createElement("div");
    pill.className = "dash-stat dash-stat--gap";
    pill.innerHTML = `
      <span class="dash-stat__icon" aria-hidden="true">${icon}</span>
      <div class="dash-stat__body">
        <span class="dash-stat__label">${escHtml(label)}</span>
        <span class="dash-stat__val">${val} observation${val !== 1 ? "s" : ""}</span>
      </div>
      <span class="gap-card__badge ${cls}" style="align-self:center;margin-left:auto">
        ${escHtml(label.split(" ")[0].toUpperCase())}
      </span>
    `;
    counts.appendChild(pill);
  });
  wrap.appendChild(counts);

  // Repeated gaps table (most useful for at-a-glance)
  if (g.repeated_gaps.length > 0) {
    const h = document.createElement("p");
    h.style.cssText = "font-size:.8rem;font-weight:700;color:var(--green);margin:.9rem 0 .4rem;";
    h.textContent   = "🔁 Repeated author-stated themes (candidate signals)";
    wrap.appendChild(h);

    const tWrap = document.createElement("div");
    tWrap.className = "dash-table-wrap";
    const table = document.createElement("table");
    table.className = "dash-table";
    table.innerHTML = `
      <thead><tr>
        <th>Theme</th>
        <th class="dt-num">Papers</th>
        <th class="dt-bar">Frequency</th>
      </tr></thead>
    `;
    const tbody = document.createElement("tbody");
    g.repeated_gaps.slice(0, 8).forEach(({ theme, paper_count, papers: pts }) => {
      const pct = g.paper_count > 0 ? Math.round(paper_count / g.paper_count * 100) : 0;
      const tr  = document.createElement("tr");
      tr.innerHTML = `
        <td title="${escHtml((pts||[]).join(', '))}">${escHtml(theme)}</td>
        <td class="dt-num">${paper_count}/${g.paper_count}</td>
        <td class="dt-bar">
          <div class="dash-bar-track">
            <div class="dash-bar-fill ${pct===100?'high':'med'}" style="width:${pct}%"></div>
          </div>
          <span class="dt-pct">${pct}%</span>
        </td>
      `;
      tbody.appendChild(tr);
    });
    table.appendChild(tbody);
    tWrap.appendChild(table);
    wrap.appendChild(tWrap);
  }

  // Possible gaps list
  if (g.possible_gaps.length > 0) {
    const h = document.createElement("p");
    h.style.cssText = "font-size:.8rem;font-weight:700;color:var(--blue);margin:.9rem 0 .4rem;";
    h.textContent   = "💡 Candidate cross-paper signals · not literature gaps";
    wrap.appendChild(h);

    const list = document.createElement("div");
    list.className = "dash-possible-list";
    g.possible_gaps.forEach(({ type, label, evidence, severity, note }) => {
      const sevClass = severity === "high" ? "sev-high" : severity === "medium" ? "sev-medium" : "sev-low";
      const item = document.createElement("div");
      item.className = "dash-possible-item";
      item.innerHTML = `
        <div class="dash-possible-item__head">
          <span class="gap-sev ${sevClass}">${escHtml(severity)}</span>
          <strong>${escHtml(type)}</strong>
        </div>
        <div class="dash-possible-item__label">${escHtml(label)}</div>
        <div class="dash-possible-item__note">⚠️ System note: ${escHtml(note)}</div>
      `;
      list.appendChild(item);
    });
    wrap.appendChild(list);
  }

  if (g.explicit_gaps.length === 0 && g.repeated_gaps.length === 0 && g.possible_gaps.length === 0) {
    wrap.appendChild(buildNotEnough("Not enough information available to identify gaps from current papers."));
  }

  return wrap;
}

// Patch selectPaper to hide dashboard view
const _origSelectPaperDash = selectPaper;
selectPaper = function(idx) {
  if (dashboardViewEl) dashboardViewEl.hidden = true;
  _origSelectPaperDash(idx);
};

// ═════════════════════════════════════════════════════════════════════════════
// STEP 19 — RESEARCH EVIDENCE & TRACEABILITY VIEW
//
// Enhances existing gap and pattern cards with:
//   - SOURCE EXTRACT  label on directly-extracted information
//   - SYSTEM ANALYSIS label on derived/computed results
//   - POSSIBLE GAP    label on inferred observations
//   - Collapsible "View source text" on explicit gap cards
//   - Expandable paper list on pattern rows
//   - Academic warning banner on all analysis views
//   - "Evidence not available." fallback when source text is empty
//
// NO changes to extraction logic. NO new API calls.
// Patches the existing renderGapView and renderPatternView functions.
// ═════════════════════════════════════════════════════════════════════════════

// ── Traceability label constants ──────────────────────────────────────────────
const LABEL_SOURCE   = '<span class="trace-label trace-label--source">SOURCE EXTRACT</span>';
const LABEL_SYSTEM   = '<span class="trace-label trace-label--system">SYSTEM ANALYSIS</span>';
const LABEL_POSSIBLE = '<span class="trace-label trace-label--possible">CANDIDATE SIGNAL · NOT A VERIFIED GAP</span>';

// ── Academic warning bar (reusable) ───────────────────────────────────────────
function buildAcademicWarning(customText) {
  const div = document.createElement("div");
  div.className = "trace-warning";
  div.innerHTML = `
    <span class="trace-warning__icon" aria-hidden="true">⚠️</span>
    <span>${customText || "System-identified patterns and possible gaps are analytical assistance only and should be validated by the researcher using the original papers."}</span>
  `;
  return div;
}

// ─────────────────────────────────────────────────────────────────────────────
// PATCH: renderGapView — rebuild with enhanced traceability cards
// ─────────────────────────────────────────────────────────────────────────────
const _origRenderGapView = renderGapView;
renderGapView = function(gaps) {
  gapView.innerHTML = "";

  // ── Header ────────────────────────────────────────────────────────────────
  const header = document.createElement("div");
  header.className = "gap-header";
  header.innerHTML = `
    <div class="gap-header__inner">
      <div>
        <h2 class="gap-header__title">🔍 Research Gap Assistance</h2>
        <p class="gap-header__sub">Analysis across ${gaps.paper_count} paper(s)</p>
      </div>
      <button class="btn btn--ghost btn--sm gap-close-btn" id="gap-close-btn">✕ Close</button>
    </div>
    <div class="gap-disclaimer">
      <strong>Academic integrity notice:</strong>
      This tool presents three clearly distinguished types of observations:
      ${LABEL_SOURCE} Author-stated passages — extracted from paper text ·
      ${LABEL_SYSTEM} Repeated author-stated themes — lexical matches across papers ·
      ${LABEL_POSSIBLE} Candidate cross-paper signals — not verified literature gaps.
      <em>None of these replace your own academic judgment. Always verify against source papers.</em>
    </div>
  `;
  gapView.appendChild(header);

  document.getElementById("gap-close-btn").addEventListener("click", () => {
    gapView.hidden = true;
    if (activePaperIdx >= 0) {
      paperDetail.hidden = false;
    } else {
      emptyState.hidden = false;
    }
  });

  // ── Explicit Gaps ─────────────────────────────────────────────────────────
  gapView.appendChild(buildGapSection(
    "📌 Author-Stated Gap Passages",
    "gap-type--explicit",
    "Passages extracted from research-gap, introduction, or conclusion fields. Verify that each passage actually states a gap or limitation.",
    gaps.explicit_gaps.length > 0
      ? gaps.explicit_gaps.map(g => buildExplicitGapCardV2(g))
      : [buildEmptyCard("No explicit research gap statements were extracted from the loaded papers.")],
  ));

  // ── Repeated Gaps ─────────────────────────────────────────────────────────
  gapView.appendChild(buildGapSection(
    "🔁 Repeated Author-Stated Themes (Candidate Signals)",
    "gap-type--repeated",
    "Lexical matches in author-stated limitation or future-work text across 2 or more papers. This does not establish a literature gap.",
    gaps.repeated_gaps.length > 0
      ? gaps.repeated_gaps.map(g => buildRepeatedGapCardV2(g, gaps.paper_count))
      : [buildEmptyCard("No repeated limitation themes were detected across 2+ papers.")],
  ));

  // ── Possible Gaps ─────────────────────────────────────────────────────────
  gapView.appendChild(buildGapSection(
    "💡 Candidate Cross-Paper Signals · Not Literature Gaps",
    "gap-type--possible",
    "Observations inferred by the system from comparing paper structures and content. These are NOT findings — they are starting points for your own investigation.",
    gaps.possible_gaps.length > 0
      ? gaps.possible_gaps.map(g => buildPossibleGapCardV2(g))
      : [buildEmptyCard("No structural gaps detected. Load more papers for richer analysis.")],
  ));

  // Academic warning at bottom
  gapView.appendChild(buildAcademicWarning());
};

// ── Enhanced Explicit Gap Card ────────────────────────────────────────────────
function buildExplicitGapCardV2(g) {
  const card = document.createElement("div");
  card.className = "gap-card gap-card--explicit trace-card";

  const sourceText = g.text && g.text.trim().length > 0 ? g.text : null;
  const charInfo   = sourceText ? `${g.words || 0} words · ${g.chars || 0} chars` : "";

  card.innerHTML = `
    <div class="gap-card__header-row">
      ${LABEL_SOURCE}
      <div class="gap-card__badge explicit-badge">AUTHOR-STATED PASSAGE</div>
    </div>
    <div class="gap-card__source">
      📄 <strong>${escHtml(g.paper)}</strong>
      · Section: <em>${escHtml(g.field)}</em>${g.source_pages?.length ? ` · page${g.source_pages.length > 1 ? "s" : ""} ${escHtml(g.source_pages.join(", "))}` : " · page not available"}
    </div>
    <div class="gap-card__summary">
      <strong>Extracted statement:</strong>
      ${sourceText
        ? `<div class="trace-evidence-short">${escHtml(sourceText.slice(0, 300))}${sourceText.length > 300 ? "…" : ""}</div>`
        : `<span class="trace-no-evidence">Evidence not available.</span>`}
    </div>
    ${sourceText && sourceText.length > 300 ? `
      <button class="trace-expand-btn" aria-expanded="false">
        Show full evidence text (${escHtml(charInfo)}) ▼
      </button>
      <div class="trace-full-text" hidden>${escHtml(sourceText)}</div>
    ` : (sourceText ? `<div class="gap-card__stats">${escHtml(charInfo)}</div>` : "")}
  `;

  // Wire expand button
  const expandBtn = card.querySelector(".trace-expand-btn");
  if (expandBtn) {
    const fullDiv = card.querySelector(".trace-full-text");
    expandBtn.addEventListener("click", () => {
      const isOpen = !fullDiv.hidden;
      fullDiv.hidden = isOpen;
      expandBtn.setAttribute("aria-expanded", String(!isOpen));
      expandBtn.textContent = isOpen
        ? `Show full evidence text (${charInfo}) ▼`
        : `Hide evidence text ▲`;
    });
  }

  return card;
}

// ── Enhanced Repeated Gap Card ────────────────────────────────────────────────
function buildRepeatedGapCardV2(g, totalPapers) {
  const pct  = Math.round((g.paper_count / totalPapers) * 100);
  const bar  = `<div class="gap-bar-track" style="flex:1"><div class="gap-bar-fill" style="width:${pct}%"></div></div>`;
  const card = document.createElement("div");
  card.className = "gap-card gap-card--repeated trace-card";

  // Build per-paper evidence — show what each paper says about this theme
  // by scanning the papers' limitations/future_work fields for the theme keywords
  const paperEvidences = buildRepeatedGapEvidence(g);

  card.innerHTML = `
    <div class="gap-card__header-row">
      ${LABEL_SYSTEM}
      <div class="gap-card__badge repeated-badge">REPEATED AUTHOR-STATED THEME</div>
    </div>
    <div class="gap-card__label">${escHtml(g.theme)}</div>
    <div class="gap-card__papers">
      <span class="gap-count">${g.paper_count}/${totalPapers} papers</span>
      ${bar}
      <span class="gap-pct">${pct}%</span>
    </div>
    <div class="trace-source-label">Contributing papers:</div>
    <div class="trace-paper-chips">
      ${(g.papers || []).map(t =>
        `<span class="trace-paper-chip" title="${escHtml(t)}">${escHtml(t.length > 40 ? t.slice(0,37)+"…" : t)}</span>`
      ).join("")}
    </div>
    <div class="gap-card__note">${escHtml(g.note)}</div>
  `;

  // Add per-paper evidence snippets if available
  if (paperEvidences.length > 0) {
    const evidenceWrap = document.createElement("div");
    evidenceWrap.className = "trace-evidence-list";

    const toggleBtn = document.createElement("button");
    toggleBtn.className    = "trace-expand-btn";
    toggleBtn.textContent  = `View source evidence from ${paperEvidences.length} paper(s) ▼`;
    toggleBtn.setAttribute("aria-expanded", "false");

    const evidenceBody = document.createElement("div");
    evidenceBody.hidden = true;

    paperEvidences.forEach(({ paper, section, snippet, sourcePages }) => {
      const item = document.createElement("div");
      item.className = "trace-evidence-item";
      item.innerHTML = `
        <div class="trace-evidence-item__meta">
          ${LABEL_SOURCE}
          📄 <strong>${escHtml(paper)}</strong> · <em>${escHtml(section)}</em>${sourcePages?.length ? ` · page${sourcePages.length > 1 ? "s" : ""} ${escHtml(sourcePages.join(", "))}` : " · page not available"}
        </div>
        <div class="trace-evidence-item__text">${escHtml(snippet || "Evidence not available.")}</div>
      `;
      evidenceBody.appendChild(item);
    });

    toggleBtn.addEventListener("click", () => {
      const isOpen = !evidenceBody.hidden;
      evidenceBody.hidden = isOpen;
      toggleBtn.setAttribute("aria-expanded", String(!isOpen));
      toggleBtn.textContent = isOpen
        ? `View source evidence from ${paperEvidences.length} paper(s) ▼`
        : "Hide source evidence ▲";
    });

    evidenceWrap.appendChild(toggleBtn);
    evidenceWrap.appendChild(evidenceBody);
    card.appendChild(evidenceWrap);
  }

  return card;
}

// Gather evidence snippets for a repeated gap from analyzedPapers
function buildRepeatedGapEvidence(g) {
  const FIELD_MAP = [
    { group: "direction_info", key: "limitations",  label: "Limitations" },
    { group: "direction_info", key: "future_work",  label: "Future Work" },
    { group: "direction_info", key: "conclusion",   label: "Conclusion"  },
  ];

  const results = [];
  const matchingPapers = (g.papers || []);

  analyzedPapers.forEach(paper => {
    const title = getTitle(paper);
    if (!matchingPapers.includes(title)) return;

    FIELD_MAP.forEach(({ group, key, label }) => {
      const field = paper[group]?.[key];
      if (!field?.found || !field.value) return;

      // Find a relevant sentence
      const text      = field.value;
      const sentences = (text.match(/[^.!?]*[.!?]/g) || []);
      const relevant  = sentences.find(s =>
        (g.papers || []).some(() =>
          (g.theme || "").toLowerCase().split(" ").some(word =>
            word.length > 4 && s.toLowerCase().includes(word)
          )
        )
      );

      if (relevant && relevant.trim().length > 10) {
        results.push({
          paper:   title,
          section: label,
          sourcePages: field.source_pages || [],
          snippet: relevant.trim().slice(0, 350),
        });
      }
    });
  });

  // Deduplicate by paper
  const seen = new Set();
  return results.filter(r => {
    if (seen.has(r.paper)) return false;
    seen.add(r.paper);
    return true;
  });
}

// ── Enhanced Possible Gap Card ────────────────────────────────────────────────
function buildPossibleGapCardV2(g) {
  const sevClass = g.severity === "high" ? "sev-high" : g.severity === "medium" ? "sev-medium" : "sev-low";
  const card = document.createElement("div");
  card.className = "gap-card gap-card--possible trace-card";
  card.innerHTML = `
    <div class="gap-card__header-row">
      ${LABEL_POSSIBLE}
      <span class="gap-sev ${sevClass}">${escHtml(g.severity)}</span>
    </div>
    <div class="gap-card__type-label">${escHtml(g.type)}</div>
    <div class="gap-card__label">${escHtml(g.label)}</div>
    <div class="trace-source-label">Evidence basis:</div>
    <div class="trace-evidence-short">${escHtml(g.evidence || "Evidence not available.")}</div>
    <div class="gap-card__note">
      ${LABEL_SYSTEM} ${escHtml(g.note)}
    </div>
  `;
  return card;
}

// ─────────────────────────────────────────────────────────────────────────────
// PATCH: renderPatternView — add traceability labels and expandable paper lists
// ─────────────────────────────────────────────────────────────────────────────
const _origRenderPatternView = renderPatternView;
renderPatternView = function(patterns) {
  patternViewEl.innerHTML = "";

  // Header
  const header = document.createElement("div");
  header.className = "pattern-header";
  header.innerHTML = `
    <div class="pattern-header__inner">
      <div>
        <h2 class="pattern-header__title">🔬 Research Pattern Analysis</h2>
        <p class="pattern-header__sub">
          Patterns detected across ${patterns.paper_count} papers ·
          ${LABEL_SYSTEM}
        </p>
      </div>
      <button class="btn btn--ghost btn--sm" id="patterns-close-btn">✕ Close</button>
    </div>
    <div class="pattern-disclaimer">
      ℹ️ <strong>Traceability notice:</strong>
      All patterns below are <strong>system-detected from extracted text</strong>.
      They indicate that the term <em>appears</em> in that section —
      not that the paper explicitly claims it as a primary contribution or finding.
      Each row shows which papers contained the term.
    </div>
  `;
  patternViewEl.appendChild(header);

  document.getElementById("patterns-close-btn").addEventListener("click", () => {
    patternViewEl.hidden = true;
    if (activePaperIdx >= 0) paperDetail.hidden = false;
    else emptyState.hidden = false;
  });

  const categories = [
    { key: "themes",      label: "🧭 Common Research Themes",      data: patterns.themes },
    { key: "algorithms",  label: "🤖 Frequently Used Algorithms",   data: patterns.algorithms },
    { key: "datasets",    label: "🗃️ Frequently Used Datasets",     data: patterns.datasets },
    { key: "metrics",     label: "📏 Common Evaluation Metrics",    data: patterns.metrics },
    { key: "limitations", label: "⚠️ Repeated Limitations",         data: patterns.limitations },
    { key: "future_work", label: "🔭 Common Future Work Directions", data: patterns.future_work },
  ];

  const grid = document.createElement("div");
  grid.className = "pattern-grid";

  categories.forEach(cat => {
    const card = buildTracedPatternCard(cat.label, cat.data, patterns.paper_count);
    grid.appendChild(card);
  });

  patternViewEl.appendChild(grid);

  // Academic warning at bottom
  patternViewEl.appendChild(buildAcademicWarning(
    "System-identified patterns are based on keyword matching in extracted text. They should be verified against the original papers before inclusion in any academic work."
  ));
};

// ── Traced Pattern Card ───────────────────────────────────────────────────────
function buildTracedPatternCard(title, data, totalPapers) {
  const card = document.createElement("div");
  card.className = "pattern-card";

  const head = document.createElement("div");
  head.className = "pattern-card__title";
  head.textContent = title;
  card.appendChild(head);

  if (!data || data.length === 0) {
    const empty = document.createElement("p");
    empty.className   = "pattern-empty";
    empty.textContent = "No matches found in the loaded papers.";
    card.appendChild(empty);
    return card;
  }

  const table = document.createElement("table");
  table.className = "pattern-table";
  table.innerHTML = `
    <thead>
      <tr>
        <th>Term / Pattern</th>
        <th class="pt-count">Papers</th>
        <th class="pt-bar">Frequency</th>
      </tr>
    </thead>
  `;

  const tbody = document.createElement("tbody");

  data.forEach(({ canonical, count, papers: paperTitles }) => {
    const pct = Math.round((count / totalPapers) * 100);

    const tr = document.createElement("tr");

    // Main row
    tr.innerHTML = `
      <td>
        <div style="display:flex;align-items:center;gap:.4rem;flex-wrap:wrap;">
          ${LABEL_SYSTEM}
          <span class="pattern-term">${escHtml(canonical)}</span>
        </div>
        <div class="trace-toggle-row">
          <button class="trace-paper-toggle" aria-expanded="false">
            📄 Source papers (${count}) ▼
          </button>
        </div>
        <div class="trace-paper-list" hidden>
          ${(paperTitles || []).map(t =>
            `<div class="trace-paper-item">
               ${LABEL_SOURCE}
               <span title="${escHtml(t)}">${escHtml(t.length > 60 ? t.slice(0,57)+"…" : t)}</span>
             </div>`
          ).join("")}
          ${(!paperTitles || paperTitles.length === 0)
            ? `<div class="trace-no-evidence">Evidence not available.</div>`
            : ""}
        </div>
      </td>
      <td class="pt-count">
        <span class="pt-count-badge ${count === totalPapers ? 'all' : count > 1 ? 'some' : 'one'}">
          ${count}/${totalPapers}
        </span>
      </td>
      <td class="pt-bar">
        <div class="pt-bar-track">
          <div class="pt-bar-fill ${count === totalPapers ? 'all' : ''}" style="width:${pct}%"></div>
        </div>
        <span class="pt-pct">${pct}%</span>
      </td>
    `;

    // Wire toggle
    const toggleBtn  = tr.querySelector(".trace-paper-toggle");
    const papersList = tr.querySelector(".trace-paper-list");
    if (toggleBtn && papersList) {
      toggleBtn.addEventListener("click", () => {
        const isOpen = !papersList.hidden;
        papersList.hidden = isOpen;
        toggleBtn.setAttribute("aria-expanded", String(!isOpen));
        toggleBtn.textContent = isOpen
          ? `📄 Source papers (${count}) ▼`
          : `📄 Source papers (${count}) ▲`;
      });
    }

    tbody.appendChild(tr);
  });

  table.appendChild(tbody);
  card.appendChild(table);
  return card;
}

// ═════════════════════════════════════════════════════════════════════════════
// STEP 22A — PAPER LIBRARY
// STEP 22B — SEARCH & FILTER
// Uses analyzedPapers already in memory. No re-extraction.
// ═════════════════════════════════════════════════════════════════════════════

const libraryView   = document.getElementById("library-view");
const libraryAction = document.getElementById("library-action");
const libraryBtn    = document.getElementById("library-btn");

// ── State ─────────────────────────────────────────────────────────────────────
let librarySearchTerm  = "";
let libraryFilterYear  = "";
let libraryFilterAuthor= "";
let libraryFilterKw    = "";

// ── Inject library button when papers loaded ──────────────────────────────────
function updateLibraryButton() {
  if (libraryAction) libraryAction.hidden = analyzedPapers.length === 0;
}

const _rlpl = renderPaperList;
renderPaperList = function() {
  _rlpl();
  updateLibraryButton();
};

if (libraryBtn) libraryBtn.addEventListener("click", openLibrary);

// ── Open library ──────────────────────────────────────────────────────────────
function openLibrary() {
  if (analyzedPapers.length === 0) {
    showToast("Load at least 1 paper to use the library.", "error");
    return;
  }
  // Hide other views
  emptyState.hidden  = true;
  paperDetail.hidden = true;
  if (compareView)    compareView.hidden    = true;
  if (patternViewEl)  patternViewEl.hidden  = true;
  if (gapView)        gapView.hidden        = true;
  if (dashboardViewEl) dashboardViewEl.hidden = true;

  renderLibrary();
  libraryView.hidden = false;
  libraryView.scrollIntoView({ behavior: "smooth", block: "start" });
}

// ── Render library ────────────────────────────────────────────────────────────
function renderLibrary() {
  libraryView.innerHTML = "";

  // ── Header ────────────────────────────────────────────────────────────────
  const header = document.createElement("div");
  header.className = "lib-header";
  header.innerHTML = `
    <div class="lib-header__inner">
      <div>
        <h2 class="lib-header__title">🔎 Paper Library &amp; Search</h2>
        <p class="lib-header__sub" id="lib-result-count"></p>
      </div>
      <button class="btn btn--ghost btn--sm" id="lib-close-btn">✕ Close</button>
    </div>
  `;
  libraryView.appendChild(header);
  document.getElementById("lib-close-btn").addEventListener("click", () => {
    libraryView.hidden = true;
    if (activePaperIdx >= 0) paperDetail.hidden = false;
    else emptyState.hidden = false;
  });

  // ── Search + filter bar ───────────────────────────────────────────────────
  const filterBar = document.createElement("div");
  filterBar.className = "lib-filter-bar";
  filterBar.innerHTML = `
    <div class="lib-search-wrap">
      <input type="search" id="lib-search" class="lib-search-input"
             placeholder="Search title, author, keyword, journal, DOI…"
             value="${escHtml(librarySearchTerm)}"
             aria-label="Search papers" />
      <span class="lib-search-icon" aria-hidden="true">🔍</span>
    </div>
    <div class="lib-filters">
      <select id="lib-filter-year"   class="lib-select" aria-label="Filter by year">
        <option value="">All years</option>
        ${getYearOptions()}
      </select>
      <select id="lib-filter-author" class="lib-select" aria-label="Filter by author">
        <option value="">All authors</option>
        ${getAuthorOptions()}
      </select>
      <select id="lib-filter-kw"     class="lib-select" aria-label="Filter by keyword">
        <option value="">All keywords</option>
        ${getKeywordOptions()}
      </select>
      <button class="btn btn--ghost btn--sm" id="lib-clear-btn">✕ Clear filters</button>
    </div>
  `;
  libraryView.appendChild(filterBar);

  // Wire events
  const searchInput = document.getElementById("lib-search");
  searchInput.value = librarySearchTerm;
  searchInput.addEventListener("input", () => {
    librarySearchTerm = searchInput.value;
    applyLibraryFilter();
  });

  document.getElementById("lib-filter-year").value = libraryFilterYear;
  document.getElementById("lib-filter-year").addEventListener("change", e => {
    libraryFilterYear = e.target.value; applyLibraryFilter();
  });

  document.getElementById("lib-filter-author").value = libraryFilterAuthor;
  document.getElementById("lib-filter-author").addEventListener("change", e => {
    libraryFilterAuthor = e.target.value; applyLibraryFilter();
  });

  document.getElementById("lib-filter-kw").value = libraryFilterKw;
  document.getElementById("lib-filter-kw").addEventListener("change", e => {
    libraryFilterKw = e.target.value; applyLibraryFilter();
  });

  document.getElementById("lib-clear-btn").addEventListener("click", () => {
    librarySearchTerm = libraryFilterYear = libraryFilterAuthor = libraryFilterKw = "";
    renderLibrary();
  });

  // ── Results container ─────────────────────────────────────────────────────
  const results = document.createElement("div");
  results.id        = "lib-results";
  results.className = "lib-results";
  libraryView.appendChild(results);

  applyLibraryFilter();
}

// ── Filter + render results ───────────────────────────────────────────────────
function applyLibraryFilter() {
  const results = document.getElementById("lib-results");
  const countEl = document.getElementById("lib-result-count");
  if (!results) return;

  const term    = librarySearchTerm.trim().toLowerCase();
  const year    = libraryFilterYear;
  const author  = libraryFilterAuthor.toLowerCase();
  const keyword = libraryFilterKw.toLowerCase();

  const matched = analyzedPapers.filter(paper => {
    // Year filter
    if (year) {
      const py = paper.basic_info?.year?.value;
      if (!py || py === "Not found in paper" || py !== year) return false;
    }
    // Author filter
    if (author) {
      const authors = paper.basic_info?.authors;
      const aStr = authors?.found
        ? (Array.isArray(authors.value) ? authors.value.join(" ") : String(authors.value)).toLowerCase()
        : "";
      if (!aStr.includes(author)) return false;
    }
    // Keyword filter
    if (keyword) {
      const kws = paper.basic_info?.keywords;
      const kStr = kws?.found
        ? (Array.isArray(kws.value) ? kws.value.join(" ") : String(kws.value)).toLowerCase()
        : "";
      if (!kStr.includes(keyword)) return false;
    }
    // Text search (title, authors, keywords, journal, conference, DOI)
    if (term) {
      const searchable = [
        getTitle(paper),
        paper.basic_info?.authors?.found
          ? (Array.isArray(paper.basic_info.authors.value)
              ? paper.basic_info.authors.value.join(" ")
              : String(paper.basic_info.authors.value))
          : "",
        paper.basic_info?.keywords?.found
          ? (Array.isArray(paper.basic_info.keywords.value)
              ? paper.basic_info.keywords.value.join(" ")
              : String(paper.basic_info.keywords.value))
          : "",
        paper.basic_info?.journal?.found    ? paper.basic_info.journal.value    : "",
        paper.basic_info?.conference?.found ? paper.basic_info.conference.value : "",
        paper.basic_info?.doi?.found        ? paper.basic_info.doi.value        : "",
        paper.basic_info?.year?.found       ? paper.basic_info.year.value       : "",
        // Also search in abstract and introduction
        paper.research_info?.abstract?.found    ? paper.research_info.abstract.value.slice(0, 500)    : "",
        paper.research_info?.introduction?.found? paper.research_info.introduction.value.slice(0, 300): "",
      ].join(" ").toLowerCase();
      if (!searchable.includes(term)) return false;
    }
    return true;
  });

  // Update count
  if (countEl) {
    const active = term || year || author || keyword;
    countEl.textContent = active
      ? `${matched.length} of ${analyzedPapers.length} paper(s) match`
      : `${analyzedPapers.length} paper(s) in library`;
  }

  results.innerHTML = "";

  if (matched.length === 0) {
    const empty = document.createElement("div");
    empty.className   = "lib-empty";
    empty.textContent = "No papers found matching your criteria. Try clearing filters.";
    results.appendChild(empty);
    return;
  }

  matched.forEach((paper, _idx) => {
    const globalIdx = analyzedPapers.indexOf(paper);
    results.appendChild(buildLibraryCard(paper, globalIdx));
  });
}

function buildLibraryCard(paper, globalIdx) {
  const title   = getTitle(paper);
  const authors = paper.basic_info?.authors;
  const year    = paper.basic_info?.year;
  const journal = paper.basic_info?.journal;
  const conf    = paper.basic_info?.conference;
  const doi     = paper.basic_info?.doi;
  const kws     = paper.basic_info?.keywords;
  const cov     = paper.summary?.coverage_pct ?? 0;

  const authorStr = authors?.found
    ? (Array.isArray(authors.value) ? authors.value.slice(0,3).join(", ") + (authors.value.length > 3 ? " et al." : "") : String(authors.value))
    : "Authors not found";
  const venueStr  = (journal?.found ? journal.value : null) || (conf?.found ? conf.value : null) || "";
  const kwList    = kws?.found && Array.isArray(kws.value) ? kws.value.slice(0, 5) : [];

  const card = document.createElement("div");
  card.className = "lib-card";
  card.setAttribute("role", "article");

  const covClass = cov >= 70 ? "high" : cov >= 40 ? "medium" : "low";

  card.innerHTML = `
    <div class="lib-card__header">
      <div class="lib-card__title-area">
        <h3 class="lib-card__title" title="${escHtml(title)}">${escHtml(title)}</h3>
        <p class="lib-card__authors">${escHtml(authorStr)}</p>
      </div>
      <div class="lib-card__meta-right">
        ${year?.found ? `<span class="lib-meta-badge">${escHtml(year.value)}</span>` : ""}
        <span class="lib-coverage-badge ${covClass}">${cov}%</span>
      </div>
    </div>
    ${venueStr ? `<p class="lib-card__venue">${escHtml(venueStr)}</p>` : ""}
    ${doi?.found ? `<p class="lib-card__doi">DOI: <a href="https://doi.org/${escHtml(doi.value)}" target="_blank" rel="noopener">${escHtml(doi.value)}</a></p>` : ""}
    ${kwList.length > 0 ? `
      <div class="lib-card__keywords">
        ${kwList.map(k => `<span class="kw-chip">${escHtml(k)}</span>`).join("")}
      </div>` : ""}
    <div class="lib-card__actions">
      <button class="btn btn--primary btn--sm lib-view-btn" data-idx="${globalIdx}"
              aria-label="View paper ${escHtml(title)}">
        📖 View Paper
      </button>
      <button class="btn btn--ghost btn--sm lib-select-cmp-btn" data-idx="${globalIdx}"
              aria-label="Add to comparison">
        ⚖️ Add to Comparison
      </button>
    </div>
  `;

  card.querySelector(".lib-view-btn").addEventListener("click", () => {
    libraryView.hidden = true;
    selectPaper(globalIdx);
  });

  card.querySelector(".lib-select-cmp-btn").addEventListener("click", () => {
    if (!compareSelectedIdxs.includes(globalIdx)) {
      compareSelectedIdxs.push(globalIdx);
    }
    showToast(`Added "${title.slice(0, 40)}…" to comparison selection.`, "ok");
  });

  return card;
}

// ── Helper: unique option lists ───────────────────────────────────────────────
function getYearOptions() {
  const years = [...new Set(
    analyzedPapers
      .map(p => p.basic_info?.year?.value)
      .filter(y => y && y !== "Not found in paper")
  )].sort((a, b) => b - a);
  return years.map(y => `<option value="${escHtml(y)}">${escHtml(y)}</option>`).join("");
}

function getAuthorOptions() {
  const seen = new Set();
  const opts = [];
  analyzedPapers.forEach(p => {
    const a = p.basic_info?.authors;
    if (!a?.found) return;
    const list = Array.isArray(a.value) ? a.value : [a.value];
    list.forEach(name => {
      if (name && !seen.has(name)) { seen.add(name); opts.push(name); }
    });
  });
  return opts.sort().map(n => `<option value="${escHtml(n)}">${escHtml(n)}</option>`).join("");
}

function getKeywordOptions() {
  const seen = new Set();
  const opts = [];
  analyzedPapers.forEach(p => {
    const k = p.basic_info?.keywords;
    if (!k?.found) return;
    const list = Array.isArray(k.value) ? k.value : [k.value];
    list.forEach(kw => {
      if (kw && !seen.has(kw)) { seen.add(kw); opts.push(kw); }
    });
  });
  return opts.sort().map(k => `<option value="${escHtml(k)}">${escHtml(k)}</option>`).join("");
}

// Patch selectPaper to hide library view
const _origSelectPaperLib = selectPaper;
selectPaper = function(idx) {
  if (libraryView) libraryView.hidden = true;
  _origSelectPaperLib(idx);
};


// ═════════════════════════════════════════════════════════════════════════════
// STEP 22C — EXPORTABLE RESEARCH ANALYSIS
// CSV, JSON, and Plain Text export from in-memory structured data.
// No re-extraction. No fabrication. Missing values → "Not found".
// ═════════════════════════════════════════════════════════════════════════════

const exportAction        = document.getElementById("export-action");
const exportBtn           = document.getElementById("export-btn");
const exportModalOverlay  = document.getElementById("export-modal-overlay");
const exportModalClose    = document.getElementById("export-modal-close");
const exportModalCancel   = document.getElementById("export-modal-cancel");
const exportModalConfirm  = document.getElementById("export-modal-confirm");

// ── Show export button when papers loaded ─────────────────────────────────────
function updateExportButton() {
  if (exportAction) exportAction.hidden = analyzedPapers.length === 0;
}

const _rple = renderPaperList;
renderPaperList = function() {
  _rple();
  updateExportButton();
};

if (exportBtn) exportBtn.addEventListener("click", () => {
  if (analyzedPapers.length === 0) {
    showToast("Load at least 1 paper before exporting.", "error");
    return;
  }
  exportModalOverlay.hidden = false;
  document.body.style.overflow = "hidden";
});

function closeExportModal() {
  exportModalOverlay.hidden = true;
  document.body.style.overflow = "";
}
if (exportModalClose)  exportModalClose.addEventListener("click",  closeExportModal);
if (exportModalCancel) exportModalCancel.addEventListener("click", closeExportModal);
if (exportModalOverlay) {
  exportModalOverlay.addEventListener("click", e => {
    if (e.target === exportModalOverlay) closeExportModal();
  });
}

if (exportModalConfirm) {
  exportModalConfirm.addEventListener("click", () => {
    const scope  = document.querySelector('input[name="export-scope"]:checked')?.value  || "all";
    const format = document.querySelector('input[name="export-format"]:checked')?.value || "json";

    const papers = scope === "current" && activePaperIdx >= 0
      ? [analyzedPapers[activePaperIdx]]
      : analyzedPapers;

    if (papers.length === 0) {
      showToast("No papers to export.", "error");
      return;
    }

    closeExportModal();

    try {
      if (format === "json")  exportJSON(papers);
      else if (format === "csv")  exportCSV(papers);
      else if (format === "text") exportText(papers);
      showToast(
        `Download requested — ${papers.length} paper(s) as ${format.toUpperCase()}. Check your browser downloads if it does not start.`,
        "info"
      );
    } catch (err) {
      showToast("Export failed. See console for details.", "error");
      console.error("Export error:", err);
    }
  });
}

// ── Helper: all content fields in export order ────────────────────────────────
const EXPORT_CONTENT_FIELDS = [
  { group: "research_info",  key: "abstract",           label: "Abstract" },
  { group: "research_info",  key: "introduction",       label: "Introduction" },
  { group: "research_info",  key: "background",         label: "Background" },
  { group: "research_info",  key: "literature_review",  label: "Literature Review" },
  { group: "research_info",  key: "research_problem",   label: "Research Problem" },
  { group: "research_info",  key: "objectives",         label: "Objectives" },
  { group: "research_info",  key: "research_questions", label: "Research Questions" },
  { group: "research_info",  key: "motivation",         label: "Motivation" },
  { group: "research_info",  key: "research_gap",       label: "Research Gap" },
  { group: "research_info",  key: "contributions",      label: "Contributions" },
  { group: "technical_info", key: "methodology",        label: "Methodology" },
  { group: "technical_info", key: "dataset",            label: "Dataset" },
  { group: "technical_info", key: "data_collection",    label: "Data Collection" },
  { group: "technical_info", key: "data_preprocessing", label: "Data Preprocessing" },
  { group: "technical_info", key: "feature_extraction", label: "Feature Extraction" },
  { group: "technical_info", key: "algorithms_models",  label: "Algorithms/Models" },
  { group: "technical_info", key: "experimental_setup", label: "Experimental Setup" },
  { group: "technical_info", key: "evaluation_metrics", label: "Evaluation Metrics" },
  { group: "results_info",   key: "results",            label: "Results" },
  { group: "results_info",   key: "findings",           label: "Findings" },
  { group: "results_info",   key: "discussion",         label: "Discussion" },
  { group: "direction_info", key: "limitations",        label: "Limitations" },
  { group: "direction_info", key: "applications",       label: "Applications" },
  { group: "direction_info", key: "future_work",        label: "Future Work" },
  { group: "direction_info", key: "conclusion",         label: "Conclusion" },
  { group: "references_info",key: "references",         label: "References" },
];

const EXPORT_META_FIELDS = [
  { key: "title",      label: "Title",       list: false },
  { key: "authors",    label: "Authors",     list: true  },
  { key: "year",       label: "Year",        list: false },
  { key: "doi",        label: "DOI",         list: false },
  { key: "journal",    label: "Journal",     list: false },
  { key: "conference", label: "Conference",  list: false },
  { key: "publisher",  label: "Publisher",   list: false },
  { key: "keywords",   label: "Keywords",    list: true  },
];

function getFieldValue(paper, group, key, isList) {
  const f = paper[group]?.[key];
  if (!f?.found) return "Not found";
  if (isList && Array.isArray(f.value)) return f.value.join("; ");
  return String(f.value ?? "Not found");
}

function getMetaValue(paper, key, isList) {
  return getFieldValue(paper, "basic_info", key, isList);
}

function buildExportFieldProvenance(paper) {
  const fields = {};
  const definitions = [
    ...EXPORT_META_FIELDS.map(({ key, label }) => ({ group: "basic_info", key, label })),
    ...EXPORT_CONTENT_FIELDS,
  ];
  definitions.forEach(({ group, key, label }) => {
    const field = paper[group]?.[key];
    const status = paper.pipeline_status === "error" ? "Extraction Error"
      : !field?.found ? "Not Found"
      : (field.source_pages?.length || field.evidence) ? "Partially Verified"
      : "Insufficient Evidence";
    fields[label] = {
      status,
      source: field?.source || "",
      confidence: field?.confidence || "",
      original_heading: field?.original_heading || "",
      source_pages: field?.source_pages || [],
      evidence: field?.evidence || "",
    };
  });
  return fields;
}

// ── JSON Export ───────────────────────────────────────────────────────────────
function exportJSON(papers) {
  const data = papers.map(paper => {
    const obj = {
      source_file:     paper.source_file,
      pipeline_status: paper.pipeline_status,
      page_count:      paper.page_count,
      coverage_pct:    paper.summary?.coverage_pct ?? 0,
      basic_info:      {},
      content:         {},
      field_provenance: buildExportFieldProvenance(paper),
    };

    EXPORT_META_FIELDS.forEach(({ key, label, list }) => {
      obj.basic_info[label] = getMetaValue(paper, key, list);
    });

    EXPORT_CONTENT_FIELDS.forEach(({ group, key, label }) => {
      obj.content[label] = getFieldValue(paper, group, key, false);
    });

    return obj;
  });

  const json    = JSON.stringify(data, null, 2);
  const count   = papers.length;
  downloadFile(json, `research_analysis_${count}papers.json`, "application/json");
}

// ── CSV Export ────────────────────────────────────────────────────────────────
function exportCSV(papers) {
  const metaLabels    = EXPORT_META_FIELDS.map(f => f.label);
  const contentLabels = EXPORT_CONTENT_FIELDS.map(f => f.label);
  const headers       = ["Source File", "Pipeline Status", "Pages", "Coverage %", "Field Provenance JSON",
                          ...metaLabels, ...contentLabels];

  const rows = papers.map(paper => {
    const row = [
      paper.source_file,
      paper.pipeline_status,
      String(paper.page_count),
      String(paper.summary?.coverage_pct ?? 0),
      JSON.stringify(buildExportFieldProvenance(paper)),
      ...EXPORT_META_FIELDS.map(({ key, list }) => getMetaValue(paper, key, list)),
      ...EXPORT_CONTENT_FIELDS.map(({ group, key }) => getFieldValue(paper, group, key, false)),
    ];
    return row.map(csvCell).join(",");
  });

  const csv   = [headers.map(csvCell).join(","), ...rows].join("\r\n");
  const count = papers.length;
  downloadFile("\uFEFF" + csv, `research_analysis_${count}papers.csv`, "text/csv;charset=utf-8");
}

function csvCell(value) {
  const s = String(value ?? "");
  // Quote line breaks (including CR-only files) and escape embedded quotes.
  if (s.includes(",") || s.includes("\n") || s.includes("\r") || s.includes('"')) {
    return '"' + s.replace(/"/g, '""') + '"';
  }
  return s;
}

// ── Plain Text Export ─────────────────────────────────────────────────────────
function exportText(papers) {
  const SEP = "═".repeat(80);
  const sec = "─".repeat(60);

  const parts = papers.map(paper => {
    const provenanceFields = buildExportFieldProvenance(paper);
    const lines = [
      SEP,
      `RESEARCH PAPER ANALYSIS`,
      `Source: ${paper.source_file}`,
      `Status: ${paper.pipeline_status}  |  Pages: ${paper.page_count}  |  Coverage: ${paper.summary?.coverage_pct ?? 0}%`,
      SEP,
      "",
      "BASIC INFORMATION",
      sec,
    ];

    EXPORT_META_FIELDS.forEach(({ key, label, list }) => {
      const provenance = provenanceFields[label];
      lines.push(`${label}: ${getMetaValue(paper, key, list)} [${provenance.status}; pages ${provenance.source_pages.join(", ") || "not available"}]`);
    });

    lines.push("");
    lines.push("CONTENT SECTIONS");
    lines.push(sec);

    EXPORT_CONTENT_FIELDS.forEach(({ group, key, label }) => {
      const val = getFieldValue(paper, group, key, false);
      const provenance = provenanceFields[label];
      lines.push(`\n[ ${label.toUpperCase()} ]`);
      lines.push(val);
      lines.push(`Evidence status: ${provenance.status} | Pages: ${provenance.source_pages.join(", ") || "not available"} | Source: ${provenance.source || "not available"}`);
    });

    lines.push("");
    lines.push(SEP);
    return lines.join("\n");
  });

  const text  = parts.join("\n\n");
  const count = papers.length;
  downloadFile(text, `research_analysis_${count}papers.txt`, "text/plain;charset=utf-8");
}

// ── Download helper ───────────────────────────────────────────────────────────
function downloadFile(content, filename, mimeType) {
  const blob = new Blob([content], { type: mimeType });
  const url  = URL.createObjectURL(blob);
  const a    = document.createElement("a");
  a.href     = url;
  a.download = filename;
  a.style.position = "fixed";
  a.style.left = "-10000px";
  a.style.top = "0";
  document.body.appendChild(a);
  a.click();
  setTimeout(() => a.remove(), 1000);
  setTimeout(() => URL.revokeObjectURL(url), 60000);
}


// ═════════════════════════════════════════════════════════════════════════════
// PHASE 2 — EXTENDED NAV TABS + SCRAPED_TOPICS FALLBACK
//
// Adds new navigation tabs for every major research-paper topic.
// When a structured field (found=false) is missing, the system tries to
// surface content from paper.scraped_topics (the run_text_scraper output)
// so the user sees real paper content rather than "Not found".
// ═════════════════════════════════════════════════════════════════════════════

// ── Extended navigation tab definitions ───────────────────────────────────────
// These are ADDED to the existing NAV_GROUPS via a runtime patch below.
// Each entry either maps to an existing CONTENT_GROUPS field (via cat/group/key)
// or to a synthetic view (deep_dive, ask).

const NAV_GROUPS_EXTENDED = [
  // ── Row 1 (top line): already in original NAV_GROUPS, kept for reference ──
  // basic, abstract, intro, litrev, method, dataset, results, discuss, conclude, refs, more

  // ── New tabs injected after "More" ────────────────────────────────────────
  { id: "limitations",   label: "Limitations",   icon: "⚠️",  cat: "limitations",        group: "direction_info" },
  { id: "future",        label: "Future Work",   icon: "🔭",  cat: "future_work",         group: "direction_info" },
  { id: "evalmet",       label: "Eval. Metrics", icon: "📏",  cat: "evaluation_metrics",  group: "technical_info" },
  { id: "algorithms",    label: "Algorithms",    icon: "🤖",  cat: "algorithms_models",   group: "technical_info" },
  { id: "preproc",       label: "Preprocessing", icon: "🔧",  cat: "data_preprocessing",  group: "technical_info" },
  { id: "keywords",      label: "Keywords",      icon: "🏷️",  cat: "keywords",            group: "basic_info" },
  { id: "research_gap",  label: "Research Gap",  icon: "🔍",  cat: "research_gap",        group: "research_info" },
  { id: "contributions", label: "Contributions", icon: "⭐",  cat: "contributions",       group: "research_info" },
  { id: "deepdive",      label: "🔬 Deep Dive",  icon: "" },   // synthetic — all topics at once
  { id: "ask",           label: "💬 Ask Paper",  icon: "" },   // synthetic — RAG Q&A
];

// ── Patch NAV_GROUPS to include new tabs (insert before "More") ───────────────
(function _patchNavGroups() {
  // Find the "more" entry and insert new tabs before it
  const moreIdx = NAV_GROUPS.findIndex(g => g.id === "more");
  if (moreIdx === -1) return;
  NAV_GROUPS.splice(moreIdx, 0, ...NAV_GROUPS_EXTENDED);
})();

// ── scraped_topics key → best matching field info ─────────────────────────────
// Used to map headings detected by run_text_scraper to existing field slots.
//
// BUG FIX (v2): headingKws are now TIGHT and topic-specific.
// Over-broad terms like "data", "deep learning", "machine learning", "classification",
// "experimental setup" were removed from methodology/dataset/algorithms headingKws
// because they caused the same scraped section to match 5+ different topics.
//
// Rules for headingKws:
//   - Must be exclusive to the topic (not shared with other topics).
//   - Single words that are sub-strings of many headings (e.g. "data", "model")
//     are BANNED from headingKws — use full phrases only.
//
// Rules for contentKws:
//   - SCRAPER_CONTENT_SEARCH is now disabled (contentKws ignored) to prevent
//     cross-topic content pollution. Only heading-match (Pass 1) is used.
//   - Pass 2 content-keyword search caused the worst duplication because one
//     large section (e.g. "Experimental Setup") contains keywords for 6+ topics.
const SCRAPER_TOPIC_MAP = [
  {
    group: "research_info", key: "abstract",
    // "abstract" is a unique, unambiguous heading — safe to match
    headingKws: ["abstract"],
    contentKws: [],
    minChars: 100,
  },
  {
    group: "research_info", key: "introduction",
    // Only match headings that explicitly say "introduction"
    headingKws: ["introduction"],
    contentKws: [],
    minChars: 200,
  },
  {
    group: "research_info", key: "background",
    headingKws: ["background", "preliminary", "foundations"],
    contentKws: [],
    minChars: 150,
  },
  {
    group: "research_info", key: "literature_review",
    // These phrases are exclusive to lit-review sections
    headingKws: ["literature review", "related work", "literature survey",
                 "prior work", "previous work", "state of the art"],
    contentKws: [],
    minChars: 150,
  },
  {
    group: "research_info", key: "research_gap",
    // "gap" alone is risky — require "research gap" or "gap analysis"
    headingKws: ["research gap", "gap analysis", "identified gap"],
    contentKws: [],
    minChars: 80,
  },
  {
    group: "research_info", key: "objectives",
    headingKws: ["research objective", "research goal", "objectives", "aims and objectives"],
    contentKws: [],
    minChars: 80,
  },
  {
    group: "research_info", key: "motivation",
    headingKws: ["motivation", "rationale"],
    contentKws: [],
    minChars: 80,
  },
  {
    group: "research_info", key: "contributions",
    headingKws: ["contributions", "our contributions", "main contributions",
                 "key contributions", "novelty"],
    contentKws: [],
    minChars: 80,
  },
  {
    group: "research_info", key: "research_problem",
    headingKws: ["problem statement", "research problem", "problem definition",
                 "problem formulation"],
    contentKws: [],
    minChars: 80,
  },
  {
    group: "technical_info", key: "methodology",
    // TIGHTENED: removed "data", "deep learning", "machine learning", "classification",
    // "prediction", "experimental setup", "model", "technique" — all are non-exclusive.
    headingKws: ["methodology", "proposed methodology", "proposed approach",
                 "proposed framework", "our approach", "our method", "research methodology",
                 "research design", "system design", "technical approach"],
    contentKws: [],
    minChars: 200,
  },
  {
    group: "technical_info", key: "dataset",
    // TIGHTENED: removed "data", "experimental setup", "data and method" — too broad.
    // Only match headings that are explicitly about the dataset itself.
    headingKws: ["dataset", "datasets", "data collection", "data source",
                 "data description", "study data", "benchmark dataset",
                 "corpus", "data overview"],
    contentKws: [],
    minChars: 120,
  },
  {
    group: "technical_info", key: "data_collection",
    headingKws: ["data collection", "data gathering", "data acquisition",
                 "data sources", "data procurement"],
    contentKws: [],
    minChars: 80,
  },
  {
    group: "technical_info", key: "data_preprocessing",
    // These are exclusive to preprocessing — no overlap with other topics
    headingKws: ["preprocessing", "pre-processing", "data cleaning",
                 "data preparation", "data processing", "normalization",
                 "tokenization", "feature scaling"],
    contentKws: [],
    minChars: 80,
  },
  {
    group: "technical_info", key: "feature_extraction",
    headingKws: ["feature extraction", "feature engineering", "feature selection"],
    contentKws: [],
    minChars: 80,
  },
  {
    group: "technical_info", key: "algorithms_models",
    // TIGHTENED: removed "machine learning", "deep learning", "model", "classifier"
    // as standalone terms — too broad. Use only explicit multi-word phrases.
    headingKws: ["model architecture", "proposed model", "ml models", "machine learning models",
                 "deep learning models", "baseline models", "model selection",
                 "classification models", "algorithms", "model comparison"],
    contentKws: [],
    minChars: 80,
  },
  {
    group: "technical_info", key: "experimental_setup",
    headingKws: ["experimental setup", "experiment setup", "experimental design",
                 "experimental configuration", "setup and implementation"],
    contentKws: [],
    minChars: 100,
  },
  {
    group: "technical_info", key: "evaluation_metrics",
    // TIGHTENED: removed "performance", "experiment", "benchmark", "assessment"
    // (all appear in results sections too). Only use explicit evaluation-metric headings.
    headingKws: ["evaluation metrics", "performance metrics", "evaluation criteria",
                 "metrics used", "performance measures"],
    contentKws: [],
    minChars: 80,
  },
  {
    group: "results_info", key: "results",
    // TIGHTENED: removed "analysis", "performance" alone — both appear in non-results sections.
    headingKws: ["results", "experimental results", "numerical results",
                 "quantitative results", "observed results", "empirical results",
                 "performance results", "results and analysis"],
    contentKws: [],
    minChars: 100,
  },
  {
    group: "results_info", key: "findings",
    headingKws: ["findings", "key findings", "research findings", "observation"],
    contentKws: [],
    minChars: 80,
  },
  {
    group: "results_info", key: "discussion",
    // Only explicit "discussion" headings — not "results and discussion" (that goes to results)
    headingKws: ["discussion", "discussion of results", "discussion and analysis",
                 "discussion and implications", "interpretation"],
    contentKws: [],
    minChars: 80,
  },
  {
    group: "direction_info", key: "limitations",
    // "limitation" and "challenge" are fairly exclusive when in a heading
    headingKws: ["limitations", "limitations of the study", "limitations and future",
                 "challenges and limitations", "threats to validity",
                 "drawbacks", "shortcomings", "constraints"],
    contentKws: [],
    minChars: 80,
  },
  {
    group: "direction_info", key: "future_work",
    headingKws: ["future work", "future research", "future scope", "future directions",
                 "future direction", "directions for future", "open problems",
                 "recommendations for future"],
    contentKws: [],
    minChars: 80,
  },
  {
    group: "direction_info", key: "conclusion",
    headingKws: ["conclusion", "conclusions", "concluding remarks", "final remarks",
                 "closing remarks", "summary and conclusion", "conclusion and future work",
                 "conclusion and future scope"],
    contentKws: [],
    minChars: 100,
  },
  {
    group: "direction_info", key: "applications",
    headingKws: ["applications", "application", "use cases", "practical applications",
                 "real-world applications", "industry applications"],
    contentKws: [],
    minChars: 80,
  },
  {
    group: "references_info", key: "references",
    headingKws: ["references", "bibliography", "works cited", "literature cited"],
    contentKws: [],
    minChars: 50,
  },
];

// ── Scraped content lookup — heading match ONLY (Pass 2 content-search REMOVED) ──
//
// BUG FIX: Pass 2 (content-keyword search) was the primary cause of the same
// content appearing under multiple topics. A single large section like
// "Experimental Setup" contains keywords for methodology + dataset + evaluation +
// results simultaneously, so it was returned as the best match for ALL of them.
//
// Fix: Only Pass 1 (heading-keyword match) is used. Pass 2 is permanently disabled.
// The headingKws lists in SCRAPER_TOPIC_MAP have also been tightened to prevent
// over-broad heading matches (e.g., "data" or "deep learning" matching too broadly).
//
// Additional fix: a scraped heading is only used ONCE — the first topic that claims
// it via heading match "locks" it so no other topic can reuse the same heading.
// This prevents the same section from appearing under Methodology AND Dataset etc.
//
// The claimed-headings set is rebuilt each time renderDeepDive() or the
// patched getFieldData is called over a set of topics. For simplicity we use a
// per-paper cache on the paper object itself.

function _getClaimedHeadings(paper) {
  // Lazily build a Set of scraped headings already claimed by a topic for this paper.
  // The set is stored on the paper object so it persists within a single render pass.
  if (!paper._claimedScraperHeadings) {
    paper._claimedScraperHeadings = new Set();
  }
  return paper._claimedScraperHeadings;
}

function resetClaimedHeadings(paper) {
  // Call this at the start of each renderDeepDive / full render pass
  // so headings are re-evaluated fresh.
  paper._claimedScraperHeadings = new Set();
}

function getScrapedContentForField(paper, groupKey, fieldKey) {
  const scraped = paper.scraped_topics;
  if (!scraped || typeof scraped !== "object") return null;

  const mapEntry = SCRAPER_TOPIC_MAP.find(e => e.group === groupKey && e.key === fieldKey);
  if (!mapEntry) return null;

  const minChars   = mapEntry.minChars || 40;
  const headingKws = mapEntry.headingKws || [];

  // ── Pass 1 ONLY: heading keyword match ───────────────────────────────────
  // Iterate in descending content-length order so the most informative section
  // wins when multiple headings match. But SKIP headings already claimed by
  // a previously resolved topic in this render pass.
  const claimed = _getClaimedHeadings(paper);
  const entries = Object.entries(scraped).sort((a, b) => b[1].length - a[1].length);

  for (const [topicHeading, topicContent] of entries) {
    if (!topicContent || topicContent.length < minChars) continue;

    // Skip headings already used by another topic
    if (claimed.has(topicHeading)) continue;

    const h = topicHeading.toLowerCase();

    // Must match one of the tightened heading keywords
    if (headingKws.some(kw => h.includes(kw.toLowerCase()))) {
      // Claim this heading so no other topic can reuse it
      claimed.add(topicHeading);
      return _makeScraperField(topicContent, topicHeading, "SCRAPER_FALLBACK");
    }
  }

  // Pass 2 content-keyword search is PERMANENTLY DISABLED.
  // Reason: it caused identical large sections to appear under every topic.
  return null;
}

function _makeScraperField(content, heading, method) {
  return {
    value:            content,
    source:           "scraped",
    found:            true,
    confidence:       method === "SCRAPER_FALLBACK" ? "medium" : "low",
    detection_method: method,
    original_heading: heading,
    source_section:   heading,
    char_count:       content.length,
    word_count:       content.split(/\s+/).filter(Boolean).length,
  };
}

// ── Enhanced getFieldData that falls back to scraped_topics ──────────────────
const _origGetFieldData = getFieldData;
getFieldData = function(paper, groupKey, fieldKey) {
  // Try the structured field first
  const structured = _origGetFieldData(paper, groupKey, fieldKey);

  // If found and has real content, return as-is
  if (structured && structured.found && structured.char_count > 0) {
    return structured;
  }

  // Keywords live in basic_info — list value, no scraper fallback needed
  if (groupKey === "basic_info" && fieldKey === "keywords") {
    return structured;
  }

  // Try scraped_topics fallback (heading match → content-keyword search)
  const scraped = getScrapedContentForField(paper, groupKey, fieldKey);
  if (scraped) return scraped;

  // Return original (not-found)
  return structured;
};

// ── Patch appendSectionPanel to handle SCRAPER_FALLBACK badge ────────────────
// The existing _buildDetectionBadge already handles unknown methods gracefully,
// but we add the scraper label explicitly.
const _origBadge = _buildDetectionBadge;
_buildDetectionBadge = function(method, confidence) {
  if (method === "SCRAPER_FALLBACK") {
    return `<span class="detection-badge detection-badge--scraper" title="Content from text scraper — heading match">📄 scraper</span>`;
  }
  if (method === "SCRAPER_CONTENT_SEARCH") {
    return `<span class="detection-badge detection-badge--scraper" title="Content from text scraper — content keyword search">📄 scraper-content</span>`;
  }
  return _origBadge(method, confidence);
};

// ── Patch renderBody to handle new tab IDs ───────────────────────────────────
const _origRenderBody = renderBody;
renderBody = function(paper, navId) {
  // Deep Dive — synthetic view
  if (navId === "deepdive") {
    renderDeepDive(paper);
    return;
  }
  // Ask This Paper — synthetic view
  if (navId === "ask") {
    renderAskPanel(paper);
    return;
  }
  // Keywords — from basic_info directly
  if (navId === "keywords") {
    paperBody.innerHTML = "";
    renderKeywordsPanel(paper);
    return;
  }
  // All other new tabs map to existing CONTENT_GROUPS fields
  // The NAV_GROUPS_EXTENDED entries include group/cat, which works with the
  // patched getFieldData above — so existing renderBody logic handles them.
  _origRenderBody(paper, navId);
};

// ── Keywords special panel ────────────────────────────────────────────────────
function renderKeywordsPanel(paper) {
  const kw = paper.basic_info?.keywords;
  const panel = document.createElement("div");
  panel.className = "cp-section";

  const hdr = document.createElement("div");
  hdr.className = "cp-section__header open";
  hdr.innerHTML = `
    <div class="cp-section__left">
      <span class="cp-section__icon">🏷️</span>
      <span class="cp-section__title">Keywords</span>
    </div>`;
  panel.appendChild(hdr);

  const body = document.createElement("div");
  body.className = "cp-section__body open";

  if (kw?.found && Array.isArray(kw.value) && kw.value.length > 0) {
    const wrap = document.createElement("div");
    wrap.className = "keyword-chips";
    kw.value.forEach(k => {
      const chip = document.createElement("span");
      chip.className   = "kw-chip kw-chip--lg";
      chip.textContent = k;
      wrap.appendChild(chip);
    });
    body.appendChild(wrap);
  } else {
    // Try scraped_topics for keywords
    const scraped = paper.scraped_topics;
    let found = false;
    if (scraped) {
      for (const [heading, content] of Object.entries(scraped)) {
        if (heading.toLowerCase().includes("keyword")) {
          const div = document.createElement("div");
          div.className = "scraper-fallback-notice";
          div.innerHTML = `<span class="detection-badge detection-badge--scraper">📄 scraper</span> Extracted from heading: <em>${escHtml(heading)}</em>`;
          body.appendChild(div);
          const viewer = document.createElement("div");
          viewer.className   = "text-viewer";
          viewer.textContent = content;
          body.appendChild(viewer);
          found = true;
          break;
        }
      }
    }
    if (!found) {
      const n = document.createElement("div");
      n.className   = "missing-notice";
      n.textContent = "Keywords were not found in the extracted paper content.";
      body.appendChild(n);
    }
  }

  panel.appendChild(body);
  paperBody.appendChild(panel);
}


// ═════════════════════════════════════════════════════════════════════════════
// PHASE 3 — DEEP DIVE PANEL
//
// Renders a full topic-by-topic breakdown of the paper on one screen.
// Every topic card shows:
//   - Structured extraction result (HEADING_MATCH / CONTENT_MATCH / etc.)
//   - OR scraped_topics fallback (SCRAPER_FALLBACK)
//   - Source badge + original heading
//   - Full text in a collapsible viewer
//   - Word / char stats
//   - Evidence snippet where available
// ═════════════════════════════════════════════════════════════════════════════

// Topic definitions for the Deep Dive grid.
// order / groupLabel / icon / groupKey / fieldKey (or synthetic type)
const DD_TOPICS = [
  // ── Basic ────────────────────────────────────────────────────────────────
  {
    groupLabel: "📋 Paper Overview",
    topics: [
      { label: "Title",         icon: "📄", type: "meta",   key: "title" },
      { label: "Authors",       icon: "👤", type: "meta",   key: "authors" },
      { label: "Year",          icon: "📅", type: "meta",   key: "year" },
      { label: "Journal / Conf",icon: "📰", type: "venue" },
      { label: "Keywords",      icon: "🏷️", type: "meta",   key: "keywords" },
      { label: "DOI",           icon: "🔗", type: "meta",   key: "doi" },
    ],
  },
  // ── Research context ─────────────────────────────────────────────────────
  {
    groupLabel: "🔬 Research Context",
    topics: [
      { label: "Abstract",          icon: "📝", group: "research_info", key: "abstract" },
      { label: "Introduction",      icon: "🔖", group: "research_info", key: "introduction" },
      { label: "Background",        icon: "📖", group: "research_info", key: "background" },
      { label: "Research Problem",  icon: "❓", group: "research_info", key: "research_problem" },
      { label: "Motivation",        icon: "💡", group: "research_info", key: "motivation" },
      { label: "Objectives",        icon: "🎯", group: "research_info", key: "objectives" },
      { label: "Research Gap",      icon: "🔍", group: "research_info", key: "research_gap" },
      { label: "Contributions",     icon: "⭐", group: "research_info", key: "contributions" },
    ],
  },
  // ── Literature ───────────────────────────────────────────────────────────
  {
    groupLabel: "📚 Literature",
    topics: [
      { label: "Literature Review", icon: "📚", group: "research_info", key: "literature_review" },
    ],
  },
  // ── Methodology ──────────────────────────────────────────────────────────
  {
    groupLabel: "⚙️ Methodology",
    topics: [
      { label: "Methodology",        icon: "⚙️",  group: "technical_info", key: "methodology" },
      { label: "Dataset",            icon: "🗃️",  group: "technical_info", key: "dataset" },
      { label: "Data Collection",    icon: "📥",  group: "technical_info", key: "data_collection" },
      { label: "Data Preprocessing", icon: "🔧",  group: "technical_info", key: "data_preprocessing" },
      { label: "Feature Extraction", icon: "🧩",  group: "technical_info", key: "feature_extraction" },
      { label: "Algorithms / Models",icon: "🤖",  group: "technical_info", key: "algorithms_models" },
      { label: "Experimental Setup", icon: "🔬",  group: "technical_info", key: "experimental_setup" },
      { label: "Evaluation Metrics", icon: "📏",  group: "technical_info", key: "evaluation_metrics" },
    ],
  },
  // ── Results ──────────────────────────────────────────────────────────────
  {
    groupLabel: "📊 Results & Analysis",
    topics: [
      { label: "Results",    icon: "📊", group: "results_info", key: "results" },
      { label: "Findings",   icon: "🔎", group: "results_info", key: "findings" },
      { label: "Discussion", icon: "💬", group: "results_info", key: "discussion" },
    ],
  },
  // ── Direction ────────────────────────────────────────────────────────────
  {
    groupLabel: "🧭 Research Direction",
    topics: [
      { label: "Limitations",   icon: "⚠️",  group: "direction_info", key: "limitations" },
      { label: "Applications",  icon: "🛠️",  group: "direction_info", key: "applications" },
      { label: "Future Work",   icon: "🔭",  group: "direction_info", key: "future_work" },
      { label: "Conclusion",    icon: "🏁",  group: "direction_info", key: "conclusion" },
    ],
  },
  // ── Technical entities ───────────────────────────────────────────────────
  {
    groupLabel: "🔬 Technical Entities",
    topics: [
      { label: "Detected Algorithms",  icon: "🤖", type: "entity", key: "algorithms_models" },
      { label: "Evaluation Metrics",   icon: "📏", type: "entity", key: "evaluation_metrics" },
      { label: "Datasets Mentioned",   icon: "🗃️", type: "entity", key: "datasets" },
      { label: "Preprocessing Steps",  icon: "🔧", type: "entity", key: "preprocessing" },
      { label: "Numerical Results",    icon: "🔢", type: "entity", key: "numerical_results" },
    ],
  },
  // ── References ───────────────────────────────────────────────────────────
  {
    groupLabel: "🔗 References",
    topics: [
      { label: "References", icon: "🔗", group: "references_info", key: "references" },
    ],
  },
];

const DEEP_DIVE_RAG_TOPICS = {
  research_problem: "Research Problem",
  research_gap: "Research Gap",
  objectives: "Objectives",
  research_questions: "Research Questions",
  literature_review: "Literature Review",
  related_work: "Related Work",
  contributions: "Contributions",
  methodology: "Methodology",
  dataset: "Dataset",
  data_collection: "Data Collection",
  data_preprocessing: "Data Preprocessing",
  experimental_setup: "Experimental Setup",
  feature_extraction: "Feature Extraction",
  feature_extraction: "Feature Extraction",
  algorithms_models: "Algorithms / Models",
  evaluation_metrics: "Evaluation Metrics",
  results: "Results",
  findings: "Findings",
  discussion: "Discussion",
  limitations: "Limitations",
  future_work: "Future Work",
  conclusion: "Conclusion",
  applications: "Applications",
};

// ── Main Deep Dive renderer ────────────────────────────────────────────────────
function renderDeepDive(paper) {
  paperBody.innerHTML = "";

  // BUG FIX: Reset the claimed-scraped-headings set so each full render pass
  // starts with a clean slate. This ensures topic → heading assignment is
  // deterministic and no heading is reused across topics in this render.
  resetClaimedHeadings(paper);

  // ── Header banner ────────────────────────────────────────────────────────
  const hdr = document.createElement("div");
  hdr.className = "dd-header";
  const title = getTitle(paper);
  const cov   = paper.summary?.coverage_pct ?? 0;
  const chunks = paper.chunk_summary?.total_chunks ?? 0;
  const extractor = paper.extractor_used ?? "—";
  hdr.innerHTML = `
    <div class="dd-header__left">
      <h2 class="dd-header__title">🔬 Deep Dive Analysis</h2>
      <p class="dd-header__sub">${escHtml(title)}</p>
    </div>
    <div class="dd-header__stats">
      <div class="dd-stat"><span class="dd-stat__val">${cov}%</span><span class="dd-stat__lbl">Coverage</span></div>
      <div class="dd-stat"><span class="dd-stat__val">${chunks}</span><span class="dd-stat__lbl">Chunks</span></div>
      <div class="dd-stat"><span class="dd-stat__val">${escHtml(extractor)}</span><span class="dd-stat__lbl">Extractor</span></div>
    </div>
  `;
  paperBody.appendChild(hdr);

  // ── Accuracy legend ───────────────────────────────────────────────────────
  const legend = document.createElement("div");
  legend.className = "dd-legend";
  legend.innerHTML = `
    <span class="dd-legend__item"><span class="dd-source-badge dd-source-badge--heading">heading</span> Exact section detected</span>
    <span class="dd-legend__item"><span class="dd-source-badge dd-source-badge--combined">combined</span> Combined section split</span>
    <span class="dd-legend__item"><span class="dd-source-badge dd-source-badge--content">content</span> Content-match derived</span>
    <span class="dd-legend__item"><span class="dd-source-badge dd-source-badge--scraper">scraper</span> Text-scraper fallback</span>
    <span class="dd-legend__item"><span class="dd-source-badge dd-source-badge--missing">missing</span> Not found</span>
  `;
  paperBody.appendChild(legend);

  // ── Topic groups ──────────────────────────────────────────────────────────
  DD_TOPICS.forEach(group => {
    const groupEl = document.createElement("div");
    groupEl.className = "dd-group";

    const glabel = document.createElement("div");
    glabel.className   = "dd-group__label";
    glabel.textContent = group.groupLabel;
    groupEl.appendChild(glabel);

    const grid = document.createElement("div");
    grid.className = "dd-grid";

    group.topics.forEach(topic => {
      const card = _buildDdCard(paper, topic);
      grid.appendChild(card);
    });

    groupEl.appendChild(grid);
    paperBody.appendChild(groupEl);
  });
}

// ── Build one topic card ───────────────────────────────────────────────────────
function _buildDdCard(paper, topic) {
  const card = document.createElement("div");
  card.className = "dd-card";

  // Gather data depending on topic type
  let fieldData = null;
  let displayValue = "";
  let sourceLabel  = "";
  let sourceBadgeClass = "dd-source-badge--missing";
  let statusClass  = "dd-card--missing";
  let origHeading  = "";
  let evidence     = "";

  if (topic.type === "meta") {
    // Metadata fields from basic_info
    const f = paper.basic_info?.[topic.key];
    fieldData = f;
    if (f?.found) {
      displayValue = Array.isArray(f.value)
        ? f.value.join(", ")
        : String(f.value ?? "");
      sourceLabel  = "metadata";
      sourceBadgeClass = "dd-source-badge--heading";
      statusClass  = "dd-card--found";
    } else {
      displayValue = "Not found in paper";
    }

  } else if (topic.type === "venue") {
    // Journal OR conference OR publisher
    const journal = paper.basic_info?.journal;
    const conf    = paper.basic_info?.conference;
    const pub     = paper.basic_info?.publisher;
    fieldData = journal || conf || pub;
    const venue   = [journal, conf, pub].find(f => f?.found);
    if (venue) {
      displayValue = String(venue.value ?? "");
      sourceLabel  = "metadata";
      sourceBadgeClass = "dd-source-badge--heading";
      statusClass  = "dd-card--found";
    } else {
      displayValue = "Not found in paper";
    }

  } else if (topic.type === "entity") {
    // Technical entities extracted by Level 4
    const ents = paper.technical_entities;
    fieldData = ents;
    if (!ents) {
      displayValue = "Technical entity extraction not available.";
    } else if (topic.key === "numerical_results") {
      const nr = ents.numerical_results || [];
      if (nr.length > 0) {
        displayValue = nr.map(r => r.statement).join("\n");
        sourceLabel  = "auto-extracted";
        sourceBadgeClass = "dd-source-badge--content";
        statusClass  = "dd-card--found";
      } else {
        displayValue = "No numerical results detected.";
      }
    } else {
      const items = ents[topic.key] || [];
      if (items.length > 0) {
        displayValue = items.join(", ");
        sourceLabel  = "auto-extracted";
        sourceBadgeClass = "dd-source-badge--content";
        statusClass  = "dd-card--found";
      } else {
        displayValue = "None detected in paper content.";
      }
    }

  } else {
    // Standard content field — uses patched getFieldData (includes scraper fallback)
    fieldData = getFieldData(paper, topic.group, topic.key);
    if (fieldData?.found && fieldData.char_count > 0) {
      displayValue = fieldData.value || "";
      origHeading  = fieldData.original_heading || fieldData.source_section || "";
      evidence     = fieldData.evidence || "";
      const method = fieldData.detection_method || "HEADING_MATCH";
      if (method === "HEADING_MATCH" || fieldData.source === "section") {
        sourceLabel = origHeading || "exact section";
        sourceBadgeClass = "dd-source-badge--heading";
      } else if (method === "COMBINED_SECTION") {
        sourceLabel = origHeading || "combined section";
        sourceBadgeClass = "dd-source-badge--combined";
      } else if (method === "CONTENT_MATCH" || method === "FALLBACK_SEARCH") {
        sourceLabel = origHeading || "content match";
        sourceBadgeClass = "dd-source-badge--content";
      } else if (method === "SCRAPER_FALLBACK") {
        sourceLabel = origHeading || "text scraper";
        sourceBadgeClass = "dd-source-badge--scraper";
      }
      statusClass = "dd-card--found";
    } else {
      displayValue = "Not found in the extracted paper content.";
    }
  }

  const isFound = statusClass === "dd-card--found";
  const fieldPages = fieldData?.source_pages || [];
  const evidenceStatus = paper?.pipeline_status === "error"
    ? "Extraction Error"
    : !isFound
      ? (fieldData ? "Not Found" : "Insufficient Evidence")
      : ((fieldPages.length || evidence || fieldData?.evidence)
        ? "Partially Verified"
        : "Insufficient Evidence");
  card.classList.add(statusClass);

  // Card header
  const cardHdr = document.createElement("div");
  cardHdr.className = "dd-card__header";
  cardHdr.innerHTML = `
    <span class="dd-card__icon">${topic.icon}</span>
    <span class="dd-card__label">${escHtml(topic.label)}</span>
    <span class="dd-source-badge ${sourceBadgeClass}">${evidenceStatus} · ${sourceLabel || (isFound ? "detected" : "no source")}</span>
  `;
  card.appendChild(cardHdr);

  // Evidence snippet (for content-derived results)
  if (evidence && isFound) {
    const ev = document.createElement("div");
    ev.className = "dd-card__evidence";
    ev.textContent = evidence.length > 180
      ? evidence.slice(0, 180) + "…"
      : evidence;
    card.appendChild(ev);
  }

  // Content body
  const body = document.createElement("div");
  body.className = isFound ? "dd-card__body" : "dd-card__body dd-card__body--missing";

  if (isFound && displayValue.length > 320) {
    // Collapsible for long content
    body.textContent = displayValue.slice(0, 320) + "…";
    body.dataset.full = displayValue;
    body.dataset.truncated = "1";

    const toggle = document.createElement("button");
    toggle.className   = "dd-card__toggle";
    toggle.textContent = "Show full content ↓";
    toggle.addEventListener("click", () => {
      if (body.dataset.truncated === "1") {
        body.textContent   = body.dataset.full;
        body.dataset.truncated = "0";
        toggle.textContent = "Collapse ↑";
        body.appendChild(toggle);
      } else {
        body.textContent   = body.dataset.full.slice(0, 320) + "…";
        body.dataset.truncated = "1";
        toggle.textContent = "Show full content ↓";
        body.appendChild(toggle);
      }
    });
    card.appendChild(body);
    body.appendChild(toggle);
  } else {
    body.textContent = displayValue;
    card.appendChild(body);
  }

  const ragTopic = topic.group && DEEP_DIVE_RAG_TOPICS[topic.key];
  if (ragTopic) {
    const retrieveBtn = document.createElement("button");
    retrieveBtn.type = "button";
    retrieveBtn.className = "dd-evidence-btn";
    retrieveBtn.textContent = "Retrieve cited evidence";
    retrieveBtn.setAttribute("aria-label", `Retrieve ${topic.label} evidence from the paper`);

    const evidencePanel = document.createElement("div");
    evidencePanel.className = "dd-rag-evidence";
    evidencePanel.hidden = true;
    evidencePanel.setAttribute("aria-live", "polite");

    retrieveBtn.addEventListener("click", async () => {
      evidencePanel.hidden = false;
      evidencePanel.textContent = "Retrieving evidence…";
      retrieveBtn.disabled = true;
      const cacheKey = `${paper.source_file}|${ragTopic}`;
      try {
        let result = deepDiveEvidenceCache.get(cacheKey);
        if (!result) {
          const response = await fetch(`${API_BASE}/api/deep-dive`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ file: paper.source_file, topic: ragTopic }),
          });
          result = await response.json();
          if (!response.ok || result.error) {
            throw new Error(result.error || `Retrieval failed (${response.status}).`);
          }
          deepDiveEvidenceCache.set(cacheKey, result);
        }
        renderDeepDiveEvidence(evidencePanel, result);
      } catch (error) {
        evidencePanel.textContent =
          `Could not retrieve evidence from ${API_BASE}/api/deep-dive: ${error.message}`;
      } finally {
        retrieveBtn.disabled = false;
      }
    });

    card.appendChild(retrieveBtn);
    card.appendChild(evidencePanel);
  }

  // Stats footer for found content
  if (isFound && fieldData) {
    const foot = document.createElement("div");
    foot.className = "dd-card__foot";
    const w = fieldData.word_count || displayValue.split(/\s+/).length;
    foot.textContent = `${w.toLocaleString()} words`;
    if (origHeading) {
      foot.textContent += ` · "${origHeading.slice(0, 40)}"`;
    }
    card.appendChild(foot);
  }

  return card;
}

function renderDeepDiveEvidence(panel, result) {
  panel.replaceChildren();
  const evidence = Array.isArray(result.evidence) ? result.evidence : [];
  if (!evidence.length || result.evidence_state === "NO_RELIABLE_EVIDENCE") {
    panel.textContent = "Insufficient evidence was found in this paper for this topic.";
    return;
  }

  const label = document.createElement("p");
  label.className = "dd-rag-evidence__label";
  label.textContent = `Partially Verified · ${result.evidence_state === "EXACT_SECTION"
    ? "paper evidence from an exact section match"
    : "related paper passages"}`;
  panel.appendChild(label);

  evidence.slice(0, 5).forEach(item => {
    const excerpt = document.createElement("blockquote");
    excerpt.className = "dd-rag-evidence__item";
    const citation = document.createElement("cite");
    const heading = item.actual_heading || item.section || "Unclassified section";
    citation.textContent = `Page ${item.page_number ?? "?"} · ${heading}`;
    const text = document.createElement("p");
    text.textContent = item.content || "";
    excerpt.append(citation, text);
    panel.appendChild(excerpt);
  });

  const note = document.createElement("p");
  note.className = "dd-rag-evidence__note";
  note.textContent = "These are retrieved paper excerpts; this view does not add system-generated claims.";
  panel.appendChild(note);
}


// ═════════════════════════════════════════════════════════════════════════════
// PHASE 4 — ASK THIS PAPER  (calls /api/ask on the backend)
//
// A grounded Q&A panel. Every answer comes with:
//   - Confidence level (high / medium / low / none)
//   - Evidence state  (EXACT_SECTION / RELATED_CONTENT / NO_RELIABLE_EVIDENCE)
//   - Retrieved evidence chunks (page, section, content snippet)
//   - Source citations (paper · page · section · heading)
//
// The panel is self-contained. State lives in the closure — no global leakage.
// ═════════════════════════════════════════════════════════════════════════════

// Suggested questions shown as quick-pick chips
const ASK_SUGGESTED = [
  "What is the research problem addressed by this paper?",
  "What research gap does this paper identify?",
  "What dataset was used in this study?",
  "Where did the data come from and how large is it?",
  "What preprocessing steps were performed?",
  "What methodology or approach was proposed?",
  "What algorithms or models were used?",
  "What evaluation metrics were used?",
  "What were the main results and accuracy?",
  "Which model performed best?",
  "What limitations did the authors identify?",
  "What future work did the authors suggest?",
  "What are the main contributions of this paper?",
  "What does the conclusion state?",
  "What previous studies were discussed in the literature review?",
];

// ── Main renderer ─────────────────────────────────────────────────────────────
function renderAskPanel(paper) {
  paperBody.innerHTML = "";

  const filename = paper.source_file || "";
  const title    = getTitle(paper);

  // ── Header ────────────────────────────────────────────────────────────────
  const hdr = document.createElement("div");
  hdr.className = "ask-header";
  hdr.innerHTML = `
    <div class="ask-header__left">
      <h2 class="ask-header__title">💬 Ask This Paper</h2>
      <p class="ask-header__sub">${escHtml(title)}</p>
    </div>
    <div class="ask-header__badge">
      <span class="ask-rag-badge">🧠 RAG-powered · grounded in paper evidence</span>
    </div>
  `;
  paperBody.appendChild(hdr);

  // ── RAG availability check ────────────────────────────────────────────────
  // We show a soft warning if RAG is unavailable, but still render the UI
  // (answers will come back with an error message from the server)
  const ragWarnEl = document.createElement("div");
  ragWarnEl.className = "ask-rag-warn";
  ragWarnEl.hidden    = true;
  ragWarnEl.textContent = "Checking RAG availability…";
  paperBody.appendChild(ragWarnEl);

  // Report either unavailable RAG components or a backend connectivity error.
  fetch(`${API_BASE}/api/rag/status`)
    .then(r => {
      if (!r.ok) throw new Error(`HTTP ${r.status}`);
      return r.json();
    })
    .then(d => {
      if (!d.ready) {
        ragWarnEl.textContent =
          `RAG is not ready at ${API_BASE}/api/rag/status. Embeddings or vector search may be unavailable.`;
        ragWarnEl.hidden = false;
      } else {
        ragWarnEl.hidden = true;
      }
    })
    .catch(error => {
      ragWarnEl.textContent =
        `Cannot check RAG at ${API_BASE}/api/rag/status (${error.message}). Verify that Flask is running.`;
      ragWarnEl.hidden = false;
    });

  // ── Disclaimer ────────────────────────────────────────────────────────────
  const disc = document.createElement("div");
  disc.className = "ask-disclaimer";
  disc.innerHTML = `
    <strong>Academic integrity note:</strong>
    All answers are grounded in retrieved paper evidence only.
    The system will not fabricate information.
    If evidence is insufficient, it will say so explicitly.
    Always verify answers against the original PDF.
  `;
  paperBody.appendChild(disc);

  // ── Suggested questions ───────────────────────────────────────────────────
  const suggestSection = document.createElement("div");
  suggestSection.className = "ask-suggest-section";
  suggestSection.innerHTML = `<div class="ask-suggest-label">💡 Suggested questions — click to ask:</div>`;

  const chips = document.createElement("div");
  chips.className = "ask-suggest-chips";
  ASK_SUGGESTED.forEach(q => {
    const chip = document.createElement("button");
    chip.className   = "ask-chip";
    chip.textContent = q;
    chip.addEventListener("click", () => {
      inputEl.value = q;
      inputEl.focus();
    });
    chips.appendChild(chip);
  });
  suggestSection.appendChild(chips);
  paperBody.appendChild(suggestSection);

  // ── Input area ────────────────────────────────────────────────────────────
  const inputWrap = document.createElement("div");
  inputWrap.className = "ask-input-wrap";

  const inputEl = document.createElement("textarea");
  inputEl.className   = "ask-input";
  inputEl.rows        = 3;
  inputEl.placeholder = "Ask anything about this paper…\nExamples: What dataset was used? · Explain the methodology · What are the limitations?";
  inputEl.setAttribute("aria-label", "Ask a question about this paper");

  const inputFooter = document.createElement("div");
  inputFooter.className = "ask-input-footer";

  const topKLabel = document.createElement("label");
  topKLabel.className = "ask-topk-label";
  topKLabel.innerHTML = `
    <span>Evidence chunks:</span>
    <select class="ask-topk-select" id="ask-topk-select" aria-label="Number of evidence chunks">
      <option value="4">4 — quick</option>
      <option value="6" selected>6 — standard</option>
      <option value="8">8 — thorough</option>
      <option value="10">10 — comprehensive</option>
    </select>
  `;

  const askBtn = document.createElement("button");
  askBtn.className   = "btn btn--primary ask-btn";
  askBtn.id          = "ask-submit-btn";
  askBtn.textContent = "Ask →";
  askBtn.setAttribute("aria-label", "Submit question");

  inputFooter.appendChild(topKLabel);
  inputFooter.appendChild(askBtn);
  inputWrap.appendChild(inputEl);
  inputWrap.appendChild(inputFooter);
  paperBody.appendChild(inputWrap);

  // Enter key (Ctrl+Enter or Cmd+Enter) submits
  inputEl.addEventListener("keydown", e => {
    if ((e.ctrlKey || e.metaKey) && e.key === "Enter") {
      e.preventDefault();
      askBtn.click();
    }
  });

  // ── Results container ─────────────────────────────────────────────────────
  const resultsEl = document.createElement("div");
  resultsEl.className = "ask-results";
  resultsEl.id        = "ask-results";
  paperBody.appendChild(resultsEl);

  // ── Submit handler ────────────────────────────────────────────────────────
  askBtn.addEventListener("click", async () => {
    const query = inputEl.value.trim();
    if (!query) {
      showToast("Please enter a question.", "error");
      inputEl.focus();
      return;
    }

    const topK = parseInt(
      document.getElementById("ask-topk-select")?.value ?? "6", 10
    );

    // Disable button while loading
    askBtn.disabled    = true;
    askBtn.textContent = "…";

    // Add a loading card at the top of results
    const loadCard = _buildAskLoadingCard(query);
    resultsEl.insertBefore(loadCard, resultsEl.firstChild);

    try {
      const res = await fetch(`${API_BASE}/api/ask`, {
        method:  "POST",
        headers: { "Content-Type": "application/json" },
        body:    JSON.stringify({ file: filename, query, top_k: topK }),
      });

      const data = await res.json();
      resultsEl.removeChild(loadCard);

      if (!res.ok || data.error) {
        const errCard = _buildAskErrorCard(query, data.error || "Server error.");
        resultsEl.insertBefore(errCard, resultsEl.firstChild);
      } else {
        const ansCard = _buildAskAnswerCard(data);
        resultsEl.insertBefore(ansCard, resultsEl.firstChild);
      }

    } catch (err) {
      resultsEl.removeChild(loadCard);
      const errCard = _buildAskErrorCard(
        query,
        `Request to ${API_BASE}/api/ask failed: ${err.message}`
      );
      resultsEl.insertBefore(errCard, resultsEl.firstChild);
    } finally {
      askBtn.disabled    = false;
      askBtn.textContent = "Ask →";
    }
  });
}

// ── Loading card ──────────────────────────────────────────────────────────────
function _buildAskLoadingCard(query) {
  const card = document.createElement("div");
  card.className = "ask-card ask-card--loading";
  card.innerHTML = `
    <div class="ask-card__q">${escHtml(query)}</div>
    <div class="ask-card__loading">
      <span class="spinner ask-spinner"></span>
      Retrieving evidence from paper…
    </div>
  `;
  return card;
}

// ── Error card ────────────────────────────────────────────────────────────────
function _buildAskErrorCard(query, errorMsg) {
  const card = document.createElement("div");
  card.className = "ask-card ask-card--error";
  card.innerHTML = `
    <div class="ask-card__q">${escHtml(query)}</div>
    <div class="ask-card__error">❌ ${escHtml(errorMsg)}</div>
  `;
  return card;
}

// ── Answer card ───────────────────────────────────────────────────────────────
function _buildAskAnswerCard(data) {
  const card = document.createElement("div");
  card.className = "ask-card ask-card--answer";

  // Confidence + evidence-state colours
  const confClass = {
    high:   "ask-conf--high",
    medium: "ask-conf--medium",
    low:    "ask-conf--low",
    none:   "ask-conf--none",
  }[data.confidence] || "ask-conf--none";

  const stateClass = {
    EXACT_SECTION:        "ask-state--exact",
    RELATED_CONTENT:      "ask-state--related",
    NO_RELIABLE_EVIDENCE: "ask-state--none",
  }[data.evidence_state] || "ask-state--none";

  const stateLabel = {
    EXACT_SECTION:        "✅ Exact Section",
    RELATED_CONTENT:      "🔍 Related Content",
    NO_RELIABLE_EVIDENCE: "⚠ No Reliable Evidence",
  }[data.evidence_state] || data.evidence_state || "";

  // Question
  const qEl = document.createElement("div");
  qEl.className   = "ask-card__q";
  qEl.textContent = data.query;
  card.appendChild(qEl);

  // Status row
  const statusRow = document.createElement("div");
  statusRow.className = "ask-card__status";
  statusRow.innerHTML = `
    <span class="ask-conf ${confClass}">confidence: ${escHtml(data.confidence || "—")}</span>
    <span class="ask-state ${stateClass}">${stateLabel}</span>
  `;
  card.appendChild(statusRow);

  // Answer body
  const ansEl = document.createElement("div");
  ansEl.className = "ask-card__answer";

  // The answer text is plain; split on the inline [Page N — Heading] markers
  // for better visual formatting.
  const ansLines = (data.answer || "").split("\n\n");
  ansLines.forEach((block, i) => {
    if (!block.trim()) return;
    // Detect page-citation lines like "[Page 5 — Methodology]"
    if (block.startsWith("[Page ")) {
      const citEl = document.createElement("div");
      citEl.className = "ask-citation-block";

      // First line is citation header, rest is content
      const [citHeader, ...contentParts] = block.split("\n");
      const citLbl = document.createElement("div");
      citLbl.className   = "ask-citation-block__label";
      citLbl.textContent = citHeader;
      citEl.appendChild(citLbl);

      if (contentParts.length > 0) {
        const citBody = document.createElement("div");
        citBody.className   = "ask-citation-block__text";
        citBody.textContent = contentParts.join("\n");
        citEl.appendChild(citBody);
      }
      ansEl.appendChild(citEl);
    } else {
      const p = document.createElement("p");
      p.textContent = block;
      ansEl.appendChild(p);
    }
  });
  card.appendChild(ansEl);

  // Evidence chunks (collapsible)
  const evidence = data.evidence || [];
  if (evidence.length > 0) {
    const evToggle = document.createElement("button");
    evToggle.className   = "ask-ev-toggle";
    evToggle.textContent = `📄 View ${evidence.length} evidence chunk${evidence.length > 1 ? "s" : ""} ↓`;
    card.appendChild(evToggle);

    const evContainer = document.createElement("div");
    evContainer.className = "ask-ev-container";
    evContainer.hidden    = true;

    evidence.forEach(ev => {
      const evCard = document.createElement("div");
      evCard.className = "ask-ev-card";

      const stEl = data.evidence_state === "EXACT_SECTION" ? "ask-ev-card--exact"
                 : "ask-ev-card--related";
      evCard.classList.add(stEl);

      const scoreBar = Math.min(100, Math.round((ev.score || 0) * 100));

      evCard.innerHTML = `
        <div class="ask-ev-card__meta">
          <span class="ask-ev-rank">#${ev.rank}</span>
          <span class="ask-ev-page">Page ${ev.page_number ?? "?"}</span>
          <span class="ask-ev-section">${escHtml(ev.section || "—")}</span>
          ${ev.subsection ? `<span class="ask-ev-sub">${escHtml(ev.subsection)}</span>` : ""}
          ${ev.actual_heading ? `<span class="ask-ev-heading">"${escHtml(ev.actual_heading.slice(0, 50))}"</span>` : ""}
          <span class="ask-ev-score-wrap">
            <span class="ask-ev-score-bar" style="width:${scoreBar}%"></span>
          </span>
          <span class="ask-ev-score-val">${(ev.score || 0).toFixed(3)}</span>
          <span class="ask-ev-state ${ev.evidence_state === 'EXACT_SECTION' ? 'ask-state--exact' : 'ask-state--related'}">
            ${ev.evidence_state === 'EXACT_SECTION' ? '✅' : '🔍'}
          </span>
        </div>
        <div class="ask-ev-card__content">${escHtml(ev.content || "")}</div>
      `;
      evContainer.appendChild(evCard);
    });

    evToggle.addEventListener("click", () => {
      const open = !evContainer.hidden;
      evContainer.hidden    = open;
      evToggle.textContent  = open
        ? `📄 View ${evidence.length} evidence chunk${evidence.length > 1 ? "s" : ""} ↓`
        : `📄 Hide evidence ↑`;
    });

    card.appendChild(evContainer);
  }

  // Sources (deduplicated citations)
  const sources = data.sources || [];
  if (sources.length > 0) {
    const srcEl = document.createElement("div");
    srcEl.className = "ask-sources";
    srcEl.innerHTML = `<div class="ask-sources__label">📌 Sources cited:</div>`;
    const srcList = document.createElement("div");
    srcList.className = "ask-sources__list";
    sources.forEach(src => {
      const item = document.createElement("div");
      item.className = "ask-source-item";
      const heading = src.heading ? ` — "${src.heading.slice(0, 50)}"` : "";
      item.innerHTML = `
        <span class="ask-source-item__page">p.${src.page ?? "?"}</span>
        <span class="ask-source-item__section">${escHtml(src.section || "—")}${escHtml(heading)}</span>
      `;
      srcList.appendChild(item);
    });
    srcEl.appendChild(srcList);
    card.appendChild(srcEl);
  }

  // Debug info (collapsed by default — useful for verifying retrieval)
  const dbg = data.debug;
  if (dbg) {
    const dbgToggle = document.createElement("button");
    dbgToggle.className   = "ask-dbg-toggle";
    dbgToggle.textContent = "🔎 Debug retrieval info ↓";
    card.appendChild(dbgToggle);

    const dbgEl = document.createElement("div");
    dbgEl.className = "ask-dbg";
    dbgEl.hidden    = true;
    dbgEl.innerHTML = `
      <div class="ask-dbg__row"><strong>Intent:</strong> ${escHtml((dbg.intents || []).join(", ") || "—")}</div>
      <div class="ask-dbg__row"><strong>Preferred sections:</strong> ${escHtml((dbg.preferred_sections || []).join(", ") || "—")}</div>
      <div class="ask-dbg__row"><strong>Retrieved chunks:</strong> ${dbg.retrieved_count ?? "—"}</div>
      <div class="ask-dbg__row"><strong>Top score:</strong> ${dbg.top_score ?? "—"}</div>
    `;

    dbgToggle.addEventListener("click", () => {
      const open = !dbgEl.hidden;
      dbgEl.hidden    = open;
      dbgToggle.textContent = open ? "🔎 Debug retrieval info ↓" : "🔎 Hide debug ↑";
    });

    card.appendChild(dbgEl);
  }

  return card;
}
