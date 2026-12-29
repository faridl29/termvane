"use strict";

const state = {
  meta: null,
  projects: [],
  projectId: null,
  selectedCountries: new Set(["us"]),
  latestResults: [],
  historyRows: [],
  showingLatest: false,
  sortKey: "opportunity_score",
  sortDir: "desc",
  expandedKey: null,
  acTerms: [],
  listings: [],
  optPlatform: "google_play",
  optLocale: "en-US",
  rivals: [],
  rivalsAutoRefreshed: false,
};

function esc(val) {
  return String(val ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

function fmtNum(n) {
  return Number(n || 0).toLocaleString("en-US");
}

function starIconSvg() {
  return `<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linejoin="round" aria-hidden="true"><path d="M12 3l2.9 5.9 6.5.9-4.7 4.6 1.1 6.5L12 17.8 6.2 20.9l1.1-6.5L2.6 9.8l6.5-.9z"/></svg>`;
}

function scoreColorClass(value, invert = false) {
  const v = Number(value || 0);
  if (invert) {
    if (v <= 35) return "positive-text";
    if (v <= 65) return "warning-text";
    return "negative-text";
  }
  if (v >= 65) return "positive-text";
  if (v >= 40) return "warning-text";
  return "negative-text";
}

async function api(url, opts = {}) {
  const headers = { ...(opts.headers || {}) };
  if (opts.body && typeof opts.body !== "string") {
    headers["Content-Type"] = "application/json";
    opts.body = JSON.stringify(opts.body);
  }
  const resp = await fetch(url, { ...opts, headers });
  const data = await resp.json().catch(() => ({}));
  if (!resp.ok) {
    throw new Error(data.error || `HTTP ${resp.status}`);
  }
  return data;
}

function setupThemeAndTabs() {
  const themeBtn = document.getElementById("theme-toggle");
  const themeLabel = document.getElementById("theme-label");
  const themeIcon = document.getElementById("theme-icon");
  const applyThemeIcon = (mode) => {
    themeLabel.textContent = mode === "dark" ? "Light mode" : "Dark mode";
    if (!themeIcon) return;
    themeIcon.innerHTML =
      mode === "dark"
        ? `<circle cx="12" cy="12" r="4" /><path d="M12 2v2M12 20v2M4.93 4.93l1.41 1.41M17.66 17.66l1.41 1.41M2 12h2M20 12h2M6.34 17.66l-1.41 1.41M19.07 4.93l-1.41 1.41" />`
        : `<path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z" />`;
  };
  const saved = localStorage.getItem("termvane-theme") || "dark";
  document.documentElement.dataset.theme = saved;
  applyThemeIcon(saved);

  themeBtn.addEventListener("click", () => {
    const root = document.documentElement;
    root.classList.add("theme-switching");
    const next = root.dataset.theme === "dark" ? "light" : "dark";
    root.dataset.theme = next;
    localStorage.setItem("termvane-theme", next);
    applyThemeIcon(next);
    void root.offsetHeight;
    requestAnimationFrame(() => root.classList.remove("theme-switching"));
  });

  document.querySelectorAll(".nav-item").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll(".nav-item").forEach((b) => {
        b.classList.remove("active");
        b.setAttribute("aria-selected", "false");
      });
      document.querySelectorAll(".panel").forEach((p) => p.classList.remove("active"));
      btn.classList.add("active");
      btn.setAttribute("aria-selected", "true");
      document.getElementById(`tab-${btn.dataset.tab}`).classList.add("active");
    });
  });
}

function renderStorefrontControls() {
  const storefronts = state.meta.storefronts;
  const chips = document.getElementById("country-chips");
  const allFive = ["us", "gb", "de", "nl", "jp"];
  const allFiveSelected = allFive.every((c) => state.selectedCountries.has(c)) && state.selectedCountries.size === 5;

  chips.innerHTML =
    storefronts
      .map(
        (sf) =>
          `<button type="button" class="chip chip-mono ${state.selectedCountries.has(sf.code) ? "active" : ""}" data-country="${esc(sf.code)}">${esc(sf.code.toUpperCase())}</button>`
      )
      .join("") +
    `<button type="button" id="btn-all-5-markets" class="chip ${allFiveSelected ? "active" : ""}">All 5 markets</button>`;

  chips.querySelectorAll(".chip[data-country]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const c = btn.dataset.country;
      if (state.selectedCountries.has(c) && state.selectedCountries.size > 1) {
        state.selectedCountries.delete(c);
      } else {
        state.selectedCountries.add(c);
      }
      renderStorefrontControls();
    });
  });

  document.getElementById("btn-all-5-markets").addEventListener("click", () => {
    state.selectedCountries = new Set(allFive);
    renderStorefrontControls();
  });

  const presetsWrap = document.getElementById("preset-buttons");
  presetsWrap.innerHTML = Object.keys(state.meta.presets)
    .map((code) => `<button type="button" class="chip" data-preset="${esc(code)}">Sample ${esc(code.toUpperCase())}</button>`)
    .join("");
  presetsWrap.querySelectorAll(".chip").forEach((btn) => {
    btn.addEventListener("click", () => {
      const code = btn.dataset.preset;
      const list = state.meta.presets[code] || [];
      document.getElementById("kw-input").value = list.join("\n");
      state.selectedCountries = new Set([code]);
      renderStorefrontControls();
    });
  });

  const selectIds = ["history-country-filter", "ac-country", "rival-country"];
  for (const id of selectIds) {
    const sel = document.getElementById(id);
    const keepAll = id === "history-country-filter";
    const prev = sel.value;
    sel.innerHTML =
      (keepAll ? `<option value="">All countries</option>` : "") +
      storefronts.map((sf) => `<option value="${esc(sf.code)}">${esc(sf.code.toUpperCase())} — ${esc(sf.name)}</option>`).join("");
    if (prev) sel.value = prev;
  }
}

