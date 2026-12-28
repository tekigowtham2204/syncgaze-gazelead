/* SyncGaze GazeLead Manifest V3 Popup Controller v1.1 */
const GAZELEAD_BASE = "__GAZELEAD_BASE_URL__";

function esc(s) {
  return String(s || "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

async function getStoredActor() {
  try {
    const res = await chrome.storage.local.get(["gazelead_actor_id"]);
    return res.gazelead_actor_id || "gowtham_teki";
  } catch {
    return "gowtham_teki";
  }
}

async function saveStoredActor(actorId) {
  try {
    await chrome.storage.local.set({ gazelead_actor_id: actorId });
  } catch (_) {}
}

async function loadTeam(selectedId) {
  const sel = document.getElementById("actor-select");
  try {
    const resp = await fetch(`${GAZELEAD_BASE}/api/extension/team`);
    const data = await resp.json();
    const team = data.team || [];
    sel.innerHTML = team
      .map(
        (m) =>
          `<option value="${esc(m.user_id)}" ${m.user_id === selectedId ? "selected" : ""}>${esc(m.name)} (${m.role === "admin" ? "Admin" : "Rep"})</option>`
      )
      .join("");
    sel.onchange = () => saveStoredActor(sel.value);
  } catch {
    sel.innerHTML = `<option value="gowtham_teki">Gowtham Teki (Admin)</option>`;
  }
}

async function renderMatchedLead(root, tab, lead, bpUrl) {
  const lintOk = lead.lint_report && lead.lint_report.passed;
  root.innerHTML = `
    <div class="card">
      <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:6px;">
        <span class="badge">${esc(lead.pillar_label)}</span>
        <span class="badge ${lintOk ? "" : "badge-warn"}">${lintOk ? "Lint Passed" : "Needs Review"}</span>
      </div>
      <strong style="font-size:13.5px;">${esc(lead.company_name)}</strong>
      <p class="muted" style="margin-top:3px;"><strong>Problem:</strong> ${esc(lead.detected_symptom)}</p>
      <p class="muted" style="margin-top:3px;"><strong>Proof:</strong> ${esc(lead.matched_case_study_name)}</p>
    </div>
    <div class="card">
      <strong>Touch 1 — Connection Note</strong>
      <div class="msg">${esc(lead.connection_note)}</div>
      <button class="btn" id="btn-insert-note">Insert Note &amp; Log Sent</button>
      <button class="btn btn-secondary" id="btn-insert-dm">Insert Solution DM + Blueprint</button>
    </div>
    <div id="status" class="muted"></div>
  `;

  const status = document.getElementById("status");
  async function triggerSend(kind, text) {
    const actorId = document.getElementById("actor-select").value || "gowtham_teki";
    try {
      await navigator.clipboard.writeText(text);
      await chrome.tabs.sendMessage(tab.id, { type: "GAZELEAD_INSERT", text });
    } catch (_) {}
    const mark = await fetch(`${GAZELEAD_BASE}/api/extension/mark-sent`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "X-GazeLead-Actor": actorId,
      },
      body: JSON.stringify({ lead_id: lead.id, kind }),
    });
    const res = await mark.json();
    status.textContent = res.ok
      ? `Inserted & logged (${res.quota.connections_sent_count}/${res.quota.daily_cap} IST invites today).`
      : `Blocked: ${res.error}`;
  }

  document.getElementById("btn-insert-note").onclick = () => triggerSend("connection", lead.connection_note);
  document.getElementById("btn-insert-dm").onclick = () =>
    triggerSend("dm", `${lead.solution_dm}\n\nBlueprint: ${bpUrl}`);
}

async function init() {
  const root = document.getElementById("root");
  const actorId = await getStoredActor();
  await loadTeam(actorId);

  const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  if (!tab || !tab.url || !tab.url.includes("linkedin.com/in/")) {
    root.innerHTML = `<div class="card"><p class="muted">Open any prospect&rsquo;s <strong>linkedin.com/in/*</strong> profile to load their SyncGaze diagnosis and approved copy.</p></div>`;
    return;
  }

  try {
    const resp = await fetch(`${GAZELEAD_BASE}/api/extension/match?url=${encodeURIComponent(tab.url)}`);
    const data = await resp.json();
    if (data.matched && data.lead) {
      await renderMatchedLead(root, tab, data.lead, data.blueprint_url);
      return;
    }

    root.innerHTML = `
      <div class="card">
        <strong>Profile not yet in GazeLead</strong>
        <p class="muted" style="margin-top:4px;">Quick-diagnose this prospect&rsquo;s company website right from LinkedIn:</p>
        <input class="input" id="qs-company" placeholder="Company name (e.g. Acme Fleet)" />
        <input class="input" id="qs-domain" placeholder="https://company-domain.com" />
        <input class="input" id="qs-name" placeholder="Contact name" value="${esc((tab.title || '').split('|')[0].split('-')[0].trim())}" />
        <button class="btn" id="qs-submit">Quick-Diagnose &amp; Save</button>
        <div id="qs-status" class="muted" style="margin-top:6px;"></div>
      </div>
    `;
    document.getElementById("qs-submit").onclick = async () => {
      const qsStatus = document.getElementById("qs-status");
      const domain = document.getElementById("qs-domain").value.trim();
      if (!domain) {
        qsStatus.textContent = "Enter a company website URL or domain.";
        return;
      }
      qsStatus.textContent = "Scanning website…";
      const actor = document.getElementById("actor-select").value || "gowtham_teki";
      const qresp = await fetch(`${GAZELEAD_BASE}/api/extension/quick-scan`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-GazeLead-Actor": actor,
        },
        body: JSON.stringify({
          company_name: document.getElementById("qs-company").value.trim(),
          website_url: domain,
          contact_name: document.getElementById("qs-name").value.trim(),
          linkedin_url: tab.url,
          save: true,
        }),
      });
      const qdata = await qresp.json();
      if (!qdata.ok || !qdata.lead) {
        qsStatus.textContent = `Error: ${qdata.error || "Scan failed"}`;
        return;
      }
      await renderMatchedLead(root, tab, qdata.lead, `${GAZELEAD_BASE}/blueprint/${qdata.lead.blueprint_slug}/`);
    };
  } catch (err) {
    root.innerHTML = `<div class="card"><p class="muted">Could not reach GazeLead at ${esc(GAZELEAD_BASE)}.</p></div>`;
  }
}

document.addEventListener("DOMContentLoaded", init);
