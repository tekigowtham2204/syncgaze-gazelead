/* SyncGaze GazeLead — Zero-dependency Workspace Controller v1.1 */
(function () {
  "use strict";

  const state = {
    actor: null,
    team: [],
    leads: [],
    playbooks: [],
    pillars: [],
    caseStudies: {},
    quotas: {},
    myQuota: null,
    auditLogs: [],
    outbox: [],
    integrations: [],
    metrics: {},
    selectedLeadId: null,
    drawerLeadId: null,
    selectedBulkIds: new Set(),
    discoveryCandidates: [],
    discoverySource: "",
    xrayQuery: "",
    activeTab: "queue",
  };

  const STATUS_LABELS = {
    diagnosed: "Diagnosed",
    pending_approval: "Pending Approval",
    approved: "Approved",
    connection_sent: "Invite Sent",
    accepted: "Accepted",
    solution_sent: "Solution Sent",
    blueprint_viewed: "Blueprint Viewed",
    replied: "Replied",
    discovery_booked: "Discovery Booked",
    archived: "Archived",
  };

  function el(id) {
    return document.getElementById(id);
  }

  function escapeHtml(val) {
    return String(val ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function toast(message, kind = "info") {
    const stack = el("toast-stack");
    const node = document.createElement("div");
    node.className = `toast ${kind}`;
    node.textContent = message;
    stack.appendChild(node);
    setTimeout(() => node.remove(), 4000);
  }

  async function api(url, options = {}) {
    const headers = { "Content-Type": "application/json", ...(options.headers || {}) };
    const resp = await fetch(url, { ...options, headers, credentials: "same-origin" });
    const data = await resp.json().catch(() => ({ ok: false, error: `HTTP ${resp.status}` }));
    if (!resp.ok || data.ok === false) {
      throw Object.assign(new Error(data.error || `Request failed (${resp.status})`), { data, status: resp.status });
    }
    return data;
  }

  function pillarBadgeClass(pillar) {
    return (
      {
        web_apps: "badge-web",
        mobile_desktop_apps: "badge-app",
        ai_agents: "badge-ai",
        automations: "badge-auto",
      }[pillar] || "badge-neutral"
    );
  }

  function statusBadgeClass(status) {
    if (["approved", "accepted", "blueprint_viewed", "discovery_booked", "replied"].includes(status)) return "badge-ok";
    if (["pending_approval", "connection_sent"].includes(status)) return "badge-warn";
    return "badge-neutral";
  }

  function teamName(userId) {
    const found = state.team.find((m) => m.user_id === userId);
    return found ? found.name : userId || "Unassigned";
  }

  function formatTime(iso) {
    if (!iso) return "—";
    try {
      return new Date(iso).toLocaleString("en-IN", {
        day: "2-digit",
        month: "short",
        hour: "2-digit",
        minute: "2-digit",
      });
    } catch {
      return iso;
    }
  }

  function linkedinSearchFallbackUrl(lead) {
    const q = `${lead.contact_role || "Founder"} ${lead.company_name || ""}`.trim();
    return `https://www.linkedin.com/search/results/people/?keywords=${encodeURIComponent(q)}`;
  }

  function switchTab(tabId) {
    state.activeTab = tabId;
    document.querySelectorAll(".nav-btn").forEach((b) => {
      b.classList.toggle("active", b.dataset.tab === tabId);
    });
    document.querySelectorAll(".view-panel").forEach((p) => {
      p.classList.toggle("active", p.id === `tab-${tabId}`);
    });
    const titles = {
      queue: ["Outbound Queue & Co-Pilot", "Diagnose first, approve as leadership, and dispatch safely within daily IST caps."],
      scanner: ["Problem Scanner & Lead Finder", "Scan websites or Play Store apps, run live X-Ray / App / Job radars, or batch-import CSVs."],
      composer: ["Solution Composer & Anti-Hype Linter", "Edit contacts & drafts with zero-revenue-pitch enforcement and publish 1-page Solution Blueprints."],
      playbooks: ["Vertical Playbooks (India & Global)", "SyncGaze-proven problem hypotheses linked to real shipped systems."],
      integrations: ["Dispatch, Chrome Companion & Vault", "1-click Chrome MV3 extension, encrypted webhooks, LLM fallback chain & SyncGaze Mail SMTP."],
      team: ["Team Quotas & Audit Ledger", "Role-based account safety tracking and append-only action history."],
    };
    const [h, sub] = titles[tabId] || titles.queue;
    el("page-title").textContent = h;
    el("page-subtitle").textContent = sub;
    window.scrollTo({ top: 0, behavior: "auto" });
  }

  async function refreshState() {
    try {
      const data = await api("/api/state/");
      Object.assign(state, {
        actor: data.actor,
        team: data.team,
        leads: data.leads,
        playbooks: data.playbooks,
        pillars: data.pillars,
        caseStudies: data.case_studies,
        quotas: data.quotas,
        myQuota: data.my_quota,
        auditLogs: data.audit_logs,
        outbox: data.outbox || [],
        integrations: data.integrations || [],
        metrics: data.metrics,
      });
      if (!state.selectedLeadId && state.leads.length > 0) {
        state.selectedLeadId = state.leads[0].id;
      }
      renderAll();
      if (state.drawerLeadId) {
        renderCopilotDrawer(state.drawerLeadId);
      }
    } catch (err) {
      toast(err.message, "error");
    }
  }

  function renderSidebar() {
    el("nav-count-queue").textContent = state.metrics.total_leads || 0;
    el("nav-count-pending").textContent = state.metrics.pending_approval || 0;
    el("nav-count-playbooks").textContent = state.playbooks.length || 0;

    const q = state.myQuota || { connections_sent_count: 0, daily_cap: 25 };
    const pct = Math.min(100, Math.round((q.connections_sent_count / (q.daily_cap || 25)) * 100));
    el("quota-label").textContent = `${q.connections_sent_count} / ${q.daily_cap} IST`;
    el("quota-fill").style.width = `${pct}%`;

    const sel = el("actor-select");
    sel.innerHTML = state.team
      .map(
        (m) =>
          `<option value="${escapeHtml(m.user_id)}" ${m.user_id === state.actor?.user_id ? "selected" : ""}>${escapeHtml(m.name)} (${m.role === "admin" ? "Admin" : "Rep"})</option>`
      )
      .join("");

    const rolePill = el("role-badge");
    const isAdmin = state.actor?.role === "admin";
    rolePill.textContent = isAdmin ? "Leadership · Admin" : "Sales Intern · Rep";
    rolePill.className = `badge ${isAdmin ? "badge-ok" : "badge-neutral"}`;
    const bulkWrap = el("bulk-approve-wrap");
    if (bulkWrap) bulkWrap.style.display = isAdmin ? "flex" : "none";
  }

  function renderMetrics() {
    el("metric-total").textContent = state.metrics.total_leads || 0;
    el("metric-pending").textContent = state.metrics.pending_approval || 0;
    el("metric-approved").textContent = state.metrics.approved || 0;
    el("metric-views").textContent = state.metrics.blueprint_views || 0;
  }

  function renderQueue() {
    const geo = el("filter-geo").value;
    const pillar = el("filter-pillar").value;
    const status = el("filter-status").value;
    const q = el("filter-search").value.trim().toLowerCase();

    const filtered = state.leads.filter((l) => {
      if (geo && l.geography !== geo) return false;
      if (pillar && l.pillar !== pillar) return false;
      if (status && l.status !== status) return false;
      if (q && !`${l.company_name} ${l.contact_name} ${l.company_domain} ${l.matched_case_study_name}`.toLowerCase().includes(q)) return false;
      return true;
    });

    const isAdmin = state.actor?.role === "admin";
    const tbody = el("queue-tbody");

    const bulkSel = el("bulk-assignee");
    if (bulkSel && bulkSel.options.length !== state.team.length) {
      bulkSel.innerHTML = state.team
        .map((m) => `<option value="${escapeHtml(m.user_id)}">${escapeHtml(m.name)}</option>`)
        .join("");
    }

    if (!filtered.length) {
      tbody.innerHTML = `<tr><td colspan="7" style="text-align:center;color:var(--ink-muted);padding:28px;">No leads match these filters. Run the Problem Scanner to diagnose a new account.</td></tr>`;
      return;
    }

    tbody.innerHTML = filtered
      .map((l) => {
        const checked = state.selectedBulkIds.has(l.id) ? "checked" : "";
        const lintBadge = l.lint_report?.passed
          ? `<span class="badge badge-ok">Lint Passed</span>`
          : `<span class="badge badge-danger">Hype Blocked</span>`;
        const bpLink = l.blueprint_published
          ? `<a class="btn btn-sm" href="/blueprint/${encodeURIComponent(l.blueprint_slug)}/" target="_blank" rel="noopener">Blueprint (${l.blueprint_views})</a>`
          : `<span class="hint">Blueprint Draft</span>`;
        const approveBtn =
          isAdmin && (l.status === "diagnosed" || l.status === "pending_approval")
            ? `<button class="btn btn-sm btn-accent" data-act="approve" data-id="${escapeHtml(l.id)}">Approve</button>`
            : "";
        const copilotBtn = ["approved", "connection_sent", "accepted", "solution_sent", "blueprint_viewed", "replied"].includes(l.status)
          ? `<button class="btn btn-sm btn-primary" data-act="drawer" data-id="${escapeHtml(l.id)}">Co-Pilot</button>`
          : "";
        return `
          <tr>
            <td>${isAdmin ? `<input type="checkbox" class="bulk-check" data-id="${escapeHtml(l.id)}" ${checked} />` : ""}</td>
            <td class="company-cell">
              <strong>${escapeHtml(l.company_name)}</strong>
              <span>${escapeHtml(l.contact_name)} · ${escapeHtml(l.geography)}</span>
              <span class="mono" style="display:block;color:var(--ink-faint);">${escapeHtml(l.company_domain)}</span>
            </td>
            <td>
              <span class="badge ${pillarBadgeClass(l.pillar)}">${escapeHtml(l.pillar_label)}</span>
              <div class="hint">Proof: <strong>${escapeHtml(l.matched_case_study_name)}</strong></div>
            </td>
            <td>
              <div class="pain-meter">
                <div class="pain-bar"><span style="width:${l.pain_score}%"></span></div>
                ${l.pain_score}
              </div>
              <div style="margin-top:5px;">${lintBadge}</div>
            </td>
            <td>
              <span class="badge ${statusBadgeClass(l.status)}">${escapeHtml(STATUS_LABELS[l.status] || l.status)}</span>
              <div class="hint">Owner: ${escapeHtml(teamName(l.assigned_to_id))}</div>
            </td>
            <td>${bpLink}</td>
            <td>
              <div class="row-actions">
                <button class="btn btn-sm" data-act="compose" data-id="${escapeHtml(l.id)}">Compose</button>
                ${approveBtn}
                ${copilotBtn}
              </div>
            </td>
          </tr>`;
      })
      .join("");
  }

  function renderComposer() {
    const picker = el("composer-lead-select");
    picker.innerHTML = state.leads
      .map(
        (l) =>
          `<option value="${escapeHtml(l.id)}" ${l.id === state.selectedLeadId ? "selected" : ""}>${escapeHtml(l.company_name)} — ${escapeHtml(l.pillar_label)}</option>`
      )
      .join("");

    const lead = state.leads.find((l) => l.id === state.selectedLeadId);
    if (!lead) return;

    const statusSel = el("composer-status-select");
    const isAdmin = state.actor?.role === "admin";
    const allowedStatuses = isAdmin
      ? Object.keys(STATUS_LABELS)
      : ["diagnosed", "pending_approval", "accepted", "replied", "discovery_booked", "archived"];
    if (!allowedStatuses.includes(lead.status)) allowedStatuses.unshift(lead.status);
    statusSel.innerHTML = allowedStatuses
      .map(
        (st) =>
          `<option value="${escapeHtml(st)}" ${st === lead.status ? "selected" : ""}>Stage: ${escapeHtml(STATUS_LABELS[st] || st)}</option>`
      )
      .join("");

    el("comp-contact-name").value = lead.contact_name || "";
    el("comp-contact-role").value = lead.contact_role || "";
    el("comp-contact-email").value = lead.contact_email || "";
    el("comp-linkedin-url").value = lead.linkedin_url || "";

    const signals = lead.signals || {};
    const chips = [];
    if (signals.has_static_form) chips.push("Static Callback Form");
    if (!signals.has_portal) chips.push("No Client Portal");
    if (!signals.has_booking_lock) chips.push("No Soft-Lock Booking");
    if (signals.raw_whatsapp_link) chips.push("Raw wa.me Link");
    if (!signals.has_ai_chat) chips.push("No AI Chat Triage");
    if (signals.has_pdf_excel_workflows) chips.push("PDF/Excel Downloads");
    if (signals.play_store_app?.rating) chips.push(`Play Store ${signals.play_store_app.rating}★`);
    (signals.play_store_app?.issues || []).forEach((it) => chips.push(`App issue: ${it}`));
    (signals.hiring_manual_roles || []).forEach((r) => chips.push(`Hiring: ${r}`));
    (signals.tech_markers || []).forEach((m) => {
      if (!chips.includes(m)) chips.push(m);
    });

    const archHtml = (lead.proposed_architecture || [])
      .map(
        (s) => `
        <div class="arch-step">
          <strong>${escapeHtml(s.step)}</strong>
          <span>${escapeHtml(s.title)}</span>
          <p>${escapeHtml(s.detail)}</p>
        </div>`
      )
      .join("");

    const cs = state.caseStudies[lead.matched_case_study] || {};
    const lint = lead.lint_report || { passed: false, flagged_phrases: [], issues: [], char_count: 0 };

    el("composer-company-head").textContent = `${lead.company_name} (${lead.company_domain})`;
    el("composer-pillar-badge").className = `badge ${pillarBadgeClass(lead.pillar)}`;
    el("composer-pillar-badge").textContent = lead.pillar_label;
    el("composer-symptom").textContent = lead.detected_symptom;
    el("composer-bottleneck").textContent = lead.operational_bottleneck;
    el("composer-signals").innerHTML = chips.map((c) => `<span class="signal-chip">${escapeHtml(c)}</span>`).join("");
    el("composer-proof").innerHTML = `<strong>${escapeHtml(cs.name || lead.matched_case_study_name)}</strong> — ${escapeHtml(cs.headline || "")}<div class="hint">${escapeHtml((cs.metrics || []).join(" · "))}</div>`;

    const bpOpen = el("composer-blueprint-link");
    bpOpen.href = `/blueprint/${encodeURIComponent(lead.blueprint_slug)}/`;
    bpOpen.style.display = lead.blueprint_published ? "inline-flex" : "none";
    bpOpen.textContent = `Open Blueprint (${lead.blueprint_views} views)`;

    el("comp-note").value = lead.connection_note || "";
    el("comp-dm").value = lead.solution_dm || "";
    el("comp-followup").value = lead.followup_dm || "";

    const banner = el("composer-linter-banner");
    if (lint.passed) {
      banner.className = "linter-banner pass";
      banner.innerHTML = `<strong>Anti-Hype Linter Passed (Score 100/100)</strong> — Zero revenue/ROI clichés detected. Ready for Leadership approval.`;
    } else {
      banner.className = "linter-banner fail";
      banner.innerHTML = `<strong>Approval Gate Blocked</strong> — ${(lint.issues || []).map(escapeHtml).join(" · ")}`;
    }

    el("comp-approve-btn").style.display = isAdmin ? "inline-flex" : "none";
    el("comp-assign-select").style.display = isAdmin ? "inline-block" : "none";
    el("comp-assign-select").innerHTML = state.team
      .map(
        (m) =>
          `<option value="${escapeHtml(m.user_id)}" ${m.user_id === lead.assigned_to_id ? "selected" : ""}>Assign: ${escapeHtml(m.name)}</option>`
      )
      .join("");
    el("comp-engine-label").textContent = `Composer: ${lead.copy_engine || "deterministic_engine"}`;
    updateCounters();
  }

  function openCopilotDrawer(leadId) {
    state.drawerLeadId = leadId;
    renderCopilotDrawer(leadId);
    el("copilot-backdrop").classList.add("open");
    el("copilot-drawer").classList.add("open");
  }

  function closeCopilotDrawer() {
    state.drawerLeadId = null;
    el("copilot-backdrop").classList.remove("open");
    el("copilot-drawer").classList.remove("open");
  }

  function renderCopilotDrawer(leadId) {
    const lead = state.leads.find((l) => l.id === leadId);
    if (!lead) return;
    const bpUrl = `${window.location.origin}/blueprint/${lead.blueprint_slug}/`;
    const liUrl = lead.linkedin_url || "";
    const fallbackSearch = linkedinSearchFallbackUrl(lead);

    el("drawer-company").textContent = lead.company_name;
    el("drawer-contact").textContent = `${lead.contact_name} · ${lead.contact_role} · ${STATUS_LABELS[lead.status] || lead.status}`;

    const canDispatch = ["approved", "connection_sent", "accepted", "solution_sent", "blueprint_viewed", "replied"].includes(lead.status);

    el("drawer-body").innerHTML = `
      <div class="drawer-section">
        <h4>Diagnosis &amp; Proof</h4>
        <div style="margin-bottom:6px;">
          <span class="badge ${pillarBadgeClass(lead.pillar)}">${escapeHtml(lead.pillar_label)}</span>
          <span class="badge ${lead.lint_report?.passed ? "badge-ok" : "badge-danger"}" style="margin-left:4px;">${lead.lint_report?.passed ? "Lint Passed" : "Lint Blocked"}</span>
        </div>
        <div style="font-size:12.4px;"><strong>Problem:</strong> ${escapeHtml(lead.detected_symptom)}</div>
        <div class="hint" style="margin-top:4px;"><strong>Proof:</strong> ${escapeHtml(lead.matched_case_study_name)}</div>
        ${lead.blueprint_published ? `<a class="btn btn-sm" style="margin-top:8px;" href="/blueprint/${encodeURIComponent(lead.blueprint_slug)}/" target="_blank" rel="noopener">Preview 1-Page Blueprint (${lead.blueprint_views} views)</a>` : ""}
      </div>

      <div class="drawer-section">
        <h4>LinkedIn Target Profile</h4>
        ${
          liUrl
            ? `<a class="btn btn-sm btn-primary" href="${escapeHtml(liUrl)}" target="_blank" rel="noopener">Open LinkedIn Profile</a>`
            : `<a class="btn btn-sm" href="${escapeHtml(fallbackSearch)}" target="_blank" rel="noopener">Search Decision-Maker on LinkedIn</a>`
        }
        <div style="display:flex;gap:6px;margin-top:8px;">
          <input class="input" id="drawer-li-input" placeholder="Paste https://www.linkedin.com/in/..." value="${escapeHtml(liUrl)}" style="padding:6px 8px;font-size:12px;" />
          <button class="btn btn-sm" id="drawer-save-li">Save</button>
        </div>
      </div>

      <div class="drawer-section">
        <h4>Touch 1 — Connection Note</h4>
        <div class="drawer-pre">${escapeHtml(lead.connection_note)}</div>
        <button class="btn btn-sm btn-primary" id="drawer-send-conn" ${canDispatch ? "" : "disabled"}>Copy Note &amp; Log Invite Sent</button>
      </div>

      <div class="drawer-section">
        <h4>Touch 2 — Solution DM + Blueprint</h4>
        <div class="drawer-pre">${escapeHtml(lead.solution_dm)}\n\nBlueprint: ${escapeHtml(bpUrl)}</div>
        <button class="btn btn-sm btn-accent" id="drawer-send-dm" ${canDispatch ? "" : "disabled"}>Copy DM + Blueprint &amp; Log Sent</button>
      </div>

      <div class="drawer-section">
        <h4>Advance Pipeline Stage</h4>
        <div class="row-actions">
          <button class="btn btn-sm" data-drawer-status="accepted">Accepted</button>
          <button class="btn btn-sm" data-drawer-status="replied">Replied</button>
          <button class="btn btn-sm btn-accent" data-drawer-status="discovery_booked">Discovery Booked</button>
          <button class="btn btn-sm btn-danger-soft" data-drawer-status="archived">Archive</button>
        </div>
      </div>
    `;

    el("drawer-save-li").onclick = async () => {
      try {
        await api(`/api/leads/${lead.id}/update-copy/`, {
          method: "POST",
          body: JSON.stringify({ linkedin_url: el("drawer-li-input").value.trim() }),
        });
        toast("LinkedIn profile URL saved.", "success");
        await refreshState();
      } catch (err) {
        toast(err.message, "error");
      }
    };

    el("drawer-send-conn").onclick = async () => {
      try {
        const res = await api(`/api/leads/${lead.id}/dispatch/`, {
          method: "POST",
          body: JSON.stringify({ mode: "copilot_connection" }),
        });
        if (navigator.clipboard && res.copy_text) navigator.clipboard.writeText(res.copy_text).catch(() => {});
        toast("Touch 1 note copied & logged against daily IST cap.", "success");
        window.open(liUrl || fallbackSearch, "_blank", "noopener");
        await refreshState();
      } catch (err) {
        toast(err.message, "error");
      }
    };

    el("drawer-send-dm").onclick = async () => {
      try {
        const res = await api(`/api/leads/${lead.id}/dispatch/`, {
          method: "POST",
          body: JSON.stringify({ mode: "copilot_dm" }),
        });
        if (navigator.clipboard && res.copy_text) navigator.clipboard.writeText(res.copy_text).catch(() => {});
        toast("Solution DM + Blueprint copied & logged.", "success");
        window.open(liUrl || fallbackSearch, "_blank", "noopener");
        await refreshState();
      } catch (err) {
        toast(err.message, "error");
      }
    };

    el("drawer-body").querySelectorAll("button[data-drawer-status]").forEach((b) => {
      b.onclick = async () => {
        try {
          await api(`/api/leads/${lead.id}/status/`, {
            method: "POST",
            body: JSON.stringify({ status: b.dataset.drawerStatus }),
          });
          toast(`Moved to ${STATUS_LABELS[b.dataset.drawerStatus] || b.dataset.drawerStatus}.`, "success");
          await refreshState();
        } catch (err) {
          toast(err.message, "error");
        }
      };
    });
  }

  function updateCounters() {
    const noteLen = (el("comp-note").value || "").trim().length;
    const dmWords = (el("comp-dm").value || "").trim().split(/\s+/).filter(Boolean).length;
    const nc = el("note-counter");
    const dc = el("dm-counter");
    nc.textContent = `${noteLen} / 280 chars`;
    nc.className = `counter ${noteLen > 280 ? "over" : ""}`;
    dc.textContent = `${dmWords} / 130 words`;
    dc.className = `counter ${dmWords > 130 ? "over" : ""}`;
  }

  function renderDiscoveryResults() {
    const meta = el("discovery-source-meta");
    if (meta) {
      meta.textContent = state.discoverySource ? `Discovery Source: ${state.discoverySource}` : "";
    }
    const xrayBox = el("xray-preview");
    if (state.xrayQuery) {
      xrayBox.style.display = "block";
      xrayBox.textContent = state.xrayQuery;
    } else {
      xrayBox.style.display = "none";
    }
    const grid = el("discovery-grid");
    if (!state.discoveryCandidates.length) {
      grid.innerHTML = `<p class="hint">Select a discovery mode and click <strong>Find Problem Leads</strong> to discover real websites, LinkedIn profiles, mobile apps, or manual-ops hiring posts.</p>`;
      return;
    }
    grid.innerHTML = state.discoveryCandidates
      .map(
        (c, i) => `
        <div class="candidate-card">
          <div style="display:flex;justify-content:space-between;align-items:center;gap:6px;flex-wrap:wrap;">
            <span class="badge badge-neutral">${escapeHtml(c.geography)}</span>
            <span class="badge ${pillarBadgeClass(c.pillar_hint)}">${escapeHtml(c.industry)}</span>
          </div>
          <h4>${escapeHtml(c.company_name)}</h4>
          <p><strong>${escapeHtml(c.contact_name)}</strong> · ${escapeHtml(c.contact_role)}</p>
          <p>${escapeHtml(c.notes || c.company_domain)}</p>
          <span class="mono" style="font-size:11px;color:var(--ink-faint);">${escapeHtml(c.company_domain || c.linkedin_url || "")}</span>
          <button class="btn btn-sm btn-primary" data-scan-idx="${i}" style="margin-top:4px;">Scan &amp; Diagnose</button>
        </div>`
      )
      .join("");
  }

  function renderPlaybooks() {
    const isAdmin = state.actor?.role === "admin";
    el("playbook-create-card").style.display = isAdmin ? "block" : "none";
    el("playbook-grid").innerHTML = state.playbooks
      .map(
        (pb) => `
        <div class="playbook-card">
          <div style="display:flex;justify-content:space-between;gap:6px;flex-wrap:wrap;">
            <span class="badge ${pillarBadgeClass(pb.pillar)}">${escapeHtml(pb.pillar.replace(/_/g, " "))}</span>
            <span class="badge badge-neutral">${escapeHtml(pb.geography)}</span>
          </div>
          <h3>${escapeHtml(pb.title)}</h3>
          <p><strong>Pain:</strong> ${escapeHtml(pb.pain_hypothesis)}</p>
          <p><strong>Solution:</strong> ${escapeHtml(pb.solution_template)}</p>
          <div class="hint">Case Study: <strong>${escapeHtml(state.caseStudies[pb.default_case_study]?.name || pb.default_case_study)}</strong></div>
          <button class="btn btn-sm" data-run-pb="${escapeHtml(pb.slug)}" style="margin-top:4px;">Run Vertical Search</button>
        </div>`
      )
      .join("");
  }

  function renderIntegrations() {
    const isAdmin = state.actor?.role === "admin";
    el("admin-integrations-notice").style.display = isAdmin ? "none" : "block";
    el("admin-integrations-panel").style.display = isAdmin ? "block" : "none";
    if (!isAdmin) return;

    el("integrations-list").innerHTML = state.integrations
      .map((item) => {
        const extraWebhook =
          item.provider_key === "linkedin_webhook"
            ? `<div class="grid-2" style="margin-bottom:8px;">
                <input class="input" id="int-url-${item.provider_key}" placeholder="https://api.heyreach.io/... webhook endpoint" value="${escapeHtml(item.endpoint_url)}" />
                <input class="input" id="int-plat-${item.provider_key}" placeholder="Platform (HeyReach / Unipile / n8n)" value="${escapeHtml(item.platform || "HeyReach / Unipile / n8n")}" />
              </div>`
            : "";
        const extraSmtp =
          item.provider_key === "mail_syncgaze_smtp"
            ? `<div class="grid-3" style="margin-bottom:8px;">
                <input class="input" id="int-host-${item.provider_key}" placeholder="mail.syncgaze.in" value="${escapeHtml(item.smtp_host)}" />
                <input class="input" id="int-port-${item.provider_key}" type="number" placeholder="587" value="${escapeHtml(item.smtp_port)}" />
                <input class="input" id="int-users-${item.provider_key}" placeholder="info@syncgaze.in,sales@syncgaze.in" value="${escapeHtml(item.smtp_users)}" />
              </div>`
            : "";
        return `
          <div class="integration-row">
            <div class="integration-head">
              <div>
                <strong>${escapeHtml(item.title)}</strong>
                <div class="hint">${escapeHtml(item.description)} ${item.masked_secret ? `· Saved: <span class="mono">${escapeHtml(item.masked_secret)}</span>` : ""}</div>
              </div>
              <span class="badge ${item.configured ? "badge-ok" : "badge-neutral"}">${item.configured ? "Encrypted Vault" : "Not Set"}</span>
            </div>
            ${extraWebhook}${extraSmtp}
            <div style="display:flex;gap:8px;align-items:center;">
              <input class="input" type="password" id="int-key-${item.provider_key}" placeholder="Paste new API key / HMAC secret / SMTP password" />
              <button class="btn btn-sm btn-primary" data-save-int="${escapeHtml(item.provider_key)}">Encrypt &amp; Save</button>
            </div>
          </div>`;
      })
      .join("");

    el("outbox-tbody").innerHTML = state.outbox.length
      ? state.outbox
          .map(
            (o) => `
          <tr>
            <td class="mono">${escapeHtml(formatTime(o.created_at))}</td>
            <td>${escapeHtml(o.channel)}</td>
            <td>${escapeHtml(o.company_name)}</td>
            <td>${escapeHtml(o.to_email || o.from_account || "Webhook")}</td>
            <td><span class="badge ${o.status === "sent_live" ? "badge-ok" : "badge-warn"}">${escapeHtml(o.status)}</span></td>
          </tr>`
          )
          .join("")
      : `<tr><td colspan="5" style="text-align:center;color:var(--ink-muted);">No dispatches staged yet.</td></tr>`;
  }

  function renderTeamAndLogs() {
    el("team-tbody").innerHTML = state.team
      .map((m) => {
        const q = state.quotas[m.user_id] || { connections_sent_count: 0, dms_sent_count: 0, daily_cap: 25 };
        const assignedCount = state.leads.filter((l) => l.assigned_to_id === m.user_id).length;
        return `
          <tr>
            <td><strong>${escapeHtml(m.name)}</strong><div class="hint">${escapeHtml(m.title)}</div></td>
            <td><span class="badge ${m.role === "admin" ? "badge-ok" : "badge-neutral"}">${m.role === "admin" ? "Admin" : "Rep"}</span></td>
            <td>${assignedCount}</td>
            <td class="mono">${q.connections_sent_count} / ${q.daily_cap} invites</td>
            <td class="mono">${q.dms_sent_count} / ${q.daily_dm_cap || 40} DMs</td>
          </tr>`;
      })
      .join("");

    const actionFilter = el("audit-action-filter")?.value || "";
    const filteredLogs = actionFilter
      ? state.auditLogs.filter((lg) => lg.action === actionFilter)
      : state.auditLogs;
    el("audit-tbody").innerHTML = filteredLogs.length
      ? filteredLogs
          .map(
            (lg) => `
          <tr>
            <td class="mono" style="white-space:nowrap;">${escapeHtml(formatTime(lg.timestamp))}</td>
            <td><strong>${escapeHtml(lg.actor_name)}</strong><div class="hint">${escapeHtml(lg.actor_role)}</div></td>
            <td><span class="badge badge-neutral">${escapeHtml(lg.action)}</span></td>
            <td>${escapeHtml(lg.summary)}</td>
          </tr>`
          )
          .join("")
      : `<tr><td colspan="4" style="text-align:center;color:var(--ink-muted);">No audit entries match this action filter.</td></tr>`;
  }

  function renderAll() {
    renderSidebar();
    renderMetrics();
    renderQueue();
    renderComposer();
    renderDiscoveryResults();
    renderPlaybooks();
    renderIntegrations();
    renderTeamAndLogs();
  }

  function readScanPayload(save) {
    return {
      company_name: el("scan-company").value,
      website_url: el("scan-url").value,
      contact_name: el("scan-contact").value,
      contact_role: el("scan-role").value,
      contact_email: el("scan-email").value,
      linkedin_url: el("scan-linkedin").value,
      geography: el("scan-geo").value,
      industry: el("scan-industry").value,
      notes: el("scan-notes").value,
      save,
    };
  }

  function bindEvents() {
    document.querySelectorAll(".nav-btn").forEach((btn) => {
      btn.addEventListener("click", () => switchTab(btn.dataset.tab));
    });

    el("topbar-scan-btn").addEventListener("click", () => switchTab("scanner"));
    el("refresh-btn").addEventListener("click", refreshState);
    el("drawer-close-btn").addEventListener("click", closeCopilotDrawer);
    el("copilot-backdrop").addEventListener("click", closeCopilotDrawer);

    el("actor-select").addEventListener("change", async (e) => {
      try {
        await api("/api/auth/switch-actor/", {
          method: "POST",
          body: JSON.stringify({ user_id: e.target.value }),
        });
        toast("Switched active team profile.", "success");
        await refreshState();
      } catch (err) {
        toast(err.message, "error");
      }
    });

    ["filter-geo", "filter-pillar", "filter-status"].forEach((id) => {
      el(id).addEventListener("change", renderQueue);
    });
    el("filter-search").addEventListener("input", renderQueue);
    el("audit-action-filter")?.addEventListener("change", renderTeamAndLogs);

    el("queue-tbody").addEventListener("change", (e) => {
      if (e.target.classList.contains("bulk-check")) {
        const id = e.target.dataset.id;
        if (e.target.checked) state.selectedBulkIds.add(id);
        else state.selectedBulkIds.delete(id);
      }
    });

    el("queue-tbody").addEventListener("click", async (e) => {
      const btn = e.target.closest("button[data-act]");
      if (!btn) return;
      const { act, id } = btn.dataset;
      if (act === "compose") {
        state.selectedLeadId = id;
        renderComposer();
        switchTab("composer");
      } else if (act === "approve") {
        try {
          const res = await api(`/api/leads/${id}/approve/`, { method: "POST", body: "{}" });
          toast(`Approved & published /blueprint/${res.blueprint_slug}/`, "success");
          await refreshState();
        } catch (err) {
          toast(err.message, "error");
        }
      } else if (act === "drawer") {
        openCopilotDrawer(id);
      }
    });

    el("composer-copilot-btn").addEventListener("click", () => {
      if (state.selectedLeadId) openCopilotDrawer(state.selectedLeadId);
    });

    el("composer-status-select").addEventListener("change", async (e) => {
      if (!state.selectedLeadId) return;
      try {
        await api(`/api/leads/${state.selectedLeadId}/status/`, {
          method: "POST",
          body: JSON.stringify({ status: e.target.value }),
        });
        toast(`Stage updated to ${STATUS_LABELS[e.target.value] || e.target.value}.`, "success");
        await refreshState();
      } catch (err) {
        toast(err.message, "error");
        renderComposer();
      }
    });

    el("bulk-approve-btn").addEventListener("click", async () => {
      if (!state.selectedBulkIds.size) {
        toast("Select at least one lead checkbox first.", "error");
        return;
      }
      try {
        const res = await api("/api/leads/bulk-approve/", {
          method: "POST",
          body: JSON.stringify({
            lead_ids: Array.from(state.selectedBulkIds),
            assigned_to_id: el("bulk-assignee").value,
          }),
        });
        state.selectedBulkIds.clear();
        toast(`Approved ${res.approved.length} lead(s)${res.blocked.length ? `, ${res.blocked.length} blocked by linter` : ""}.`, "success");
        await refreshState();
      } catch (err) {
        toast(err.message, "error");
      }
    });

    async function runDailyBatchAssign() {
      try {
        const res = await api("/api/jobs/assign-daily-batches/", { method: "POST", body: "{}" });
        toast(`Auto-assigned ${res.assigned_count} approved lead(s) to reps.`, "success");
        await refreshState();
      } catch (err) {
        toast(err.message, "error");
      }
    }
    el("queue-batch-btn")?.addEventListener("click", runDailyBatchAssign);
    el("run-batch-job-btn")?.addEventListener("click", runDailyBatchAssign);

    // Preview Diagnosis (no save)
    el("scan-preview-btn").addEventListener("click", async () => {
      if (!el("scan-url").value.trim()) return toast("Enter a website or Play Store URL first.", "error");
      const btn = el("scan-preview-btn");
      btn.disabled = true;
      btn.textContent = "Previewing…";
      try {
        const res = await api("/api/scan/", { method: "POST", body: JSON.stringify(readScanPayload(false)) });
        const p = res.preview;
        const box = el("scan-preview-card");
        box.style.display = "block";
        box.innerHTML = `
          <h4>${escapeHtml(p.company_name)} · <span class="badge ${pillarBadgeClass(p.pillar)}">${escapeHtml(p.pillar_label)}</span> · Pain ${p.pain_score}/100</h4>
          <div><strong>Problem:</strong> ${escapeHtml(p.detected_symptom)}</div>
          <div style="margin-top:4px;"><strong>Proof Matched:</strong> ${escapeHtml(p.matched_case_study_name)} (${escapeHtml(p.copy_engine)})</div>
          <div class="preview-copy">${escapeHtml(p.connection_note)}</div>
          <div class="hint" style="margin-top:6px;">Lint: ${p.lint_report?.passed ? "Passed (0 hype phrases)" : "Needs edit"} · Click <strong>Scan &amp; Save to Queue</strong> to add.</div>
        `;
      } catch (err) {
        toast(err.message, "error");
      } finally {
        btn.disabled = false;
        btn.textContent = "Preview Diagnosis";
      }
    });

    // Save diagnosis to queue
    el("scan-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      const btn = el("scan-submit-btn");
      btn.disabled = true;
      btn.textContent = "Scanning...";
      try {
        const res = await api("/api/scan/", { method: "POST", body: JSON.stringify(readScanPayload(true)) });
        state.selectedLeadId = res.lead.id;
        el("scan-preview-card").style.display = "none";
        toast(`Diagnosed ${res.lead.company_name} → ${res.lead.pillar_label}`, "success");
        await refreshState();
        switchTab("composer");
      } catch (err) {
        toast(err.message, "error");
      } finally {
        btn.disabled = false;
        btn.textContent = "Scan & Save to Queue";
      }
    });

    // Discovery search
    el("discover-btn").addEventListener("click", async () => {
      const btn = el("discover-btn");
      btn.disabled = true;
      btn.textContent = "Searching...";
      try {
        const res = await api("/api/discover/", {
          method: "POST",
          body: JSON.stringify({
            discovery_mode: el("disc-mode").value,
            geography: el("disc-geo").value,
            industry: el("disc-industry").value,
            pillar: el("disc-pillar").value,
            keyword: el("disc-keyword").value,
          }),
        });
        state.xrayQuery = res.xray_query;
        state.discoverySource = res.source || "";
        state.discoveryCandidates = res.candidates || [];
        renderDiscoveryResults();
        toast(`Found ${state.discoveryCandidates.length} candidate(s) (${res.source}).`, "success");
      } catch (err) {
        toast(err.message, "error");
      } finally {
        btn.disabled = false;
        btn.textContent = "Find Problem Leads";
      }
    });

    el("discovery-grid").addEventListener("click", async (e) => {
      const btn = e.target.closest("button[data-scan-idx]");
      if (!btn) return;
      const item = state.discoveryCandidates[Number(btn.dataset.scanIdx)];
      if (!item) return;
      btn.disabled = true;
      btn.textContent = "Diagnosing...";
      try {
        const res = await api("/api/scan/", { method: "POST", body: JSON.stringify({ ...item, save: true }) });
        state.selectedLeadId = res.lead.id;
        toast(`Added ${res.lead.company_name} to queue.`, "success");
        await refreshState();
        switchTab("composer");
      } catch (err) {
        toast(err.message, "error");
      } finally {
        btn.disabled = false;
        btn.textContent = "Scan & Diagnose";
      }
    });

    // Batch CSV import
    el("batch-import-btn").addEventListener("click", async () => {
      const raw = el("batch-text").value.trim();
      if (!raw) return toast("Paste domains or CSV rows first.", "error");
      try {
        const res = await api("/api/discover/", {
          method: "POST",
          body: JSON.stringify({ batch_text: raw }),
        });
        toast(`Imported ${res.imported.length} lead(s); ${res.skipped.length} skipped by SSRF guard.`, "success");
        el("batch-text").value = "";
        await refreshState();
        switchTab("queue");
      } catch (err) {
        toast(err.message, "error");
      }
    });

    // Composer events
    el("composer-lead-select").addEventListener("change", (e) => {
      state.selectedLeadId = e.target.value;
      renderComposer();
    });
    el("comp-note").addEventListener("input", updateCounters);
    el("comp-dm").addEventListener("input", updateCounters);

    async function saveComposerCopy(autoRewrite = false) {
      if (!state.selectedLeadId) return;
      try {
        const res = await api(`/api/leads/${state.selectedLeadId}/update-copy/`, {
          method: "POST",
          body: JSON.stringify({
            contact_name: el("comp-contact-name").value,
            contact_role: el("comp-contact-role").value,
            contact_email: el("comp-contact-email").value,
            linkedin_url: el("comp-linkedin-url").value,
            connection_note: el("comp-note").value,
            solution_dm: el("comp-dm").value,
            followup_dm: el("comp-followup").value,
            auto_rewrite: autoRewrite,
          }),
        });
        if (res.lint_report.passed) {
          toast(autoRewrite ? "Rewritten into calm engineering tone & passed lint!" : "Saved & lint-verified.", "success");
        } else {
          toast("Saved draft, but Anti-Hype Linter blocked approval.", "error");
        }
        await refreshState();
      } catch (err) {
        toast(err.message, "error");
      }
    }

    el("comp-save-btn").addEventListener("click", () => saveComposerCopy(false));
    el("comp-rewrite-btn").addEventListener("click", () => saveComposerCopy(true));

    el("comp-submit-btn").addEventListener("click", async () => {
      if (!state.selectedLeadId) return;
      try {
        await api(`/api/leads/${state.selectedLeadId}/submit-approval/`, { method: "POST", body: "{}" });
        toast("Submitted to Leadership approval queue.", "success");
        await refreshState();
      } catch (err) {
        toast(err.message, "error");
      }
    });

    el("comp-approve-btn").addEventListener("click", async () => {
      if (!state.selectedLeadId) return;
      try {
        const res = await api(`/api/leads/${state.selectedLeadId}/approve/`, {
          method: "POST",
          body: JSON.stringify({ assigned_to_id: el("comp-assign-select").value }),
        });
        toast(`Approved & published /blueprint/${res.blueprint_slug}/`, "success");
        await refreshState();
      } catch (err) {
        toast(err.message, "error");
      }
    });

    el("comp-webhook-btn").addEventListener("click", async () => {
      if (!state.selectedLeadId) return;
      try {
        const res = await api(`/api/leads/${state.selectedLeadId}/dispatch/`, {
          method: "POST",
          body: JSON.stringify({ mode: "webhook" }),
        });
        toast(res.note, "success");
        await refreshState();
      } catch (err) {
        toast(err.message, "error");
      }
    });

    el("comp-smtp-btn").addEventListener("click", async () => {
      if (!state.selectedLeadId) return;
      try {
        const res = await api(`/api/leads/${state.selectedLeadId}/dispatch/`, {
          method: "POST",
          body: JSON.stringify({ mode: "smtp_fallback" }),
        });
        toast(`SyncGaze Mail follow-up (${res.from_account}): ${res.outbox_status}`, "success");
        await refreshState();
      } catch (err) {
        toast(err.message, "error");
      }
    });

    // Playbooks
    el("playbook-grid").addEventListener("click", (e) => {
      const btn = e.target.closest("button[data-run-pb]");
      if (!btn) return;
      const pb = state.playbooks.find((p) => p.slug === btn.dataset.runPb);
      if (!pb) return;
      el("disc-geo").value = pb.geography;
      el("disc-industry").value = pb.industry;
      el("disc-pillar").value = pb.pillar;
      switchTab("scanner");
      el("discover-btn").click();
    });

    el("playbook-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      try {
        await api("/api/playbooks/", {
          method: "POST",
          body: JSON.stringify({
            title: el("pb-title").value,
            geography: el("pb-geo").value,
            industry: el("pb-industry").value,
            pillar: el("pb-pillar").value,
            pain_hypothesis: el("pb-pain").value,
            solution_template: el("pb-sol").value,
            default_case_study: el("pb-proof").value,
          }),
        });
        toast("Playbook saved.", "success");
        e.target.reset();
        await refreshState();
      } catch (err) {
        toast(err.message, "error");
      }
    });

    // Integrations save & 5-day fallback job
    el("integrations-list").addEventListener("click", async (e) => {
      const btn = e.target.closest("button[data-save-int]");
      if (!btn) return;
      const pkey = btn.dataset.saveInt;
      const body = { provider_key: pkey, api_key: el(`int-key-${pkey}`).value };
      if (pkey === "linkedin_webhook") {
        body.endpoint_url = el(`int-url-${pkey}`).value;
        body.platform = el(`int-plat-${pkey}`).value;
      }
      if (pkey === "mail_syncgaze_smtp") {
        body.smtp_host = el(`int-host-${pkey}`).value;
        body.smtp_port = el(`int-port-${pkey}`).value;
        body.smtp_users = el(`int-users-${pkey}`).value;
      }
      try {
        await api("/api/integrations/", { method: "POST", body: JSON.stringify(body) });
        toast(`Encrypted & saved ${pkey}.`, "success");
        await refreshState();
      } catch (err) {
        toast(err.message, "error");
      }
    });

    el("run-5day-job-btn").addEventListener("click", async () => {
      try {
        const res = await api("/api/jobs/run-5day-fallback/", { method: "POST", body: "{}" });
        toast(`5-day SMTP fallback checked: queued ${res.queued_count} follow-up(s).`, "success");
        await refreshState();
      } catch (err) {
        toast(err.message, "error");
      }
    });
  }

  document.addEventListener("DOMContentLoaded", () => {
    bindEvents();
    refreshState();
  });
})();
