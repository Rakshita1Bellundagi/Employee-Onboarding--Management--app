frappe.pages["eo-requests"].on_page_load = async function (wrapper) {
	const page = frappe.ui.make_app_page({ parent: wrapper, title: "Onboarding Requests", single_column: true });
	page.main.addClass("eo-shell");
	const $nav = $('<div class="eo-nav-mount"></div>').appendTo(page.main);
	const $root = $('<main class="eo-container" aria-label="Onboarding Requests"></main>').appendTo(page.main);
	const TABS = ["", "Employee ID Pending", "Employee ID Allocated", "Draft – Details Pending", "Submitted for HR Verification", "HR Verification in Progress", "Clarification Required", "Verified – Ready for Approval", "Employee Created", "Rejected"];
	const st = { status: EO.getParam("status") || "", company: "", division: "", branch: "", department: "", search: "", page: 1 };
	let boot = null, searchTimer = null;

	function branchesFor(company) {
		const m = (boot && boot.masters) || {};
		const cmap = m.company_branch_map || {};
		if (company && Array.isArray(cmap[company]) && cmap[company].length) return cmap[company];
		return m.branches || [];
	}

	function opt(arr, cur, ph) {
		return `<option value="">${EO.esc(ph)}</option>` + (arr || []).map((v) => {
			const val = typeof v === "string" ? v : v.name;
			return `<option value="${EO.esc(val)}" ${cur === val ? "selected" : ""}>${EO.esc(val)}</option>`;
		}).join("");
	}

	function hasActiveFilters() {
		return Boolean(st.search || st.company || st.division || st.branch || st.department);
	}

	async function loadRows() {
		const p = (boot && boot.permissions) || {};
		$root.find("#rq-tbody").html(EO.skeletonRows(7, 6));
		const data = await EO.api("onboarding.list_requests", { ...st, page_size: 20 });
		const rows = data.items.length ? data.items.map((r) => `<tr>
			<td class="eo-mono">${EO.esc(r.employee_id || "—")}</td>
			<td><a class="eo-link" href="/desk/eo-request-form?name=${encodeURIComponent(r.name)}"><strong>${EO.esc(r.employee_name)}</strong></a><div style="font-size:11.5px;color:#737373;">${EO.esc(r.name)}</div></td>
			<td>${EO.esc(r.company)}<div style="font-size:11.5px;color:#737373;">${EO.esc([r.branch, r.department].filter(Boolean).join(" · "))}</div></td>
			<td>${EO.formatDate(r.date_of_joining)}</td>
			<td>${EO.badge(r.status)}</td>
			<td>${r.created_employee ? (p.is_hr ? `<a class="eo-link eo-mono" href="/desk/employee/${encodeURIComponent(r.created_employee)}">${EO.esc(r.created_employee)}</a>` : `<span class="eo-mono">${EO.esc(r.created_employee)}</span>`) : "—"}</td>
			<td><div class="eo-actions">
				<a class="eo-btn eo-btn-sm" href="/desk/eo-request-form?name=${encodeURIComponent(r.name)}">${p.is_hr ? "Review" : "Open"}</a>
				${p.can_delete && r.status !== "Employee Created" ? `<button type="button" class="eo-btn eo-btn-sm eo-btn-danger eo-del" data-name="${EO.esc(r.name)}">Delete</button>` : ""}
			</div></td>
		</tr>`).join("") : `<tr><td colspan="7" class="eo-empty">No onboarding requests match the selected filters.</td></tr>`;

		$root.find("#rq-tbody").html(rows);
		$root.find("#rq-pager").html(`<span>Page <strong>${data.page}</strong> of <strong>${data.total_pages}</strong> (${data.total} total)</span>
			<div class="eo-actions"><button type="button" class="eo-btn eo-btn-sm" id="rq-prev" ${data.page <= 1 ? "disabled" : ""}>Previous</button><button type="button" class="eo-btn eo-btn-sm" id="rq-next" ${data.page >= data.total_pages ? "disabled" : ""}>Next</button></div>`);
		$root.find("#rq-clear").toggle(hasActiveFilters());

		$root.find("#rq-prev").on("click", () => { if (st.page > 1) { st.page--; loadRows(); } });
		$root.find("#rq-next").on("click", () => { if (st.page < data.total_pages) { st.page++; loadRows(); } });
		$root.find(".eo-del").on("click", async function () {
			const name = $(this).data("name");
			if (!(await EO.confirm({ title: "Delete Request", message: `Delete '${name}'? Files already uploaded remain preserved in Google Drive.`, primaryLabel: "Delete", isDanger: true }))) return;
			await EO.api("onboarding.delete_request", { request_name: name }, { freeze: true });
			frappe.show_alert({ message: __("Deleted."), indicator: "green" });
			loadRows();
		});
	}

	async function render() {
		if (!boot) $root.html(EO.skeletonPage(220, 7));
		boot = await EO.loadBootstrap(false);
		$nav.html(EO.renderNav("eo-requests", boot));
		const p = boot.permissions || {}; const m = boot.masters || {};
		const brs = branchesFor(st.company);
		const showOrgFilters = !p.is_branch_only || (m.companies || []).length > 1 || (m.branches || []).length > 1;
		const scopeTag = !showOrgFilters
			? `<div style="font-size:12.5px;color:var(--eo-muted);font-weight:600;margin-bottom:12px;">Showing requests for your assigned branch: <strong>${EO.esc([...(m.companies || []), ...(m.branches || [])].join(" · "))}</strong></div>`
			: "";

		$root.html(`
			<div class="eo-header"><div><h1 class="eo-title">${p.is_branch_only ? "Branch Onboarding Requests" : "Onboarding Requests"}</h1><p class="eo-subtitle">Filter, review, and manage onboarding requests within your authorised scope.</p></div>
			<div class="eo-actions">${p.can_create ? `<a href="/desk/eo-request-form?new=1" class="eo-btn eo-btn-primary">+ New Onboarding</a>` : ""}</div></div>
			<div class="eo-card">
				<div class="eo-tabs">${TABS.map((t) => `<button type="button" class="eo-tab ${st.status === t ? "active" : ""}" data-status="${EO.esc(t)}">${EO.esc(t || "All")}</button>`).join("")}</div>
				${scopeTag}
				<div class="eo-filter-bar" style="${showOrgFilters ? "grid-template-columns:1.6fr repeat(4, minmax(130px, 1fr)) auto;" : "grid-template-columns:2fr 1fr auto;"}">
					<div class="eo-field"><label>Search</label><input type="text" id="rq-q" value="${EO.esc(st.search)}" placeholder="Name, ID, or ref..."/></div>
					${showOrgFilters ? `
						<div class="eo-field"><label>Company</label><select id="rq-c">${opt(m.companies, st.company, "All Companies")}</select></div>
						<div class="eo-field"><label>Division</label><select id="rq-d">${opt(m.divisions, st.division, "All Divisions")}</select></div>
						<div class="eo-field"><label>Branch</label><select id="rq-b">${opt(brs, st.branch, "All Branches")}</select></div>
					` : ""}
					<div class="eo-field"><label>Department</label><select id="rq-dp">${opt(m.departments, st.department, "All Depts")}</select></div>
					<button type="button" class="eo-btn eo-btn-ghost" id="rq-clear" style="${hasActiveFilters() ? "" : "display:none;"}">Clear</button>
				</div>
				<div class="eo-table-wrap"><table class="eo-table"><thead><tr><th>Emp ID</th><th>Candidate</th><th>Company / Branch / Dept</th><th>DOJ</th><th>Status</th><th>Employee</th><th></th></tr></thead><tbody id="rq-tbody">${EO.skeletonRows(7, 6)}</tbody></table></div>
				<div class="eo-pager" id="rq-pager"></div>
			</div>
		`);

		$root.find(".eo-tab").on("click", function () {
			st.status = $(this).data("status") || "";
			st.page = 1;
			$root.find(".eo-tab").removeClass("active");
			$(this).addClass("active");
			loadRows();
		});
		$root.find("#rq-q").on("input", function () {
			st.search = $(this).val() || "";
			st.page = 1;
			clearTimeout(searchTimer);
			searchTimer = setTimeout(loadRows, 260);
		});
		$root.find("#rq-c").on("change", function () {
			st.company = $(this).val() || "";
			const nextBrs = branchesFor(st.company);
			if (st.branch && !nextBrs.includes(st.branch)) st.branch = "";
			$root.find("#rq-b").html(opt(nextBrs, st.branch, "All Branches"));
			st.page = 1;
			loadRows();
		});
		$root.find("#rq-d").on("change", function () {
			st.division = $(this).val() || "";
			if (st.division) {
				const divObj = (m.divisions || []).find((x) => x.name === st.division);
				if (divObj && divObj.company && (m.companies || []).includes(divObj.company)) {
					st.company = divObj.company;
					$root.find("#rq-c").val(st.company);
					const nextBrs = branchesFor(st.company);
					if (st.branch && !nextBrs.includes(st.branch)) st.branch = "";
					$root.find("#rq-b").html(opt(nextBrs, st.branch, "All Branches"));
				}
			}
			st.page = 1;
			loadRows();
		});
		$root.find("#rq-b").on("change", function () { st.branch = $(this).val() || ""; st.page = 1; loadRows(); });
		$root.find("#rq-dp").on("change", function () { st.department = $(this).val() || ""; st.page = 1; loadRows(); });
		$root.find("#rq-clear").on("click", () => {
			st.search = ""; st.company = ""; st.division = ""; st.branch = ""; st.department = ""; st.page = 1;
			$root.find("#rq-q").val("");
			$root.find("#rq-c").val("");
			$root.find("#rq-d").val("");
			$root.find("#rq-b").html(opt(branchesFor(""), "", "All Branches"));
			$root.find("#rq-dp").val("");
			loadRows();
		});

		await loadRows();
	}
	wrapper._eoRender = render;
	await render();
};
frappe.pages["eo-requests"].on_page_show = (w) => { if (w._eoRender) w._eoRender(); };
