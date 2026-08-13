document.addEventListener("DOMContentLoaded", () => {
  const $ = (id) => document.getElementById(id);
  const money = (n) => "$" + (n || 0).toFixed(6);
  const pct = (n) => ((n || 0) * 100).toFixed(0) + "%";

  // ── Theme ─────────────────────────────────────────────────────────────────
  const root = document.documentElement;
  const themeToggle = $("themeToggle");

  function setTheme(theme) {
    root.setAttribute("data-theme", theme);
    localStorage.setItem("larc_theme", theme);
    themeToggle.textContent = theme === "dark" ? "🌙" : "☀️";
  }

  setTheme(localStorage.getItem("larc_theme") || "dark");
  themeToggle.addEventListener("click", () => {
    setTheme(root.getAttribute("data-theme") === "dark" ? "light" : "dark");
  });

  // ── Section Navigation ────────────────────────────────────────────────────
  const SECTION_META = {
    home: { title: "Prompt Engineering Workspace", sub: "Optimize prompts with LARC Meta-Agent routing" },
    analytics: { title: "Analytics & Baseline", sub: "Session cost performance and baseline comparison" },
    routing: { title: "Routing Configuration", sub: "Live routing parameters and model tier overview" },
    reports: { title: "Export Session Report", sub: "Preview and download your PDF performance report" },
  };

  function switchSection(section) {
    document.querySelectorAll(".sidebar-nav .nav-link").forEach(l => l.classList.remove("active"));
    document.querySelectorAll(".section-pane").forEach(p => p.classList.remove("active"));
    document.querySelector(`[data-section="${section}"]`)?.classList.add("active");
    $(`section-${section}`)?.classList.add("active");
    const meta = SECTION_META[section] || {};
    $("sectionTitle").textContent = meta.title || "";
    $("sectionSubtitle").textContent = meta.sub || "";
    // Side-effect: load live data when entering a section
    if (section === "analytics") fetchStats();
    if (section === "routing") { fetchStats(); loadConfig(); }
    if (section === "reports") refreshReportPreview();
  }

  document.querySelectorAll(".sidebar-nav .nav-link").forEach(link => {
    link.addEventListener("click", (e) => {
      e.preventDefault();
      switchSection(link.dataset.section);
    });
  });

  // ── History ────────────────────────────────────────────────────────────────
  let history = JSON.parse(localStorage.getItem("larc_history") || "[]");

  function saveHistory() {
    localStorage.setItem("larc_history", JSON.stringify(history));
    renderHistory();
  }

  function escapeHtml(str) {
    return String(str)
      .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
  }

  function renderHistory() {
    const container = $("historyList");
    if (history.length === 0) {
      container.innerHTML = '<div class="history-empty">No optimizations yet</div>';
      return;
    }
    container.innerHTML = history.map((item, idx) => `
      <div class="history-item" onclick="window.loadHistoryItem(${idx})">
        <div class="history-prompt">${escapeHtml(item.prompt)}</div>
        <div class="history-meta">
          <span class="history-tier">${item.tier}</span>
          <span>${item.savings}</span>
        </div>
      </div>
    `).join("");
  }

  window.loadHistoryItem = function (idx) {
    const item = history[idx];
    if (!item) return;
    switchSection("home");
    $("inputPrompt").value = item.prompt;
    updateInputCount();
    $("outputPrompt").value = item.optimised_prompt;
    renderMetrics(item.pipeline, item.baseline, item.comparison, item.rounds, item.passed);
    $("blockedCard").classList.add("hidden");
    $("resultContainer").classList.remove("hidden");
  };

  // ── Input ──────────────────────────────────────────────────────────────────
  function updateInputCount() {
    const text = $("inputPrompt").value.trim();
    const words = text ? text.split(/\s+/).length : 0;
    $("inputCount").textContent = `${words} words | ${text.length} chars`;
  }

  $("inputPrompt").addEventListener("input", updateInputCount);

  document.querySelectorAll(".chip-btn").forEach(btn => {
    btn.addEventListener("click", () => {
      $("inputPrompt").value = btn.dataset.prompt;
      updateInputCount();
      $("inputPrompt").focus();
    });
  });

  $("newChatBtn").addEventListener("click", () => {
    $("inputPrompt").value = "";
    $("resultContainer").classList.add("hidden");
    $("blockedCard").classList.add("hidden");
    $("statusBanner").classList.add("hidden");
    updateInputCount();
    switchSection("home");
    $("inputPrompt").focus();
  });

  $("clearHistoryBtn").addEventListener("click", () => {
    if (confirm("Clear all optimization history?")) { history = []; saveHistory(); }
  });

  const useCacheToggle = $("useCacheToggle");
  const useCachePref = localStorage.getItem("larc_use_cache");
  if (useCachePref !== null) useCacheToggle.checked = useCachePref === "true";
  useCacheToggle.addEventListener("change", () => {
    localStorage.setItem("larc_use_cache", useCacheToggle.checked);
  });

  // ── Metrics Renderer ───────────────────────────────────────────────────────
  function renderMetrics(p, b, c, rounds, passed) {
    const roundCount = (rounds || []).length;
    $("roundsStatus").innerHTML = `
      <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><polyline points="20 6 9 17 4 12"></polyline></svg>
      Optimised Prompt (${roundCount} round${roundCount === 1 ? "" : "s"}, ${passed ? "passed review" : "best effort"})
    `;

    if (!p) {
      $("metricsTableBody").innerHTML = `<tr><td colspan="2" style="text-align:center;padding:20px;color:var(--text-muted)">Pipeline details unavailable</td></tr>`;
      return;
    }

    const costSavedStr = (c && b) ? `${money(c.cost_saved)} (${c.cost_saved_pct.toFixed(1)}%)` : "N/A";
    const baselineCostStr = b ? money(b.cost) : "N/A";
    const tierBadgeClass = p.tier === "small" ? "badge-good" : p.tier === "medium" ? "badge-warn" : "badge-danger";

    $("metricsTableBody").innerHTML = `
      <tr>
        <td>Tier Used</td>
        <td><span class="badge ${tierBadgeClass}">${p.tier}</span></td>
      </tr>
      <tr>
        <td>Cache Status</td>
        <td><span class="badge ${p.cache_hit ? 'badge-good' : 'badge-muted'}">${p.cache_hit ? "HIT (FREE)" : "MISS"}</span></td>
      </tr>
      <tr>
        <td>Total Latency</td>
        <td>${p.latency ? p.latency.toFixed(2) + "s" : "N/A"}</td>
      </tr>
      <tr>
        <td>Request LARC Cost</td>
        <td>${money(p.cost)}</td>
      </tr>
      <tr>
        <td>Request Baseline Cost</td>
        <td>${baselineCostStr}</td>
      </tr>
      <tr>
        <td>Request Cost Saved</td>
        <td class="text-good">${costSavedStr}</td>
      </tr>
      <tr>
        <td>LARC Output Tokens</td>
        <td>${p.out_tokens || 0} tokens</td>
      </tr>
      <tr>
        <td>Baseline Output Tokens</td>
        <td>${b ? (b.out_tokens || 200) + " tokens" : "200 tokens"}</td>
      </tr>
    `;

    $("metricsFoot").innerHTML = `
      <span>${p.price_note}</span>
      <span>Budget: ${p.calls_left}/${p.max_calls} calls · ${money(p.cost_left)} remaining</span>
    `;
  }

  // ── Optimize ───────────────────────────────────────────────────────────────
  async function optimize() {
    const prompt = $("inputPrompt").value.trim();
    if (!prompt) return;

    $("optimizeBtn").disabled = true;
    $("resultContainer").classList.add("hidden");
    $("blockedCard").classList.add("hidden");
    $("statusBanner").classList.remove("hidden");
    $("statusText").textContent = "Optimizing prompt using Meta-Agent rewriter & tester loop...";

    try {
      const res = await fetch("/api/optimise", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ prompt, use_cache: useCacheToggle.checked }),
      });

      if (!res.ok) throw new Error("HTTP " + res.status);
      const data = await res.json();
      $("statusBanner").classList.add("hidden");

      if (data.blocked) {
        const g = data.guard;
        $("blockedWhy").textContent =
          `Similarity: ${g.nearest_similarity.toFixed(2)} | Category: ${g.nearest_category}\nMatch: ${g.nearest_text}`;
        $("blockedCard").classList.remove("hidden");
        return;
      }

      if (!data.optimised_prompt) {
        $("blockedWhy").textContent = data.pipeline_error || "No optimized prompt returned.";
        $("blockedCard").classList.remove("hidden");
        return;
      }

      $("outputPrompt").value = data.optimised_prompt;
      renderMetrics(data.pipeline, data.baseline, data.comparison, data.rounds, data.passed);
      $("resultContainer").classList.remove("hidden");

      const savingsLabel = data.comparison ? `${data.comparison.cost_saved_pct.toFixed(0)}% saved` : "Optimized";
      history.unshift({
        prompt,
        optimised_prompt: data.optimised_prompt,
        tier: data.pipeline?.tier || "unknown",
        savings: savingsLabel,
        pipeline: data.pipeline,
        baseline: data.baseline,
        comparison: data.comparison,
        rounds: data.rounds,
        passed: data.passed,
      });
      if (history.length > 30) history.pop();
      saveHistory();
      fetchStats();

    } catch (e) {
      alert("Optimization failed: " + e.message);
    } finally {
      $("optimizeBtn").disabled = false;
      $("statusBanner").classList.add("hidden");
    }
  }

  $("optimizeBtn").addEventListener("click", optimize);
  $("inputPrompt").addEventListener("keydown", (e) => {
    if ((e.ctrlKey || e.metaKey) && e.key === "Enter") { e.preventDefault(); optimize(); }
  });

  $("copyBtn").addEventListener("click", async () => {
    await navigator.clipboard.writeText($("outputPrompt").value);
    $("copyBtn").classList.add("copied");
    $("copyBtn").innerHTML = `<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polyline points="20 6 9 17 4 12"/></svg> Copied!`;
    setTimeout(() => {
      $("copyBtn").classList.remove("copied");
      $("copyBtn").innerHTML = `<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="9" y="9" width="13" height="13" rx="2"/><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"/></svg> Copy Prompt`;
    }, 2000);
  });

  // ── Stats (shared across sections) ─────────────────────────────────────────
  async function fetchStats() {
    try {
      const res = await fetch("/api/stats");
      if (!res.ok) return;
      const s = await res.json();

      const baseline = s.total_baseline_cost || 0;
      const actual = s.total_cost || 0;
      const saved = Math.max(0, baseline - actual);
      const savedPct = baseline > 0 ? (saved / baseline) * 100 : 0;

      // Top bar pill
      $("navTotalSaved").textContent = money(saved);
      $("navSavedPct").textContent = `${savedPct.toFixed(1)}%`;

      // Analytics section — cost
      $("analyticsActualCost").textContent = money(actual);
      $("analyticsBaselineCost").textContent = money(baseline);
      $("analyticsSavedCost").textContent = money(saved);
      $("analyticsSavedPct").textContent = `${savedPct.toFixed(1)}%`;

      // Analytics section — cache & requests
      $("analyticsRequests").textContent = s.requests || 0;
      $("analyticsCacheRate").textContent = pct(s.answer_cache_hit_rate);
      $("analyticsRewriteCache").textContent = pct(s.rewrite_cache_hit_rate);
      $("analyticsQuality").textContent = pct(s.mean_quality);

      // Routing section — tier share
      const share = s.tier_share || {};
      const pSmall = (share.small || 0) * 100;
      const pMedium = (share.medium || 0) * 100;
      const pLarge = (share.large || 0) * 100;

      $("analyticsTierSmall").style.width = `${pSmall}%`;
      $("analyticsTierMedium").style.width = `${pMedium}%`;
      $("analyticsTierLarge").style.width = `${pLarge}%`;
      $("lblSmallPct").textContent = `${pSmall.toFixed(0)}%`;
      $("lblMediumPct").textContent = `${pMedium.toFixed(0)}%`;
      $("lblLargePct").textContent = `${pLarge.toFixed(0)}%`;

      let mainTierStr = "No runs yet";
      if (pSmall > 0 || pMedium > 0 || pLarge > 0) {
        const maxVal = Math.max(pSmall, pMedium, pLarge);
        const label = maxVal === pSmall ? "Small" : maxVal === pMedium ? "Medium" : "Large";
        mainTierStr = `${label} (${maxVal.toFixed(0)}%)`;
      }
      $("analyticsTierMain").textContent = mainTierStr;

    } catch (e) { }
  }

  // ── Baseline Probe (Analytics section) ────────────────────────────────────
  $("baselineTestBtn").addEventListener("click", async () => {
    const prompt = $("baselinePrompt").value.trim();
    if (!prompt) return;

    const btn = $("baselineTestBtn");
    btn.disabled = true;
    btn.textContent = "Running...";
    $("baselineResultBox").classList.add("hidden");

    try {
      const res = await fetch("/api/baseline-test", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ prompt }),
      });
      const data = await res.json();
      if (data.error) {
        alert("Baseline test error: " + data.error);
        return;
      }
      $("blCost").textContent = money(data.cost);
      $("blLatency").textContent = (data.latency || 0).toFixed(2) + "s";
      $("blQuality").textContent = ((data.quality || 0) * 100).toFixed(0) + "%";
      $("blInTok").textContent = data.in_tokens || "—";
      $("blOutTok").textContent = data.out_tokens || "—";
      $("blTier").textContent = data.tier || "large";
      $("baselineResultBox").classList.remove("hidden");
    } catch (e) {
      alert("Network error: " + e.message);
    } finally {
      btn.disabled = false;
      btn.innerHTML = `<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><path d="M22 11.08V12a10 10 0 1 1-5.93-9.14"></path><polyline points="22 4 12 14.01 9 11.01"></polyline></svg> Run Baseline Test`;
    }
  });

  // ── Routing Config Sliders ─────────────────────────────────────────────────
  const sliders = [
    { sliderId: "sliderQualityFloor", valId: "valQualityFloor", key: "quality_floor" },
    { sliderId: "sliderRouterDelta", valId: "valRouterDelta", key: "router_delta" },
    { sliderId: "sliderVerifyThreshold", valId: "valVerifyThreshold", key: "verify_threshold" },
    { sliderId: "sliderCacheThreshold", valId: "valCacheThreshold", key: "semantic_cache_threshold" },
  ];

  sliders.forEach(({ sliderId, valId }) => {
    const el = $(sliderId);
    const vEl = $(valId);
    el?.addEventListener("input", () => {
      vEl.textContent = Math.round(parseFloat(el.value) * 100) + "%";
    });
  });

  async function loadConfig() {
    try {
      const res = await fetch("/api/config");
      if (!res.ok) return;
      const cfg = await res.json();
      sliders.forEach(({ sliderId, valId, key }) => {
        const el = $(sliderId);
        const vEl = $(valId);
        if (el && cfg[key] != null) {
          el.value = cfg[key];
          vEl.textContent = Math.round(cfg[key] * 100) + "%";
        }
      });
    } catch (e) { }
  }

  $("saveConfigBtn")?.addEventListener("click", async () => {
    const payload = {};
    sliders.forEach(({ sliderId, key }) => {
      const el = $(sliderId);
      if (el) payload[key] = parseFloat(el.value);
    });

    const btn = $("saveConfigBtn");
    btn.disabled = true;
    const status = $("configSaveStatus");
    status.classList.remove("hidden", "success", "error");

    try {
      const res = await fetch("/api/config", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      if (!res.ok) throw new Error("HTTP " + res.status);
      const cfg = await res.json();
      // Sync slider display with server-confirmed values
      sliders.forEach(({ valId, key }) => {
        if (cfg[key] != null) $(valId).textContent = Math.round(cfg[key] * 100) + "%";
      });
      status.textContent = "✓ Configuration applied — takes effect on next optimization request.";
      status.classList.add("success");
    } catch (e) {
      status.textContent = "✗ Failed to apply config: " + e.message;
      status.classList.add("error");
    } finally {
      btn.disabled = false;
      setTimeout(() => status.classList.add("hidden"), 4000);
    }
  });

  // ── Report Preview (Reports section) ───────────────────────────────────────
  async function refreshReportPreview() {
    try {
      const res = await fetch("/api/stats");
      if (!res.ok) return;
      const s = await res.json();

      const baseline = s.total_baseline_cost || 0;
      const actual = s.total_cost || 0;
      const saved = Math.max(0, baseline - actual);
      const savedPct = baseline > 0 ? (saved / baseline) * 100 : 0;
      const share = s.tier_share || {};

      const rows = [
        ["Total Optimization Requests", s.requests || 0],
        ["LARC Total Session Cost", money(actual)],
        ["Estimated Baseline Cost", money(baseline)],
        ["Cumulative Cost Saved", `${money(saved)} (${savedPct.toFixed(1)}%)`],
        ["Answer Cache Hit Rate", pct(s.answer_cache_hit_rate)],
        ["Rewrite Cache Hit Rate", pct(s.rewrite_cache_hit_rate)],
        ["Mean Answer Quality", pct(s.mean_quality)],
        ["Routing — Small Tier", `${((share.small || 0) * 100).toFixed(0)}%`],
        ["Routing — Medium Tier", `${((share.medium || 0) * 100).toFixed(0)}%`],
        ["Routing — Large Tier", `${((share.large || 0) * 100).toFixed(0)}%`],
      ];

      $("reportPreviewBody").innerHTML = rows.map(([label, val]) =>
        `<tr><td>${label}</td><td style="font-family:var(--font-mono);font-weight:600;">${val}</td></tr>`
      ).join("");
    } catch (e) { }
  }

  $("refreshReportBtn")?.addEventListener("click", refreshReportPreview);

  // ── Init ───────────────────────────────────────────────────────────────────
  renderHistory();
  fetchStats();
  loadConfig();
  setInterval(fetchStats, 15000); // refresh stats every 15s
});