function getActiveKeywordRows() {
  const rows = state.showingLatest ? state.latestResults : state.historyRows;
  const copy = [...rows];
  const k = state.sortKey;
  const dir = state.sortDir === "asc" ? 1 : -1;
  copy.sort((a, b) => {
    if (a.error && !b.error) return 1;
    if (!a.error && b.error) return -1;
    const va = a[k] ?? (typeof a[k] === "number" ? 0 : "");
    const vb = b[k] ?? (typeof b[k] === "number" ? 0 : "");
    if (typeof va === "string" || typeof vb === "string") {
      return String(va).localeCompare(String(vb)) * dir;
    }
    return (Number(va) - Number(vb)) * dir;
  });
  return copy;
}

function rowKeyFor(r, idx) {
  return `${r.id ?? "tmp"}-${r.country}-${r.keyword}-${idx}`;
}

function renderSummaryStats(rows) {
  const valid = rows.filter((r) => !r.error);
  document.getElementById("stat-total").textContent = fmtNum(state.historyRows.length);
  const countries = new Set(state.historyRows.map((r) => r.country));
  document.getElementById("stat-total-meta").textContent = countries.size
    ? `${countries.size} storefront(s) stored in SQLite`
    : "Stored locally in SQLite";

  if (!valid.length) {
    document.getElementById("stat-top-opp").textContent = "—";
    document.getElementById("stat-top-opp-meta").textContent = "Run a batch to score terms";
    document.getElementById("stat-low-diff").textContent = "—";
    document.getElementById("stat-low-diff-meta").textContent = "Easiest entry term";
    return;
  }

  const bestOpp = [...valid].sort((a, b) => Number(b.opportunity_score) - Number(a.opportunity_score))[0];
  const lowDiff = [...valid].sort((a, b) => Number(a.difficulty_score) - Number(b.difficulty_score))[0];

  document.getElementById("stat-top-opp").textContent = `${bestOpp.opportunity_score} / 100`;
  document.getElementById("stat-top-opp-meta").textContent = `${bestOpp.keyword} (${String(bestOpp.country).toUpperCase()})`;
  document.getElementById("stat-low-diff").textContent = `${lowDiff.difficulty_score} / 100`;
  document.getElementById("stat-low-diff-meta").textContent = `${lowDiff.keyword} (${String(lowDiff.country).toUpperCase()})`;
}

function renderOpportunityMatrix(rows) {
  const wrap = document.getElementById("opportunity-matrix");
  const readout = document.getElementById("matrix-readout");
  const valid = rows
    .map((r, idx) => ({ r, key: rowKeyFor(r, idx) }))
    .filter(({ r }) => !r.error);

  if (!valid.length) {
    wrap.innerHTML = `<p class="card-sub">Score keywords to plot demand against difficulty</p>`;
    readout.textContent = "No points yet";
    return;
  }

  const W = 560;
  const H = 215;
  const padL = 34;
  const padR = 16;
  const padT = 14;
  const padB = 28;
  const pw = W - padL - padR;
  const ph = H - padT - padB;
  const sx = (diff) => padL + (Math.max(0, Math.min(100, Number(diff))) / 100) * pw;
  const sy = (dem) => padT + ph - (Math.max(0, Math.min(100, Number(dem))) / 100) * ph;

  const midX = sx(50);
  const midY = sy(50);
  let gridSvg = `
    <rect x="${padL}" y="${padT}" width="${pw}" height="${ph}" fill="none" stroke="var(--border)" stroke-width="1" />
    <line x1="${midX}" y1="${padT}" x2="${midX}" y2="${padT + ph}" stroke="var(--border-strong)" stroke-width="1" stroke-dasharray="3 3" />
    <line x1="${padL}" y1="${midY}" x2="${padL + pw}" y2="${midY}" stroke="var(--border-strong)" stroke-width="1" stroke-dasharray="3 3" />`;
  for (const tick of [0, 50, 100]) {
    const x = sx(tick);
    const y = sy(tick);
    gridSvg += `<text x="${x}" y="${H - 12}" text-anchor="middle" fill="var(--text-muted)" font-size="10" font-family="var(--font-mono)">${tick}</text>`;
    gridSvg += `<text x="${padL - 7}" y="${y + 3}" text-anchor="end" fill="var(--text-muted)" font-size="10" font-family="var(--font-mono)">${tick}</text>`;
  }

  const maxOpp = Math.max(...valid.map((v) => Number(v.r.opportunity_score || 0)));
  let autoLabeledOne = false;
  const dotsSvg = valid
    .map(({ r, key }) => {
      const cx = sx(r.difficulty_score);
      const cy = sy(r.demand_score);
      const isSelected = state.expandedKey === key;
      const isLead = Number(r.opportunity_score) >= 75 || Number(r.opportunity_score) === maxOpp;
      const fill = isSelected || isLead ? "var(--accent)" : "var(--text-muted)";
      const radius = isSelected ? 6 : isLead ? 4.5 : 3.5;
      const label = `${r.keyword} (${String(r.country).toUpperCase()})`;
      let showLabel = valid.length <= 8 || isSelected;
      if (!showLabel && !autoLabeledOne && !state.expandedKey && Number(r.opportunity_score) === maxOpp) {
        showLabel = true;
        autoLabeledOne = true;
      }
      return `
        <g class="matrix-point" data-key="${esc(key)}" data-readout="${esc(`${label} · D${r.demand_score} · Diff${r.difficulty_score} · Opp${r.opportunity_score}`)}">
          <circle class="matrix-dot" cx="${cx}" cy="${cy}" r="${radius}" fill="${fill}" fill-opacity="${isSelected || isLead ? "1" : "0.7"}" stroke="var(--bg)" stroke-width="1.25" />
          ${showLabel ? `<text x="${cx + (cx > W - 120 ? -8 : 8)}" y="${cy + 3.5}" text-anchor="${cx > W - 120 ? "end" : "start"}" fill="${isSelected || isLead ? "var(--text)" : "var(--text-secondary)"}" font-size="10.5" font-family="var(--font-sans)">${esc(r.keyword)}</text>` : ""}
        </g>`;
    })
    .join("");

  wrap.innerHTML = `
    <svg class="matrix-svg" viewBox="0 0 ${W} ${H}" role="img" aria-label="Keyword opportunity scatter plot">
      ${gridSvg}
      <text x="${padL + 8}" y="${padT + 14}" fill="var(--text-muted)" font-size="10" font-family="var(--font-sans)">High demand, low difficulty</text>
      <text x="${padL + pw / 2}" y="${H - 1}" text-anchor="middle" fill="var(--text-muted)" font-size="9.5" font-family="var(--font-sans)">Difficulty →</text>
      <text x="10" y="${padT + ph / 2}" text-anchor="middle" fill="var(--text-muted)" font-size="9.5" font-family="var(--font-sans)" transform="rotate(-90 10 ${padT + ph / 2})">Demand →</text>
      ${dotsSvg}
    </svg>`;

  wrap.querySelectorAll(".matrix-point").forEach((node) => {
    node.addEventListener("mouseenter", () => {
      readout.textContent = node.dataset.readout;
    });
    node.addEventListener("click", () => {
      state.expandedKey = node.dataset.key;
      renderKeywordTable();
      const target = document.querySelector(`#kw-tbody tr.main-row[data-key="${CSS.escape(node.dataset.key)}"]`);
      if (target) target.scrollIntoView({ behavior: "smooth", block: "center" });
    });
  });
}

