frappe.pages["eo-documents"].on_page_load = async function (wrapper) {
	const page = frappe.ui.make_app_page({ parent: wrapper, title: "Document Management", single_column: true });
	page.main.addClass("eo-shell");
	const $nav = $('<div class="eo-nav-mount"></div>').appendTo(page.main);
	const $root = $('<main class="eo-container" aria-label="Document Management"></main>').appendTo(page.main);

	const st = { document_type: "", upload_status: "", verification_status: "", search: "", page: 1 };
	let searchTimer = null;

	const opt = (arr, cur, ph) => `<option value="">${EO.esc(ph)}</option>` + arr.map((v) => `<option value="${EO.esc(v)}" ${cur === v ? "selected" : ""}>${EO.esc(v)}</option>`).join("");
	const hasFilters = () => Boolean(st.search || st.document_type || st.upload_status || st.verification_status);

	async function loadRows() {
		$root.find("#dm-tbody").html(EO.skeletonRows(7, 6));
		const res = await EO.api("onboarding.list_documents_overview", { ...st, page_size: 30 });
		const rows = res.items.length
			? res.items.map((d) => `<tr>
				<td class="eo-mono"><a class="eo-link" href="/desk/eo-request-form?name=${encodeURIComponent(d.request_name)}">${EO.esc(d.employee_id || d.request_name)}</a></td>
				<td><strong>${EO.esc(d.employee_name)}</strong><div style="font-size:11.5px;color:#737373;">${EO.esc([d.company, d.branch].filter(Boolean).join(" · "))}</div></td>
				<td><strong>${EO.esc(d.document_type)}</strong><div style="font-size:11.5px;color:#737373;">${EO.esc(d.destination_subfolder || "")} · v${d.version || 1}</div></td>
				<td>${EO.esc(d.stored_file_name || "—")}<div style="font-size:11.5px;color:#737373;">${EO.formatBytes(d.file_size)}</div></td>
				<td>${EO.badge(d.upload_status)}${d.last_error ? `<div style="font-size:11px;color:#9f1239;max-width:200px;">${EO.esc(d.last_error)}</div>` : ""}</td>
				<td>${EO.badge(d.verification_status)}</td>
				<td>${d.google_drive_file_id ? `<div class="eo-actions">
					<button type="button" class="eo-btn eo-btn-xs dm-prev" data-req="${EO.esc(d.request_name)}" data-row="${EO.esc(d.row_name)}" data-fn="${EO.esc(d.stored_file_name)}" data-mt="${EO.esc(d.mime_type)}">Preview</button>
					<a class="eo-btn eo-btn-xs" target="_blank" href="/api/method/employee_onboarding_app.employee_onboarding.api.documents.download_document?request_name=${encodeURIComponent(d.request_name)}&row_name=${encodeURIComponent(d.row_name)}">Download</a>
				</div>` : `<a class="eo-btn eo-btn-xs" href="/desk/eo-request-form?name=${encodeURIComponent(d.request_name)}">Retry</a>`}</td>
			</tr>`).join("")
			: `<tr><td colspan="7" class="eo-empty">No documents match the selected filters.</td></tr>`;

		$root.find("#dm-tbody").html(rows);
		$root.find("#dm-pager").html(`<span>Page <strong>${res.page}</strong> of <strong>${res.total_pages}</strong> (${res.total} references)</span>
			<div class="eo-actions"><button type="button" class="eo-btn eo-btn-sm" id="dm-prev-p" ${res.page <= 1 ? "disabled" : ""}>Previous</button><button type="button" class="eo-btn eo-btn-sm" id="dm-next-p" ${res.page >= res.total_pages ? "disabled" : ""}>Next</button></div>`);
		$root.find("#dm-clear").toggle(hasFilters());
		$root.find("#dm-prev-p").on("click", () => { if (st.page > 1) { st.page--; loadRows(); } });
		$root.find("#dm-next-p").on("click", () => { if (st.page < res.total_pages) { st.page++; loadRows(); } });
		$root.find(".dm-prev").on("click", function () { EO.openPreview({ requestName: $(this).data("req"), rowName: $(this).data("row"), fileName: $(this).data("fn"), mimeType: $(this).data("mt") }); });
	}

	async function render() {
		$root.html(EO.skeletonPage(230, 7));
		const boot = await EO.loadBootstrap(false);
		$nav.html(EO.renderNav("eo-documents", boot));
		const cats = (boot.document_catalog || []).map((d) => d.document_type);

		$root.html(`
			<div class="eo-header">
				<div><h1 class="eo-title">Document Management</h1><p class="eo-subtitle">Google Drive document references — permission-checked preview &amp; download, zero public links.</p></div>
			</div>
			<div class="eo-card">
				<div class="eo-filter-bar" style="grid-template-columns:1.6fr 1fr 1fr 1fr auto;">
					<div class="eo-field"><label>Search</label><input type="text" id="dm-q" value="${EO.esc(st.search)}" placeholder="Name, ID, or filename..."/></div>
					<div class="eo-field"><label>Document Type</label><select id="dm-dt">${opt(cats, st.document_type, "All Categories")}</select></div>
					<div class="eo-field"><label>Upload Status</label><select id="dm-up">${opt(["Uploaded", "Failed", "Pending"], st.upload_status, "All Upload States")}</select></div>
					<div class="eo-field"><label>Verification</label><select id="dm-vr">${opt(["Pending", "Verified", "Rejected"], st.verification_status, "All Verification")}</select></div>
					<button type="button" class="eo-btn eo-btn-ghost" id="dm-clear" style="${hasFilters() ? "" : "display:none;"}">Clear</button>
				</div>
				<div class="eo-table-wrap"><table class="eo-table"><thead><tr><th>Emp ID</th><th>Candidate</th><th>Category</th><th>Drive File</th><th>Upload</th><th>Verification</th><th></th></tr></thead><tbody id="dm-tbody">${EO.skeletonRows(7, 6)}</tbody></table></div>
				<div class="eo-pager" id="dm-pager"></div>
			</div>
		`);
		$root.find("#dm-q").on("input", function () { st.search = $(this).val() || ""; st.page = 1; clearTimeout(searchTimer); searchTimer = setTimeout(loadRows, 260); });
		$root.find("#dm-dt").on("change", function () { st.document_type = $(this).val() || ""; st.page = 1; loadRows(); });
		$root.find("#dm-up").on("change", function () { st.upload_status = $(this).val() || ""; st.page = 1; loadRows(); });
		$root.find("#dm-vr").on("change", function () { st.verification_status = $(this).val() || ""; st.page = 1; loadRows(); });
		$root.find("#dm-clear").on("click", () => {
			st.search = ""; st.document_type = ""; st.upload_status = ""; st.verification_status = ""; st.page = 1;
			$root.find("#dm-q").val(""); $root.find("#dm-dt").val(""); $root.find("#dm-up").val(""); $root.find("#dm-vr").val("");
			loadRows();
		});
		await loadRows();
	}
	wrapper._eoRender = render;
	await render();
};
frappe.pages["eo-documents"].on_page_show = (w) => { if (w._eoRender) w._eoRender(); };
