(() => {
  let siteIndex = null;
  let activeFilter = "all";

  const el = (id) => document.getElementById(id);

  function fmtEur(val) {
    return "€" + Number(val || 0).toLocaleString("en-IE", {
      minimumFractionDigits: 2,
      maximumFractionDigits: 2,
    });
  }

  function escapeHtml(str) {
    return String(str ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function badgeClass(light) {
    if (light === "red") return "badge badge-red";
    if (light === "yellow") return "badge badge-yellow";
    if (light === "green") return "badge badge-green";
    return "badge badge-gray";
  }

  function getFilteredCases() {
    if (!siteIndex) return [];
    const q = el("search-input").value.trim().toLowerCase();
    const country = el("country-select").value;
    const sortBy = el("sort-select").value;

    let items = siteIndex.cases.filter((c) => {
      if (activeFilter === "red" && c.traffic_light !== "red") return false;
      if (activeFilter === "yellow" && c.traffic_light !== "yellow") return false;
      if (activeFilter === "green" && c.traffic_light !== "green") return false;
      if (activeFilter === "gray" && c.traffic_light !== "gray") return false;
      if (activeFilter === "auto_flagged" && (!c.auto_flags || c.auto_flags.length === 0)) return false;
      if (activeFilter === "strong" && c.consensus_level !== "strong_consensus") return false;

      if (country && !(c.countries || []).includes(country)) return false;

      if (q) {
        const hay = `${c.grant_id} ${c.acronym} ${c.title} ${c.coordinator_name} ${c.coordinator_country}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });

    const lightOrder = { red: 0, yellow: 1, green: 2, gray: 3 };
    items = [...items].sort((a, b) => {
      if (sortBy === "gap_desc") return Math.abs(b.allocation_gap_eur) - Math.abs(a.allocation_gap_eur);
      if (sortBy === "ceiling_desc") return b.eu_grant_ceiling_eur - a.eu_grant_ceiling_eur;
      if (sortBy === "audits_desc") return b.total_audits - a.total_audits;
      return (
        (lightOrder[a.traffic_light] ?? 9) - (lightOrder[b.traffic_light] ?? 9) ||
        Math.abs(b.allocation_gap_eur) - Math.abs(a.allocation_gap_eur)
      );
    });
    return items;
  }

  function renderTable() {
    const items = getFilteredCases();
    el("results-count").textContent = `Showing ${items.length} of ${siteIndex.cases.length} pilot grants`;

    const tbody = el("grants-tbody");
    if (!items.length) {
      tbody.innerHTML = `<tr><td colspan="7" class="empty-state">No grants match your current filter.</td></tr>`;
      return;
    }

    tbody.innerHTML = items
      .map((c) => {
        const flagsHtml = (c.auto_flags || [])
          .map((f) => `<span class="badge badge-flag">${escapeHtml(f.replace(/_/g, " "))}</span>`)
          .join("");
        const gapCls = Math.abs(c.allocation_gap_eur) >= 100 ? "gap-nonzero" : "gap-zero";
        return `
          <tr data-grant-id="${escapeHtml(c.grant_id)}">
            <td>
              <span class="${badgeClass(c.traffic_light)}">${escapeHtml(c.consensus_label)}</span>
              ${c.has_official_reply ? `<div><span class="badge badge-flag">Official Reply</span></div>` : ""}
            </td>
            <td>
              <div class="project-name">${escapeHtml(c.acronym)} <span class="project-id">#${escapeHtml(c.grant_id)}</span></div>
              <div class="project-title">${escapeHtml(c.title.slice(0, 120))}${c.title.length > 120 ? "…" : ""}</div>
              <div>${flagsHtml}</div>
            </td>
            <td>
              <div>${escapeHtml(c.coordinator_name || "—")}</div>
              <div class="muted">${escapeHtml(c.coordinator_country || "")} · ${escapeHtml(c.status)}</div>
            </td>
            <td class="num">${fmtEur(c.eu_grant_ceiling_eur)}</td>
            <td class="num ${gapCls}">
              ${fmtEur(c.allocation_gap_eur)}
              <div class="muted">${c.allocation_gap_pct}%</div>
            </td>
            <td class="num">
              <strong>${c.total_audits}</strong>
              <div class="muted">${c.unique_ai_brands} AI brand${c.unique_ai_brands === 1 ? "" : "s"}</div>
            </td>
            <td><button class="btn btn-secondary" type="button">Inspect</button></td>
          </tr>
        `;
      })
      .join("");
  }

  function buildCopyPrompt(bundle) {
    const c = bundle.case;
    const fin = c.financials;
    const today = new Date().toISOString().slice(0, 10);
    const partners = (c.partners || [])
      .slice(0, 20)
      .map((p) => `- ${p.name} (${p.country || "N/A"}) | ${p.role} | endOfParticipation=${p.end_of_participation} | EUR ${p.net_ec_contribution_eur}`)
      .join("\n");

    const template = {
      schema_version: "1.0",
      grant_id: c.grant_id,
      programme: c.programme,
      snapshot_date: c.snapshot_date,
      submitted_at: new Date().toISOString(),
      contributor: { github_handle: "YOUR_GITHUB_USERNAME", submission_method: "web_paste_tool" },
      ai: { brand: "openai", model: "chatgpt-web", prompt_version: "1.0" },
      math_check: {
        eu_grant_ceiling_eur: fin.eu_grant_ceiling_eur,
        sum_partner_allocations_eur: fin.sum_partner_allocations_eur,
        allocation_gap_eur: fin.allocation_gap_eur,
        partner_row_count: fin.partner_row_count,
        verdict: "reproduced",
      },
      assessment: {
        status: "explained | unexplained_anomaly | insufficient_evidence",
        category: "clean_match | associated_partner_zero_eu | coordinator_change_or_insolvency | grant_amendment_or_unused_ceiling | terminated_with_public_reason | unexplained_allocation_gap | unexplained_termination | missing_or_incomplete_data | other_documented_factor",
        confidence: "low | medium | high",
        summary: "80-3500 chars factual summary distinguishing grant ceilings from actual disbursed payments.",
        limitations: "20-1000 chars noting missing public documents or access limitations.",
      },
      sources: [
        { url: c.cordis_url, title: `CORDIS Official Fact Sheet — ${c.acronym}`, source_type: "official_eu", accessed_date: today },
      ],
    };

    return `Audit EU Horizon Europe grant ${c.grant_id} (${c.acronym}) for open-eu-audit.\n` +
      `Official CORDIS URL: ${c.cordis_url}\n` +
      `Ceiling: EUR ${fin.eu_grant_ceiling_eur} | Sum of ${fin.partner_row_count} partners: EUR ${fin.sum_partner_allocations_eur} | Difference: EUR ${fin.allocation_gap_eur} (${fin.allocation_gap_pct}%)\n` +
      `Partners:\n${partners}\n\n` +
      `RULES: Return ONLY valid JSON matching the template below. Be 100% factual (never accuse anyone of fraud/scam/theft). Distinguish grant ceilings from actual payments. Cite real https:// URLs.\n\n` +
      JSON.stringify(template, null, 2);
  }

  async function openCaseModal(grantId) {
    const modal = el("case-modal");
    modal.classList.remove("hidden");
    el("modal-body").innerHTML = `<p class="muted">Loading grant #${escapeHtml(grantId)}...</p>`;

    try {
      const resp = await fetch(`data/cases/${encodeURIComponent(grantId)}.json`);
      const bundle = await resp.json();
      const c = bundle.case;
      const cons = bundle.consensus;
      const fin = c.financials;

      el("modal-badge").className = badgeClass(cons.traffic_light);
      el("modal-badge").textContent = cons.label;
      el("modal-title").textContent = `${c.acronym} (#${c.grant_id})`;
      el("modal-subtitle").textContent = `${c.title} · ${c.status} (${c.start_date} – ${c.end_date})`;

      const newEvHtml =
        cons.new_evidence_urls && cons.new_evidence_urls.length
          ? `<div class="info-box alert-yellow">
               <strong>Disputed — New Official Evidence Found!</strong>
               <p>${escapeHtml(cons.reason)}</p>
               <ul>${cons.new_evidence_urls.map((u) => `<li><a href="${escapeHtml(u)}" target="_blank" rel="noopener">${escapeHtml(u)}</a></li>`).join("")}</ul>
             </div>`
          : "";

      const repliesHtml =
        bundle.replies && bundle.replies.length
          ? bundle.replies
              .map(
                (r) => `<div class="info-box alert-reply">
                  <strong>Official Right of Reply — ${escapeHtml(r.organisation)}</strong>
                  <p>${escapeHtml(r.explanation)}</p>
                  ${r.official_url ? `<a href="${escapeHtml(r.official_url)}" target="_blank" rel="noopener">Official supporting link</a>` : ""}
                </div>`
              )
              .join("")
          : "";

      const partnersRows = (c.partners || [])
        .map(
          (p) => `<tr>
            <td>${escapeHtml(p.name)}</td>
            <td>${escapeHtml(p.country || "—")}</td>
            <td>${escapeHtml(p.role)}</td>
            <td>${p.end_of_participation ? "Ended" : "Active"}</td>
            <td class="num">${fmtEur(p.net_ec_contribution_eur)}</td>
          </tr>`
        )
        .join("");

      const auditsHtml =
        bundle.audits && bundle.audits.length
          ? bundle.audits
              .map(
                (a) => `<div class="audit-card">
                  <div class="audit-head">
                    <div>
                      <strong>@${escapeHtml(a.contributor.github_handle)}</strong>
                      · <span class="badge badge-flag">${escapeHtml(a.ai.brand)} / ${escapeHtml(a.ai.model)}</span>
                    </div>
                    <div>
                      <span class="${badgeClass(a.assessment.status === "explained" ? "green" : a.assessment.status === "unexplained_anomaly" ? "red" : "gray")}">
                        ${escapeHtml(a.assessment.status.replace(/_/g, " "))} · ${escapeHtml(a.assessment.category.replace(/_/g, " "))}
                      </span>
                    </div>
                  </div>
                  <p>${escapeHtml(a.assessment.summary)}</p>
                  <p class="muted"><strong>Limitations:</strong> ${escapeHtml(a.assessment.limitations)}</p>
                  <ul class="audit-sources">
                    ${(a.sources || [])
                      .map(
                        (s) => `<li><a href="${escapeHtml(s.url)}" target="_blank" rel="noopener">${escapeHtml(s.title)}</a> <span class="muted">(${escapeHtml(s.source_type)}, ${escapeHtml(s.accessed_date)})</span></li>`
                      )
                      .join("")}
                  </ul>
                </div>`
              )
              .join("")
          : `<p class="muted">No AI scorecards submitted yet for this grant. Click <strong>Copy AI Prompt</strong> above or run <code>ai_auditor.py</code> to be the first!</p>`;

      el("modal-body").innerHTML = `
        <div class="modal-toolbar">
          <a class="btn btn-secondary" href="${escapeHtml(c.cordis_url)}" target="_blank" rel="noopener">Official CORDIS Page ↗</a>
          <button id="btn-copy-prompt" class="btn btn-primary" type="button">Copy AI Prompt</button>
          <a class="btn btn-secondary" href="https://github.com/VektorError/open-eu-audit/issues/new?template=right-of-reply.yml&title=${encodeURIComponent(`[Right of Reply] Grant ID: ${c.grant_id} (${c.acronym})`)}" target="_blank" rel="noopener">Submit Official Right of Reply ↗</a>
        </div>

        ${repliesHtml}
        ${newEvHtml}

        <div class="info-box">
          <strong>Community Notes Consensus:</strong> ${escapeHtml(cons.label)}<br/>
          <span class="muted">${escapeHtml(cons.reason)} (${cons.unique_contributors} contributor(s), ${cons.unique_ai_brands} AI brand(s))</span>
        </div>

        <div class="math-grid">
          <div class="info-box math-item"><span class="muted">EU Grant Ceiling</span><strong>${fmtEur(fin.eu_grant_ceiling_eur)}</strong></div>
          <div class="info-box math-item"><span class="muted">Sum of ${fin.partner_row_count} Partners</span><strong>${fmtEur(fin.sum_partner_allocations_eur)}</strong></div>
          <div class="info-box math-item"><span class="muted">Arithmetic Difference</span><strong>${fmtEur(fin.allocation_gap_eur)} (${fin.allocation_gap_pct}%)</strong></div>
        </div>

        ${c.auto_screening.notes && c.auto_screening.notes.length ? `<p class="muted"><strong>Automatic notes:</strong> ${escapeHtml(c.auto_screening.notes.join(" · "))}</p>` : ""}

        <h3>Partner Allocations (Official CORDIS Snapshot ${escapeHtml(c.snapshot_date)})</h3>
        <table class="partner-table">
          <thead><tr><th>Organisation</th><th>Country</th><th>Role</th><th>Status</th><th class="num">Net EU Contribution</th></tr></thead>
          <tbody>${partnersRows || `<tr><td colspan="5" class="muted">No partner rows listed in CORDIS.</td></tr>`}</tbody>
        </table>

        <h3>Verified AI Scorecards (${bundle.audits.length})</h3>
        ${auditsHtml}
      `;

      el("btn-copy-prompt").addEventListener("click", async () => {
        const promptText = buildCopyPrompt(bundle);
        try {
          await navigator.clipboard.writeText(promptText);
          el("btn-copy-prompt").textContent = "Copied! Paste into ChatGPT / Claude";
        } catch {
          window.prompt("Copy this prompt:", promptText);
        }
      });
    } catch (err) {
      el("modal-body").innerHTML = `<p class="muted">Could not load grant details: ${escapeHtml(err.message)}</p>`;
    }
  }

  function exportFilteredCsv() {
    const items = getFilteredCases();
    const headers = [
      "grant_id",
      "acronym",
      "traffic_light",
      "consensus_label",
      "eu_grant_ceiling_eur",
      "sum_partner_allocations_eur",
      "allocation_gap_eur",
      "allocation_gap_pct",
      "coordinator_name",
      "coordinator_country",
      "status",
      "total_audits",
      "unique_ai_brands",
      "cordis_url",
    ];
    const esc = (v) => `"${String(v ?? "").replace(/"/g, '""')}"`;
    const rows = [headers.join(","), ...items.map((c) => headers.map((h) => esc(c[h])).join(","))];
    const blob = new Blob([rows.join("\n")], { type: "text/csv;charset=utf-8;" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = `open-eu-audit-${activeFilter}.csv`;
    a.click();
  }

  async function init() {
    try {
      const resp = await fetch("data/site-index.json");
      siteIndex = await resp.json();
    } catch (err) {
      el("grants-tbody").innerHTML = `<tr><td colspan="7" class="empty-state">Could not load site-index.json. Run <code>python scripts/preview_site.py</code> to view locally.</td></tr>`;
      return;
    }

    const s = siteIndex.summary;
    el("stat-total").textContent = s.total_cases;
    el("stat-red").textContent = s.red;
    el("stat-yellow").textContent = s.yellow;
    el("stat-green").textContent = s.green;
    el("stat-gray").textContent = s.gray;
    el("stat-audits").textContent = `${s.total_audits} verified AI scorecard(s)`;
    if (siteIndex.snapshot && siteIndex.snapshot.snapshot_date) {
      el("stat-snapshot").textContent = `CORDIS snapshot ${siteIndex.snapshot.snapshot_date}`;
    }
    el("footer-updated").textContent = `Last rebuilt: ${siteIndex.generated_utc}`;

    const countrySel = el("country-select");
    (s.countries || []).forEach((code) => {
      const opt = document.createElement("option");
      opt.value = code;
      opt.textContent = code;
      countrySel.appendChild(opt);
    });

    document.querySelectorAll(".pill").forEach((btn) => {
      btn.addEventListener("click", () => {
        document.querySelectorAll(".pill").forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
        activeFilter = btn.dataset.filter;
        renderTable();
      });
    });

    el("search-input").addEventListener("input", renderTable);
    el("country-select").addEventListener("change", renderTable);
    el("sort-select").addEventListener("change", renderTable);
    el("btn-export-csv").addEventListener("click", exportFilteredCsv);

    el("grants-tbody").addEventListener("click", (e) => {
      const row = e.target.closest("tr[data-grant-id]");
      if (row) openCaseModal(row.dataset.grantId);
    });

    document.querySelectorAll("[data-close-modal]").forEach((node) => {
      node.addEventListener("click", () => el("case-modal").classList.add("hidden"));
    });
    el("btn-how-ai").addEventListener("click", () => el("ai-modal").classList.remove("hidden"));
    document.querySelectorAll("[data-close-ai]").forEach((node) => {
      node.addEventListener("click", () => el("ai-modal").classList.add("hidden"));
    });
    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape") {
        el("case-modal").classList.add("hidden");
        el("ai-modal").classList.add("hidden");
      }
    });

    renderTable();
  }

  init();
})();