function renderKeywordTable() {
  const tbody = document.getElementById("kw-tbody");
  const rows = getActiveKeywordRows();
  document.getElementById("kw-count").textContent = String(rows.length);
  document.getElementById("btn-view-mode").textContent = state.showingLatest
    ? "View: Latest batch"
    : "View: History";

  renderSummaryStats(rows);
  renderOpportunityMatrix(rows);

  const countryFilter = document.getElementById("history-country-filter").value;
  const expParams = new URLSearchParams();
  if (state.projectId) expParams.set("project_id", String(state.projectId));
  if (countryFilter) expParams.set("country", countryFilter);
  const expQs = expParams.toString();
  document.getElementById("csv-export-link").href = expQs
    ? `/api/keywords/export.csv?${expQs}`
    : "/api/keywords/export.csv";

  if (!rows.length) {
    tbody.innerHTML = `<tr><td colspan="10" class="empty-cell">No rows yet. Run a batch or load a preset above</td></tr>`;
    return;
  }

  let html = "";
  rows.forEach((r, idx) => {
    const key = rowKeyFor(r, idx);
    if (r.error) {
      html += `<tr><td class="kw-cell">${esc(r.keyword)}</td><td><span class="mono-tag">${esc(String(r.country || "").toUpperCase())}</span></td><td colspan="8" class="card-sub">Error: ${esc(r.error)}</td></tr>`;
      return;
    }
    const isExpanded = state.expandedKey === key;
    const top1 = r.top_apps && r.top_apps[0] ? `${r.top_apps[0].name} (${fmtNum(r.top_apps[0].reviews)})` : "—";
    const oppPct = Math.max(0, Math.min(100, Number(r.opportunity_score || 0))) / 100;
    const isLead = Number(r.opportunity_score || 0) >= 65;
    const delBtn = r.id
      ? `<button type="button" class="btn btn-danger btn-xs btn-del-kw" data-id="${esc(r.id)}">Remove</button>`
      : "";
    html += `
      <tr class="main-row ${isExpanded ? "selected" : ""}" data-key="${esc(key)}" tabindex="0">
        <td class="kw-cell">${esc(r.keyword)}</td>
        <td><span class="mono-tag">${esc(String(r.country || "").toUpperCase())}</span></td>
        <td class="num">${esc(r.demand_score)}</td>
        <td class="num ${scoreColorClass(r.difficulty_score, true)}">${esc(r.difficulty_score)}</td>
        <td class="num">
          <span class="opp-cell">
            <span class="opp-bar"><span class="opp-fill ${isLead ? "lead" : ""}" style="transform: scaleX(${oppPct.toFixed(3)}); display:block;"></span></span>
            <span class="${isLead ? "accent-text" : ""}">${esc(r.opportunity_score)}</span>
          </span>
        </td>
        <td class="num">${r.autocomplete_rank ? `#${esc(r.autocomplete_rank)}` : r.partial_hint_match ? "part" : "—"}</td>
        <td class="num">${fmtNum(r.top5_avg_reviews)}</td>
        <td class="num">${esc(r.title_matches)}/5</td>
        <td class="leader-cell" title="${esc(top1)}">${esc(top1)}</td>
        <td class="num">${delBtn}</td>
      </tr>`;

    if (isExpanded) {
      const appsHtml = (r.top_apps || [])
        .map(
          (a, i) => `
          <div class="mini-app">
            <span class="meta">#${i + 1}</span>
            ${a.icon ? `<img src="${esc(a.icon)}" alt="" loading="lazy" />` : ""}
            <span class="name" title="${esc(a.name)}">${esc(a.name)}</span>
            <span class="meta">${esc(Number(a.rating || 0).toFixed(2))} · ${fmtNum(a.reviews)}</span>
          </div>`
        )
        .join("");
      const hintsHtml = (r.suggestions || [])
        .map((h) => `<button type="button" class="chip btn-queue-hint" data-hint="${esc(h)}" data-country="${esc(r.country)}">+ ${esc(h)}</button>`)
        .join("");
      html += `
        <tr class="detail-row">
          <td colspan="10">
            <div class="detail-grid">
              <div>
                <div class="field-label">Top-10 ranking apps (${esc(String(r.country).toUpperCase())})</div>
                <div class="mini-app-list">${appsHtml || '<span class="card-sub">No app results</span>'}</div>
              </div>
              <div>
                <div class="field-label">Autocomplete hints (click to queue)</div>
                <div class="chip-group">${hintsHtml || '<span class="card-sub">No hints returned</span>'}</div>
                ${r.warning ? `<p class="card-sub mt-sm">${esc(r.warning)}</p>` : ""}
              </div>
            </div>
          </td>
        </tr>`;
    }
  });

  tbody.innerHTML = html;

  const toggleRow = (tr) => {
    const key = tr.dataset.key;
    state.expandedKey = state.expandedKey === key ? null : key;
    renderKeywordTable();
  };

  tbody.querySelectorAll("tr.main-row").forEach((tr) => {
    tr.addEventListener("click", (ev) => {
      if (ev.target.closest(".btn-del-kw")) return;
      toggleRow(tr);
    });
    tr.addEventListener("keydown", (ev) => {
      if (ev.key === "Enter" || ev.key === " ") {
        ev.preventDefault();
        toggleRow(tr);
      }
    });
  });

  tbody.querySelectorAll(".btn-del-kw").forEach((btn) => {
    btn.addEventListener("click", async (ev) => {
      ev.stopPropagation();
      await api(`/api/keywords/history/${btn.dataset.id}`, { method: "DELETE" });
      await loadKeywordHistory();
    });
  });

  tbody.querySelectorAll(".btn-queue-hint").forEach((btn) => {
    btn.addEventListener("click", (ev) => {
      ev.stopPropagation();
      const ta = document.getElementById("kw-input");
      const existing = ta.value.trim();
      ta.value = existing ? `${existing}\n${btn.dataset.hint}` : btn.dataset.hint;
      state.selectedCountries.add(btn.dataset.country || "us");
      renderStorefrontControls();
      document.getElementById("batch-status").textContent = `Queued "${btn.dataset.hint}"`;
    });
  });
}

async function loadKeywordHistory() {
  const country = document.getElementById("history-country-filter").value;
  const q = document.getElementById("history-search").value.trim();
  const params = new URLSearchParams();
  if (state.projectId) params.set("project_id", String(state.projectId));
  if (country) params.set("country", country);
  if (q) params.set("q", q);
  const data = await api(`/api/keywords/history?${params.toString()}`);
  state.historyRows = data.items || [];
  renderKeywordTable();
}

function setupKeywordEvents() {
  document.getElementById("btn-run-batch").addEventListener("click", async () => {
    const raw = document.getElementById("kw-input").value.trim();
    const statusEl = document.getElementById("batch-status");
    const btn = document.getElementById("btn-run-batch");
    if (!raw) {
      statusEl.textContent = "Enter at least one keyword";
      return;
    }
    const keywords = raw.split(/[\n,;]+/).map((s) => s.trim()).filter(Boolean);
    const countries = Array.from(state.selectedCountries);
    btn.disabled = true;
    statusEl.textContent = `Analyzing ${keywords.length} term(s) across ${countries.length} storefront(s)`;
    try {
      const res = await api("/api/keywords/batch", {
        method: "POST",
        body: { project_id: state.projectId, keywords, countries },
      });
      state.latestResults = res.items || [];
      state.showingLatest = true;
      state.expandedKey = null;
      statusEl.textContent = `Saved ${res.saved}/${res.total} snapshots`;
      await loadKeywordHistory();
    } catch (err) {
      statusEl.textContent = `Error: ${err.message}`;
    } finally {
      btn.disabled = false;
    }
  });

  document.getElementById("btn-view-mode").addEventListener("click", () => {
    state.showingLatest = !state.showingLatest;
    renderKeywordTable();
  });

  document.getElementById("history-country-filter").addEventListener("change", () => {
    state.showingLatest = false;
    loadKeywordHistory();
  });
  document.getElementById("history-search").addEventListener("input", () => {
    state.showingLatest = false;
    loadKeywordHistory();
  });
  let clearArmTimer = null;
  const clearBtn = document.getElementById("btn-clear-history");
  const resetClearBtn = () => {
    if (clearArmTimer) {
      clearTimeout(clearArmTimer);
      clearArmTimer = null;
    }
    delete clearBtn.dataset.armed;
    clearBtn.textContent = "Clear";
    clearBtn.classList.remove("btn-danger-confirm");
  };
  clearBtn.addEventListener("click", async () => {
    if (!clearBtn.dataset.armed) {
      clearBtn.dataset.armed = "1";
      clearBtn.textContent = "Confirm clear?";
      clearBtn.classList.add("btn-danger-confirm");
      clearArmTimer = setTimeout(resetClearBtn, 4000);
      return;
    }
    resetClearBtn();
    await api("/api/keywords/clear", { method: "POST", body: { project_id: state.projectId } });
    state.latestResults = [];
    await loadKeywordHistory();
  });

  document.querySelectorAll("#kw-table th[data-sort]").forEach((th) => {
    th.addEventListener("click", () => {
      const k = th.dataset.sort;
      if (state.sortKey === k) {
        state.sortDir = state.sortDir === "desc" ? "asc" : "desc";
      } else {
        state.sortKey = k;
        state.sortDir = k === "keyword" || k === "country" ? "asc" : "desc";
      }
      renderKeywordTable();
    });
  });
}

function setupAutocompleteEvents() {
  document.getElementById("btn-run-ac").addEventListener("click", async () => {
    const seed = document.getElementById("ac-seed").value.trim();
    const country = document.getElementById("ac-country").value;
    const alphabet = document.getElementById("ac-alphabet").checked;
    const status = document.getElementById("ac-status");
    const btn = document.getElementById("btn-run-ac");
    if (!seed) {
      status.textContent = "Enter a seed keyword";
      return;
    }
    btn.disabled = true;
    status.textContent = alphabet ? "Expanding a–z suffixes" : "Fetching hints";
    try {
      const data = await api("/api/autocomplete", {
        method: "POST",
        body: { seed, country, alphabet },
      });
      state.acTerms = data.terms || [];
      document.getElementById("ac-count").textContent = String(state.acTerms.length);
      const wrap = document.getElementById("ac-results");
      if (!state.acTerms.length) {
        wrap.innerHTML = `<p class="card-sub">No suggestions found</p>`;
      } else {
        wrap.innerHTML = state.acTerms
          .map(
            (term) => `
            <label class="hint-item">
              <input type="checkbox" class="ac-check" value="${esc(term)}" checked />
              <span>${esc(term)}</span>
            </label>`
          )
          .join("");
      }
      status.textContent = `${state.acTerms.length} unique hint(s) in ${country.toUpperCase()}`;
    } catch (err) {
      status.textContent = `Error: ${err.message}`;
    } finally {
      btn.disabled = false;
    }
  });

  document.getElementById("btn-ac-select-all").addEventListener("click", () => {
    const checks = Array.from(document.querySelectorAll(".ac-check"));
    const allChecked = checks.every((c) => c.checked);
    checks.forEach((c) => { c.checked = !allChecked; });
  });

  document.getElementById("btn-ac-analyze").addEventListener("click", () => {
    const selected = Array.from(document.querySelectorAll(".ac-check:checked")).map((c) => c.value);
    if (!selected.length) return;
    const country = document.getElementById("ac-country").value;
    document.getElementById("kw-input").value = selected.join("\n");
    state.selectedCountries = new Set([country]);
    renderStorefrontControls();
    document.querySelector('.nav-item[data-tab="keywords"]').click();
    document.getElementById("btn-run-batch").click();
  });
}

function updateMeter(idPrefix, len, limit) {
  const cnt = document.getElementById(`cnt-${idPrefix}`);
  const bar = document.getElementById(`bar-${idPrefix}`);
  cnt.textContent = `${len} / ${limit}`;
  cnt.classList.toggle("over", len > limit);
  const ratio = Math.min(1, len / limit);
  bar.style.transform = `scaleX(${ratio.toFixed(3)})`;
  bar.classList.toggle("over", len > limit);
  bar.classList.toggle("warn", len <= limit && ratio >= 0.9);
}

function renderListingLocaleOptions() {
  const sel = document.getElementById("opt-locale");
  const filtered = state.listings.filter((l) => l.platform === state.optPlatform);
  if (!filtered.length) {
    sel.innerHTML = `<option value="en-US">en-US</option>`;
    return;
  }
  if (!filtered.some((l) => l.locale === state.optLocale)) {
    state.optLocale = filtered[0].locale;
  }
  sel.innerHTML = filtered
    .map((l) => `<option value="${esc(l.locale)}">${esc(l.locale)}</option>`)
    .join("");
  sel.value = state.optLocale;
}

function loadActiveListingIntoForm() {
  const item = state.listings.find(
    (l) => l.platform === state.optPlatform && l.locale === state.optLocale
  );
  const isPlay = state.optPlatform === "google_play";
  document.getElementById("gp-fields").classList.toggle("hidden", !isPlay);
  document.getElementById("ios-fields").classList.toggle("hidden", isPlay);
  document.getElementById("snippet-divider").classList.toggle("hidden", !isPlay);
  document.getElementById("opt-fold-text").classList.toggle("hidden", !isPlay);
  document.getElementById("snippet-caption").textContent = isPlay
    ? "First 167 characters before Read more"
    : "App Store title + subtitle preview";

  document.getElementById("opt-title").value = item?.title || "";
  document.getElementById("opt-short").value = item?.short_desc || "";
  document.getElementById("opt-full").value = item?.full_desc || "";
  document.getElementById("opt-notes").value = item?.release_notes || "";
  document.getElementById("opt-subtitle").value = item?.subtitle || "";
  document.getElementById("opt-ios-kw").value = item?.keywords || "";
  document.getElementById("opt-targets").value = item?.target_keywords || "";
  runLiveAnalyze();
}

let analyzeTimer = null;
function scheduleAnalyze() {
  const title = document.getElementById("opt-title").value;
  updateMeter("title", title.length, 30);
  if (state.optPlatform === "google_play") {
    updateMeter("short", document.getElementById("opt-short").value.length, 80);
    updateMeter("full", document.getElementById("opt-full").value.length, 4000);
    updateMeter("notes", document.getElementById("opt-notes").value.length, 500);
  } else {
    updateMeter("subtitle", document.getElementById("opt-subtitle").value.length, 30);
    updateMeter("ios-kw", document.getElementById("opt-ios-kw").value.length, 100);
  }
  clearTimeout(analyzeTimer);
  analyzeTimer = setTimeout(runLiveAnalyze, 180);
}

async function runLiveAnalyze() {
  const payload = {
    platform: state.optPlatform,
    title: document.getElementById("opt-title").value,
    short_desc: document.getElementById("opt-short").value,
    full_desc: document.getElementById("opt-full").value,
    release_notes: document.getElementById("opt-notes").value,
    subtitle: document.getElementById("opt-subtitle").value,
    keywords: document.getElementById("opt-ios-kw").value,
    target_keywords: document.getElementById("opt-targets").value,
  };
  updateMeter("title", payload.title.length, 30);
  updateMeter("short", payload.short_desc.length, 80);
  updateMeter("full", payload.full_desc.length, 4000);
  updateMeter("notes", payload.release_notes.length, 500);
  updateMeter("subtitle", payload.subtitle.length, 30);
  updateMeter("ios-kw", payload.keywords.length, 100);

  document.getElementById("snippet-title").textContent = payload.title || "—";
  document.getElementById("snippet-short").textContent =
    state.optPlatform === "google_play" ? (payload.short_desc || "—") : (payload.subtitle || "—");

  try {
    const r = await api("/api/listings/analyze", { method: "POST", body: payload });
    document.getElementById("opt-score").textContent = `${r.score} / 100`;
    const warns = [];
    if (state.optPlatform === "google_play") {
      document.getElementById("opt-fold-text").textContent = r.above_fold_167 || "—";
      if (r.wasted_overlap?.length) {
        warns.push(`Repeated in title and short description: ${r.wasted_overlap.join(", ")}`);
      }
      for (const w of r.stuffing_warnings || []) warns.push(w);
      document.getElementById("opt-kw-report").innerHTML =
        `<div class="field-label">Target keyword coverage (${r.word_count} words)</div>` +
        (r.keyword_stats || [])
          .map(
            (k) => `
            <div class="kw-stat-row">
              <span>${esc(k.keyword)}</span>
              <span class="kw-stat-meta">T${k.in_title} · S${k.in_short} · F${k.in_fold_167} · ${k.in_full}x (${k.density_pct}%)</span>
            </div>`
          )
          .join("");
    } else {
      if (r.duplicate_tokens?.length) {
        warns.push(`Duplicate indexed words: ${r.duplicate_tokens.join(", ")}`);
      }
      if (r.spaces_after_comma) {
        warns.push("Remove spaces after commas in the keywords field");
      }
      document.getElementById("opt-kw-report").innerHTML =
        `<div class="field-label">Target coverage (${r.keyword_count} terms)</div>` +
        (r.target_coverage || [])
          .map(
            (k) => `
            <div class="kw-stat-row">
              <span>${esc(k.keyword)}</span>
              <span class="mono-tag ${k.covered ? "good" : "over"}">${k.covered ? "Indexed" : "Missing"}</span>
            </div>`
          )
          .join("");
    }
    document.getElementById("opt-warnings").innerHTML = warns.length
      ? warns.map((w) => `<div class="warn-row">${esc(w)}</div>`).join("")
      : `<div class="ok-note">No limit or duplication issues found</div>`;
  } catch (err) {
    document.getElementById("opt-status").textContent = `Analyze error: ${err.message}`;
  }
}

async function loadListings() {
  const qs = state.projectId ? `?project_id=${encodeURIComponent(state.projectId)}` : "";
  const data = await api(`/api/listings${qs}`);
  state.listings = data.items || [];
  renderListingLocaleOptions();
  loadActiveListingIntoForm();
  const mdLink = document.querySelector('a[href^="/api/listings/export.md"]');
  if (mdLink) {
    mdLink.href = state.projectId
      ? `/api/listings/export.md?project_id=${encodeURIComponent(state.projectId)}`
      : "/api/listings/export.md";
  }
}

function setupOptimizerEvents() {
  document.querySelectorAll("#opt-platform-switch .seg").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll("#opt-platform-switch .seg").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      state.optPlatform = btn.dataset.platform;
      renderListingLocaleOptions();
      loadActiveListingIntoForm();
    });
  });

  document.getElementById("opt-locale").addEventListener("change", (ev) => {
    state.optLocale = ev.target.value;
    loadActiveListingIntoForm();
  });

  const newLocBtn = document.getElementById("btn-new-locale");
  const locWrap = document.getElementById("new-locale-wrap");
  const locInput = document.getElementById("new-locale-input");
  const locAddBtn = document.getElementById("btn-add-locale");
  const locCancelBtn = document.getElementById("btn-cancel-locale");
  const closeLocForm = () => {
    locWrap.classList.add("hidden");
    newLocBtn.classList.remove("hidden");
    locInput.value = "";
  };
  const submitLoc = async () => {
    const loc = locInput.value.trim();
    if (!loc) {
      locInput.focus();
      return;
    }
    locAddBtn.disabled = true;
    try {
      await api("/api/listings", {
        method: "POST",
        body: { project_id: state.projectId, platform: state.optPlatform, locale: loc },
      });
      state.optLocale = loc;
      closeLocForm();
      await loadListings();
    } finally {
      locAddBtn.disabled = false;
    }
  };
  newLocBtn.addEventListener("click", () => {
    newLocBtn.classList.add("hidden");
    locWrap.classList.remove("hidden");
    locInput.focus();
  });
  locCancelBtn.addEventListener("click", closeLocForm);
  locAddBtn.addEventListener("click", submitLoc);
  locInput.addEventListener("keydown", (ev) => {
    if (ev.key === "Enter") submitLoc();
    if (ev.key === "Escape") closeLocForm();
  });

  ["opt-title", "opt-short", "opt-full", "opt-notes", "opt-subtitle", "opt-ios-kw", "opt-targets"].forEach((id) => {
    document.getElementById(id).addEventListener("input", scheduleAnalyze);
  });

  document.getElementById("btn-opt-save").addEventListener("click", async () => {
    const payload = {
      project_id: state.projectId,
      platform: state.optPlatform,
      locale: state.optLocale,
      title: document.getElementById("opt-title").value,
      short_desc: document.getElementById("opt-short").value,
      full_desc: document.getElementById("opt-full").value,
      release_notes: document.getElementById("opt-notes").value,
      subtitle: document.getElementById("opt-subtitle").value,
      keywords: document.getElementById("opt-ios-kw").value,
      target_keywords: document.getElementById("opt-targets").value,
    };
    await api("/api/listings", { method: "POST", body: payload });
    const qs = state.projectId ? `?project_id=${encodeURIComponent(state.projectId)}` : "";
    const data = await api(`/api/listings${qs}`);
    state.listings = data.items || [];
    document.getElementById("opt-status").textContent = `Saved ${state.optLocale} draft`;
  });

  document.getElementById("btn-opt-copy").addEventListener("click", async () => {
    const isPlay = state.optPlatform === "google_play";
    const text = isPlay
      ? [
          `TITLE: ${document.getElementById("opt-title").value}`,
          `SHORT: ${document.getElementById("opt-short").value}`,
          `\nFULL:\n${document.getElementById("opt-full").value}`,
          `\nRELEASE NOTES:\n${document.getElementById("opt-notes").value}`,
        ].join("\n")
      : [
          `TITLE: ${document.getElementById("opt-title").value}`,
          `SUBTITLE: ${document.getElementById("opt-subtitle").value}`,
          `KEYWORDS: ${document.getElementById("opt-ios-kw").value}`,
        ].join("\n");
    await navigator.clipboard.writeText(text);
    document.getElementById("opt-status").textContent = "Copied to clipboard";
  });
}

function renderRivals(items, titleKeywords) {
  state.rivals = items || [];
  document.getElementById("rival-keywords").innerHTML = (titleKeywords || [])
    .map((k) => `<span class="mono-tag">${esc(k.word)} ${esc(k.count)}</span>`)
    .join("") || `<span class="card-sub">Refresh rivals to extract title terms</span>`;

  const grid = document.getElementById("rivals-grid");
  if (!state.rivals.length) {
    grid.innerHTML = `<div class="card"><p class="card-sub">No rivals tracked yet. Search the App Store above to track competitors</p></div>`;
    return;
  }
  grid.innerHTML = state.rivals
    .map(
      (r) => `
      <div class="rival-card">
        <div class="rival-head">
          ${r.icon ? `<img class="rival-icon" src="${esc(r.icon)}" alt="" loading="lazy" />` : `<div class="rival-icon"></div>`}
          <div class="rival-meta">
            <div class="rival-name" title="${esc(r.name)}">${esc(r.name)}</div>
            <div class="rival-seller" title="${esc(r.seller || "—")}">${esc(r.seller || "—")}</div>
          </div>
        </div>
        <div class="rival-metrics">
          <span class="mono-tag">${esc(String(r.country || "us").toUpperCase())}</span>
          <span class="mono-tag">${starIconSvg()} ${esc(Number(r.rating || 0).toFixed(2))}</span>
          <span class="mono-tag">${fmtNum(r.reviews)} rev</span>
          ${r.price ? `<span class="mono-tag">${esc(r.price)}</span>` : ""}
          ${r.version ? `<span class="mono-tag">v${esc(r.version)}</span>` : ""}
        </div>
        <div class="rival-foot">
          ${r.url ? `<a class="btn btn-secondary btn-xs" href="${esc(r.url)}" target="_blank" rel="noopener">Store page</a>` : `<span></span>`}
          <button type="button" class="btn btn-danger btn-xs btn-del-rival" data-id="${esc(r.id)}">Remove</button>
        </div>
      </div>`
    )
    .join("");

  grid.querySelectorAll(".btn-del-rival").forEach((btn) => {
    btn.addEventListener("click", async () => {
      await api(`/api/rivals/${btn.dataset.id}`, { method: "DELETE" });
      await loadRivals();
    });
  });
}

async function loadRivals() {
  const qs = state.projectId ? `?project_id=${encodeURIComponent(state.projectId)}` : "";
  const data = await api(`/api/rivals${qs}`);
  renderRivals(data.items, data.title_keywords);
  const needsRefresh = (data.items || []).some((r) => !r.icon && Number(r.reviews || 0) === 0);
  if (needsRefresh && !state.rivalsAutoRefreshed) {
    state.rivalsAutoRefreshed = true;
    const status = document.getElementById("rival-status");
    status.textContent = "Loading competitor metadata";
    try {
      const ref = await api("/api/rivals/refresh", { method: "POST", body: { project_id: state.projectId } });
      renderRivals(ref.items, ref.title_keywords);
      status.textContent = `Loaded ${ref.refreshed} rival(s)`;
    } catch (err) {
      status.textContent = `Auto-refresh error: ${err.message}`;
    }
  }
}

function setupRivalEvents() {
  document.getElementById("btn-rival-search").addEventListener("click", async () => {
    const term = document.getElementById("rival-search-term").value.trim();
    const country = document.getElementById("rival-country").value;
    const status = document.getElementById("rival-status");
    if (!term) return;
    status.textContent = "Searching App Store";
    try {
      const data = await api("/api/rivals/search", { method: "POST", body: { term, country } });
      const items = data.items || [];
      status.textContent = `${items.length} result(s)`;
      const wrap = document.getElementById("rival-search-results");
      wrap.innerHTML = items
        .map(
          (a) => `
          <div class="mini-app">
            ${a.icon ? `<img src="${esc(a.icon)}" alt="" loading="lazy" />` : ""}
            <span class="name" title="${esc(a.name)}">${esc(a.name)}</span>
            <span class="meta">${fmtNum(a.reviews)}</span>
            <button type="button" class="btn btn-primary btn-xs btn-add-rival" data-id="${esc(a.trackId)}" data-country="${esc(country)}" data-name="${esc(a.name)}">Track</button>
          </div>`
        )
        .join("");
      wrap.querySelectorAll(".btn-add-rival").forEach((btn) => {
        btn.addEventListener("click", async () => {
          btn.disabled = true;
          await api("/api/rivals", {
            method: "POST",
            body: {
              project_id: state.projectId,
              track_id: Number(btn.dataset.id),
              country: btn.dataset.country,
              name: btn.dataset.name,
            },
          });
          await loadRivals();
          btn.textContent = "Added";
        });
      });
    } catch (err) {
      status.textContent = `Error: ${err.message}`;
    }
  });

  document.getElementById("btn-rivals-refresh").addEventListener("click", async () => {
    const btn = document.getElementById("btn-rivals-refresh");
    const status = document.getElementById("rival-status");
    btn.disabled = true;
    status.textContent = "Refreshing tracked competitors";
    try {
      const data = await api("/api/rivals/refresh", { method: "POST", body: { project_id: state.projectId } });
      renderRivals(data.items, data.title_keywords);
      status.textContent = `Refreshed ${data.refreshed} rival(s)${data.errors?.length ? ` (${data.errors.length} error)` : ""}`;
    } catch (err) {
      status.textContent = `Error: ${err.message}`;
    } finally {
      btn.disabled = false;
    }
  });
}

function renderGplayStatus(gp) {
  const pill = document.getElementById("gplay-status-pill");
  if (gp.ready) {
    pill.textContent = "Ready";
    pill.className = "mono-tag good";
  } else if (!gp.libs_installed) {
    pill.textContent = "Optional libs missing";
    pill.className = "mono-tag warn";
  } else {
    pill.textContent = "Key JSON missing";
    pill.className = "mono-tag";
  }
}

async function loadSettings() {
  const data = await api("/api/settings");
  document.getElementById("gp-package").value = data.settings.gplay_package || "";
  document.getElementById("gp-sa-path").value = data.settings.gplay_sa_path || "";
  renderGplayStatus(data.gplay);
}

function setupGplayEvents() {
  document.getElementById("btn-gp-save").addEventListener("click", async () => {
    const data = await api("/api/settings", {
      method: "POST",
      body: {
        gplay_package: document.getElementById("gp-package").value.trim(),
        gplay_sa_path: document.getElementById("gp-sa-path").value.trim(),
      },
    });
    renderGplayStatus(data.gplay);
    document.getElementById("gp-msg").textContent = "Settings saved locally";
  });

  document.getElementById("btn-gp-pull").addEventListener("click", async () => {
    const msg = document.getElementById("gp-msg");
    msg.textContent = "Pulling listings from Google Play";
    try {
      const res = await api("/api/gplay/pull", { method: "POST", body: {} });
      msg.textContent = `Pulled ${(res.listings || []).length} locale(s)`;
      await loadListings();
    } catch (err) {
      msg.textContent = err.message;
    }
  });

  document.getElementById("btn-gp-push").addEventListener("click", async () => {
    const msg = document.getElementById("gp-msg");
    if (state.optPlatform !== "google_play") {
      msg.textContent = "Switch Listing optimizer to Google Play before pushing";
      return;
    }
    msg.textContent = `Pushing ${state.optLocale} to Google Play`;
    try {
      await api("/api/gplay/push", {
        method: "POST",
        body: {
          locale: state.optLocale,
          title: document.getElementById("opt-title").value,
          short_desc: document.getElementById("opt-short").value,
          full_desc: document.getElementById("opt-full").value,
        },
      });
      msg.textContent = `Pushed ${state.optLocale}`;
    } catch (err) {
      msg.textContent = err.message;
    }
  });

  document.getElementById("btn-gp-reviews").addEventListener("click", async () => {
    const msg = document.getElementById("gp-msg");
    msg.textContent = "Fetching recent reviews";
    try {
      const res = await api("/api/gplay/reviews", { method: "POST", body: {} });
      const reviews = res.reviews || [];
      msg.textContent = `Loaded ${reviews.length} review(s)`;
      document.getElementById("gp-reviews-list").innerHTML = reviews.length
        ? reviews
            .map(
              (r) => `
              <div class="review-item">
                <div class="row gap-sm wrap">
                  <span>${esc(r.author)}</span>
                  <span class="mono-tag">${starIconSvg()} ${esc(r.rating || "?")}</span>
                  <span class="mono-tag">${esc(r.language)} · v${esc(r.appVersion)}</span>
                </div>
                <p class="review-body">${esc(r.text)}</p>
              </div>`
            )
            .join("")
        : `<p class="card-sub">No reviews returned</p>`;
    } catch (err) {
      msg.textContent = err.message;
    }
  });
}

function renderProjectSwitcher() {
  const sel = document.getElementById("project-select");
  if (!sel) return;
  sel.innerHTML = state.projects
    .map((p) => `<option value="${esc(p.id)}">${esc(p.name)}</option>`)
    .join("");
  if (state.projectId) {
    sel.value = String(state.projectId);
  }
}

async function switchProject(nextId) {
  state.projectId = Number(nextId);
  state.latestResults = [];
  state.showingLatest = false;
  state.expandedKey = null;
  state.rivalsAutoRefreshed = false;
  localStorage.setItem("termvane-project", String(state.projectId));
  renderProjectSwitcher();
  await Promise.all([loadKeywordHistory(), loadListings(), loadRivals()]);
}

function setupProjectSwitcher() {
  const sel = document.getElementById("project-select");
  const addBtn = document.getElementById("btn-new-project");
  const form = document.getElementById("new-project-form");
  const nameInput = document.getElementById("new-project-name");
  const pkgInput = document.getElementById("new-project-pkg");
  const createBtn = document.getElementById("btn-create-project");
  const cancelBtn = document.getElementById("btn-cancel-project");
  const errEl = document.getElementById("new-project-err");

  if (sel) {
    sel.addEventListener("change", (ev) => {
      switchProject(ev.target.value);
    });
  }

  const closeForm = () => {
    if (!form) return;
    form.classList.add("hidden");
    nameInput.value = "";
    pkgInput.value = "";
    errEl.textContent = "";
    errEl.classList.add("hidden");
  };

  const submitForm = async () => {
    const name = nameInput.value.trim();
    if (!name) {
      errEl.textContent = "App name is required";
      errEl.classList.remove("hidden");
      nameInput.focus();
      return;
    }
    createBtn.disabled = true;
    errEl.classList.add("hidden");
    try {
      const res = await api("/api/projects", {
        method: "POST",
        body: { name, package_name: pkgInput.value.trim() },
      });
      state.projects = res.items || state.projects;
      closeForm();
      if (res.item && res.item.id) {
        await switchProject(res.item.id);
      }
    } catch (err) {
      errEl.textContent = err.message;
      errEl.classList.remove("hidden");
    } finally {
      createBtn.disabled = false;
    }
  };

  if (addBtn && form) {
    addBtn.addEventListener("click", () => {
      const isHidden = form.classList.contains("hidden");
      if (isHidden) {
        form.classList.remove("hidden");
        nameInput.focus();
      } else {
        closeForm();
      }
    });
    cancelBtn.addEventListener("click", closeForm);
    createBtn.addEventListener("click", submitForm);
    [nameInput, pkgInput].forEach((inp) => {
      inp.addEventListener("keydown", (ev) => {
        if (ev.key === "Enter") submitForm();
        if (ev.key === "Escape") closeForm();
      });
    });
  }
}

async function init() {
  setupThemeAndTabs();
  state.meta = await api("/api/meta");
  state.projects = state.meta.projects || [];
  const savedPid = Number(localStorage.getItem("termvane-project") || 0);
  const found = state.projects.find((p) => Number(p.id) === savedPid);
  state.projectId = found ? Number(found.id) : state.projects[0]?.id ?? 1;
  renderProjectSwitcher();
  setupProjectSwitcher();
  document.getElementById("meta-badge").textContent = `v${state.meta.version}`;
  renderStorefrontControls();
  setupKeywordEvents();
  setupAutocompleteEvents();
  setupOptimizerEvents();
  setupRivalEvents();
  setupGplayEvents();
  await Promise.all([loadKeywordHistory(), loadListings(), loadRivals(), loadSettings()]);
}

init().catch((err) => {
  console.error(err);
  document.getElementById("batch-status").textContent = `Init error: ${err.message}`;
});
