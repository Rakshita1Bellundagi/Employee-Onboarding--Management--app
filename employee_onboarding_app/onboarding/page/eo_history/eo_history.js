frappe.pages["eo-history"].on_page_load = async function (wrapper) {
	const page = frappe.ui.make_app_page({ parent: wrapper, title: "Onboarding History", single_column: true });
	page.main.addClass("eo-shell");
	const $nav = $('<div class="eo-nav-mount"></div>').appendTo(page.main);
	const $root = $('<main class="eo-container" aria-label="Onboarding History"></main>').appendTo(page.main);

	let tab = "workflow";
	let search = EO.getParam("request") || "";
	let actionFilter = "";
	let searchTimer = null;

	const ACTIONS = [
		"Create Request", "Allocate ID", "Submit", "Start Verification",
		"Document Verified", "Document Rejected", "Complete Verification",
		"Return for Correction", "Reject", "Approve & Create Employee",
		"Reveal Sensitive Field", "Delete Request",
	];

	async function loadRows() {
		$root.find("#hs-tbody").html(EO.skeletonRows(tab === "workflow" ? 6 : 7, 6));
		if (tab === "workflow") {
			const rows = await EO.api("onboarding.list_approval_logs", { action: actionFilter, search, limit: 200 });
			const html = (rows || []).length
				? rows.map((l) => `<tr>
					<td style="font-size:12px;white-space:nowrap;">${EO.esc(l.action_timestamp ? frappe.datetime.str_to_user(l.action_timestamp) : "—")}</td>
					<td><strong>${EO.esc(l.action)}</strong>${l.related_document_reference ? `<div style="font-size:11.5px;color:#737373;">${EO.esc(l.related_document_reference)}</div>` : ""}</td>
					<td>${l.onboarding_request ? `<a class="eo-link eo-mono" href="/desk/eo-request-form?name=${encodeURIComponent(l.onboarding_request)}">${EO.esc(l.onboarding_request)}</a>` : "—"}</td>
					<td>${EO.esc(l.previous_status || "—")} → ${EO.esc(l.new_status || "—")}</td>
					<td>${EO.esc(l.action_by || "—")}</td>
					<td>${EO.esc(l.remarks || l.reason || "")}${l.related_employee ? ` <a class="eo-link eo-mono" href="/desk/employee/${encodeURIComponent(l.related_employee)}">${EO.esc(l.related_employee)}</a>` : ""}</td>
				</tr>`).join("")
				: `<tr><td colspan="6" class="eo-empty">No workflow history matches the current filters.</td></tr>`;
			$root.find("#hs-thead").html("<tr><th>When</th><th>Action</th><th>Request</th><th>Transition</th><th>Actor</th><th>Notes</th></tr>");
			$root.find("#hs-tbody").html(html);
		} else {
			const rows = await EO.api("employee_id.list_allocation_logs", { limit: 200 });
			const q = search.trim().toLowerCase();
			const filtered = q
				? (rows || []).filter((r) => [r.employee_id, r.division, r.onboarding_request, r.allocated_by, r.reason].some((v) => String(v || "").toLowerCase().includes(q)))
				: (rows || []);
			const html = filtered.length
				? filtered.map((r) => `<tr>
					<td style="font-size:12px;white-space:nowrap;">${EO.esc(r.allocation_timestamp ? frappe.datetime.str_to_user(r.allocation_timestamp) : "—")}</td>
					<td class="eo-mono"><strong>${EO.esc(r.employee_id)}</strong></td>
					<td>${EO.esc(r.division || "—")}</td>
					<td>${r.onboarding_request ? `<a class="eo-link eo-mono" href="/desk/eo-request-form?name=${encodeURIComponent(r.onboarding_request)}">${EO.esc(r.onboarding_request)}</a>` : "—"}</td>
					<td>${EO.badge(r.allocation_status)}</td>
					<td>${EO.esc(r.allocated_by || "—")}</td>
					<td>${EO.esc(r.reason || "")}</td>
				</tr>`).join("")
				: `<tr><td colspan="7" class="eo-empty">No Employee ID allocation history found.</td></tr>`;
			$root.find("#hs-thead").html("<tr><th>When</th><th>Employee ID</th><th>Division</th><th>Request</th><th>Status</th><th>Allocated By</th><th>Reason</th></tr>");
			$root.find("#hs-tbody").html(html);
		}
		$root.find("#hs-clear").toggle(Boolean(search || actionFilter));
		$root.find("#hs-act-wrap").toggle(tab === "workflow");
	}

	async function render() {
		$root.html(EO.skeletonPage(160, 6));
		const boot = await EO.loadBootstrap(false);
		$nav.html(EO.renderNav("eo-history", boot));
		const actOpts = `<option value="">All Actions</option>` + ACTIONS.map((a) => `<option value="${EO.esc(a)}" ${actionFilter === a ? "selected" : ""}>${EO.esc(a)}</option>`).join("");

		$root.html(`
			<div class="eo-header">
				<div>
					<h1 class="eo-title">History</h1>
					<p class="eo-subtitle">Immutable audit trail for onboarding workflow actions, document checks, and Employee ID allocations.</p>
				</div>
			</div>
			<div class="eo-card">
				<div class="eo-tabs">
					<button type="button" class="eo-tab ${tab === "workflow" ? "active" : ""}" data-t="workflow">Workflow Audit</button>
					<button type="button" class="eo-tab ${tab === "ids" ? "active" : ""}" data-t="ids">ID Allocation History</button>
				</div>
				<div style="display:flex;gap:10px;margin-bottom:16px;flex-wrap:wrap;align-items:center;">
					<input type="text" id="hs-q" value="${EO.esc(search)}" placeholder="Search request, actor, employee ID, or notes..." style="flex:1;min-width:240px;max-width:440px;min-height:38px;padding:6px 12px;border:1px solid #a8a8a8;border-radius:8px;font-size:13.5px;"/>
					<div id="hs-act-wrap" style="${tab === "workflow" ? "" : "display:none;"}">
						<select id="hs-act" style="min-height:38px;padding:6px 12px;border:1px solid #a8a8a8;border-radius:8px;font-size:13.5px;">${actOpts}</select>
					</div>
					<button type="button" class="eo-btn eo-btn-ghost" id="hs-clear" style="${search || actionFilter ? "" : "display:none;"}">Clear</button>
				</div>
				<div class="eo-table-wrap"><table class="eo-table"><thead id="hs-thead"></thead><tbody id="hs-tbody">${EO.skeletonRows(6, 6)}</tbody></table></div>
			</div>
		`);
		$root.find(".eo-tab").on("click", function () {
			tab = $(this).data("t");
			$root.find(".eo-tab").removeClass("active");
			$(this).addClass("active");
			loadRows();
		});
		$root.find("#hs-q").on("input", function () { search = $(this).val() || ""; clearTimeout(searchTimer); searchTimer = setTimeout(loadRows, 260); });
		$root.find("#hs-act").on("change", function () { actionFilter = $(this).val() || ""; loadRows(); });
		$root.find("#hs-clear").on("click", () => { search = ""; actionFilter = ""; $root.find("#hs-q").val(""); $root.find("#hs-act").val(""); loadRows(); });
		await loadRows();
	}

	wrapper._eoRender = render;
	await render();
};
frappe.pages["eo-history"].on_page_show = (w) => { if (w._eoRender) w._eoRender(); };
