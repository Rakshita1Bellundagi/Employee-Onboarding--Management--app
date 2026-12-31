frappe.pages["eo-reports"].on_page_load = async function (wrapper) {
	const page = frappe.ui.make_app_page({ parent: wrapper, title: "Onboarding Reports", single_column: true });
	page.main.addClass("eo-shell");
	const $nav = $('<div class="eo-nav-mount"></div>').appendTo(page.main);
	const $root = $('<main class="eo-container" aria-label="Onboarding Reports"></main>').appendTo(page.main);
	let active = "onboarding_status";

	async function render() {
		const boot = await EO.loadBootstrap();
		$nav.html(EO.renderNav("eo-reports", boot));
		const p = boot.permissions || {};
		const reports = [
			{ id: "onboarding_status", label: "Onboarding Status", show: true },
			{ id: "pending_hr", label: "Pending HR Verification", show: true },
			{ id: "branch_wise", label: "Branch-wise Summary", show: true },
			{ id: "id_allocation", label: "ID Allocation", show: true },
			{ id: "document_completion", label: "Document Completion", show: true },
			{ id: "integration_errors", label: "Integration Errors", show: Boolean(p.can_view_integration_logs) },
		].filter((r) => r.show);

		const res = await EO.api("onboarding.run_report", { report_name: active });
		const cols = res.columns || [];
		const rows = res.rows || [];

		const head = cols.map((c) => `<th>${EO.esc(c.replace(/_/g, " ").replace(/\b\w/g, (m) => m.toUpperCase()))}</th>`).join("");
		const body = rows.length
			? rows.map((r) => `<tr>${cols.map((c) => `<td>${EO.esc(r[c] == null ? "—" : r[c])}</td>`).join("")}</tr>`).join("")
			: `<tr><td colspan="${cols.length}" class="eo-empty">No records found for this report.</td></tr>`;

		$root.html(`
			<div class="eo-header"><div><h1 class="eo-title">Reports</h1><p class="eo-subtitle">All 6 PRD operational, document, allocation, and integration reports (permission-scoped).</p></div>
			<div class="eo-actions"><button type="button" class="eo-btn" id="rp-csv">Export CSV</button></div></div>
			<div class="eo-card">
				<div class="eo-tabs">${reports.map((r) => `<button type="button" class="eo-tab ${active === r.id ? "active" : ""}" data-r="${r.id}">${EO.esc(r.label)}</button>`).join("")}</div>
				<div class="eo-card-title"><span>${EO.esc(res.title)}</span><span class="eo-badge eo-badge-neutral">${rows.length} row(s)</span></div>
				<div class="eo-table-wrap eo-scroll-table"><table class="eo-table"><thead><tr>${head}</tr></thead><tbody>${body}</tbody></table></div>
			</div>
		`);
		$root.find(".eo-tab").on("click", function () { active = $(this).data("r"); render(); });
		$root.find("#rp-csv").on("click", () => {
			const csv = [cols.join(","), ...rows.map((r) => cols.map((c) => `"${String(r[c] == null ? "" : r[c]).replace(/"/g, '""')}"`).join(","))].join("\n");
			const a = document.createElement("a");
			a.href = URL.createObjectURL(new Blob([csv], { type: "text/csv;charset=utf-8;" }));
			a.download = `${active}.csv`;
			a.click();
		});
	}
	wrapper._eoRender = render;
	await render();
};
frappe.pages["eo-reports"].on_page_show = (w) => { if (w._eoRender) w._eoRender(); };
