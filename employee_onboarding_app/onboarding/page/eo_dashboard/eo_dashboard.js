frappe.pages["eo-dashboard"].on_page_load = async function (wrapper) {
	const page = frappe.ui.make_app_page({ parent: wrapper, title: "Onboarding Dashboard", single_column: true });
	page.main.addClass("eo-shell");
	const $nav = $('<div class="eo-nav-mount"></div>').appendTo(page.main);
	const $root = $('<main class="eo-container" aria-label="Employee Onboarding Dashboard"></main>').appendTo(page.main);

	let hrTab = "";
	let creTab = "";
	let bottomTab = "branches";

	function actionLabel(status, isHr, canAlloc) {
		if (status === "Clarification Required") return isHr ? "View" : "Fix & Resubmit";
		if (status === "Employee ID Pending") return canAlloc ? "Allocate ID" : "Open Draft";
		if (status === "Employee ID Allocated" || status === "Draft – Details Pending") return isHr ? "Open" : "Continue Draft";
		if (status === "Submitted for HR Verification" || status === "HR Verification in Progress") return isHr ? "Review" : "View Status";
		if (status === "Verified – Ready for Approval") return canAlloc ? "Approve" : "View";
		return "View";
	}

	function queueTable(rows, emptyMsg, isHr, canAlloc, showBranch = true, showRemarks = false) {
		if (!rows || !rows.length) {
			return `<div class="eo-queue-scroll eo-queue-empty"><div class="eo-empty">${EO.esc(emptyMsg)}</div></div>`;
		}
		const hasRemarks = showRemarks || rows.some((r) => String(r.clarification_remarks || "").trim() && r.status === "Clarification Required");
		return `<div class="eo-table-wrap eo-scroll-table eo-queue-scroll"><table class="eo-table">
			<thead><tr>
				<th>Employee</th>
				${showBranch ? "<th>Branch</th>" : ""}
				<th>Employee ID</th>
				<th>Status</th>
				${hasRemarks ? "<th>HR Remarks</th>" : ""}
				<th></th>
			</tr></thead>
			<tbody>${rows.map((r) => `<tr>
				<td><strong>${EO.esc(r.employee_name || "Unnamed")}</strong><div style="font-size:11.5px;color:#737373;">${EO.esc(r.name)}</div></td>
				${showBranch ? `<td>${EO.esc(r.branch || "—")}<div style="font-size:11.5px;color:#737373;">${EO.esc(r.company || "")}</div></td>` : ""}
				<td class="eo-mono">${EO.esc(r.employee_id || "Pending")}</td>
				<td>${EO.badge(r.status)}</td>
				${hasRemarks ? `<td style="max-width:280px;white-space:normal;font-size:12.5px;color:${r.clarification_remarks ? "#78350f" : "#737373"};font-weight:${r.clarification_remarks ? "600" : "500"};">${EO.esc(r.clarification_remarks || "—")}</td>` : ""}
				<td style="text-align:right;"><a class="eo-btn eo-btn-sm ${r.status === "Clarification Required" && !isHr ? "eo-btn-primary" : ""}" href="/desk/eo-request-form?name=${encodeURIComponent(r.name)}" aria-label="${EO.esc(actionLabel(r.status, isHr, canAlloc))} ${EO.esc(r.employee_name || r.name)}">${EO.esc(actionLabel(r.status, isHr, canAlloc))}</a></td>
			</tr>`).join("")}</tbody>
		</table></div>`;
	}

	function pickDefaultHrTab(c, canAlloc) {
		if (canAlloc && (c.id_pending || 0) > 0) return "id";
		if ((c.pending_review || 0) > 0) return "review";
		if ((c.verified || 0) > 0) return "approve";
		if ((c.clarification || 0) > 0) return "clarification";
		return canAlloc ? "id" : "review";
	}

	function pickDefaultCreTab(c) {
		if ((c.clarification || 0) > 0) return "action";
		if ((c.draft || 0) > 0) return "drafts";
		if ((c.pending_hr || 0) + (c.verified || 0) > 0) return "with_hr";
		return "all";
	}

	async function render() {
		page.set_title("Onboarding Dashboard");
		frappe.utils.set_title("Onboarding Dashboard");
		EO.ensurePageA11yAndSeo("Onboarding Dashboard", "Role-based onboarding dashboard for Anusharan Group HR and branch teams.");
		// Reserve layout geometry immediately to prevent Cumulative Layout Shift (CLS)
		$root.html(`
			<div class="eo-header" aria-busy="true">
				<div><div class="eo-skel" style="width:200px;height:32px;margin-bottom:8px;"></div><div class="eo-skel" style="width:300px;height:18px;"></div></div>
				<div class="eo-skel" style="width:150px;height:38px;"></div>
			</div>
			<div class="eo-kpi-strip-4" style="min-height:110px;">
				<div class="eo-kpi-cell"><div class="eo-skel" style="height:64px;"></div></div>
				<div class="eo-kpi-cell"><div class="eo-skel" style="height:64px;"></div></div>
				<div class="eo-kpi-cell"><div class="eo-skel" style="height:64px;"></div></div>
				<div class="eo-kpi-cell"><div class="eo-skel" style="height:64px;"></div></div>
			</div>
			<div class="eo-card" style="min-height:280px;"><div class="eo-skel" style="height:220px;"></div></div>
		`);

		const [boot, data] = await Promise.all([EO.loadBootstrap(false), EO.api("onboarding.get_dashboard")]);
		const p = boot.permissions || {};
		const c = data.cards || {};
		$nav.html(EO.renderNav("eo-dashboard", boot));

		if (!p.is_hr) {
			renderCRE(boot, data, p, c);
		} else {
			renderHR(boot, data, p, c);
		}
		setTimeout(() => EO.patchDeskA11yAndSeo(), 100);
	}

	function renderCRE(boot, data, p, c) {
		if (!creTab) creTab = pickDefaultCreTab(c);
		const withHrCount = (c.pending_hr || 0) + (c.verified || 0);
		const branchLabel = (boot.scope && boot.scope.branches && boot.scope.branches.length)
			? boot.scope.branches.join(", ")
			: "your branch";

		const tabs = {
			action: {
				label: "Action Needed",
				count: c.clarification || 0,
				tone: (c.clarification || 0) > 0 ? "is-pulse" : "",
				rows: data.clarification_queue || [],
				empty: "Nothing returned for correction right now.",
			},
			drafts: {
				label: "Drafts",
				count: c.draft || 0,
				tone: "",
				rows: data.my_drafts_queue || [],
				empty: "No saved drafts. Click '+ New Onboarding' to start.",
			},
			with_hr: {
				label: "With HR",
				count: withHrCount,
				tone: withHrCount > 0 ? "is-info" : "",
				rows: data.with_hr_queue || [],
				empty: "No requests currently waiting on HR.",
			},
			all: {
				label: "All",
				count: c.total || 0,
				tone: "",
				rows: data.recent_requests || [],
				empty: "No onboarding requests yet for your branch.",
			},
		};
		const cur = tabs[creTab] || tabs.all;

		$root.html(`
			<div class="eo-header">
				<div>
					<h1 class="eo-title">My Onboarding</h1>
					<p class="eo-subtitle">Onboarding requests for <strong>${EO.esc(branchLabel)}</strong>. Follow the 3 steps below.</p>
				</div>
				<div class="eo-actions">
					<a href="/desk/eo-request-form" class="eo-btn eo-btn-primary">+ New Onboarding</a>
				</div>
			</div>

			${!boot.drive_configured ? `<div class="eo-alert eo-alert-warning"><strong>Document uploads are currently paused.</strong> Please contact your administrator to connect Google Drive.</div>` : ""}

			<div class="eo-flow-strip">
				<div class="eo-flow-item">
					<span class="eo-flow-num">1</span>
					<div><div class="eo-flow-title">Fill Form &amp; Upload Docs</div><div class="eo-flow-desc">Save candidate details and upload clear PDF/JPG/PNG files.</div></div>
				</div>
				<div class="eo-flow-item">
					<span class="eo-flow-num">2</span>
					<div><div class="eo-flow-title">HR Review</div><div class="eo-flow-desc">HR checks details &amp; documents, or sends back remarks to fix.</div></div>
				</div>
				<div class="eo-flow-item">
					<span class="eo-flow-num">3</span>
					<div><div class="eo-flow-title">Employee Created</div><div class="eo-flow-desc">Once approved, the employee record is automatically ready.</div></div>
				</div>
			</div>

			<div class="eo-kpi-strip-4">
				<button type="button" class="eo-kpi-btn ${creTab === "action" ? "is-active" : ""}" data-cre-tab="action">
					<div class="eo-kpi-label">Action Needed</div>
					<div class="eo-kpi-value" style="${(c.clarification || 0) > 0 ? "color:var(--eo-warning);" : ""}">${c.clarification || 0}</div>
					<div class="eo-kpi-hint">Returned by HR to fix</div>
				</button>
				<button type="button" class="eo-kpi-btn ${creTab === "drafts" ? "is-active" : ""}" data-cre-tab="drafts">
					<div class="eo-kpi-label">Drafts</div>
					<div class="eo-kpi-value">${c.draft || 0}</div>
					<div class="eo-kpi-hint">Not submitted yet</div>
				</button>
				<button type="button" class="eo-kpi-btn ${creTab === "with_hr" ? "is-active" : ""}" data-cre-tab="with_hr">
					<div class="eo-kpi-label">With HR</div>
					<div class="eo-kpi-value" style="${withHrCount > 0 ? "color:var(--eo-info);" : ""}">${withHrCount}</div>
					<div class="eo-kpi-hint">Under review / approval</div>
				</button>
				<button type="button" class="eo-kpi-btn" data-cre-go="/desk/eo-requests?status=${encodeURIComponent("Employee Created")}">
					<div class="eo-kpi-label">Employees Created</div>
					<div class="eo-kpi-value" style="color:var(--eo-success);">${c.created || 0}</div>
					<div class="eo-kpi-hint">Completed onboardings</div>
				</button>
			</div>

			<div class="eo-card">
				<div class="eo-card-title">
					<span>My Branch Requests</span>
					<a href="/desk/eo-requests" class="eo-link" style="font-size:12.5px;">View all</a>
				</div>
				<div class="eo-tabs" role="tablist" aria-label="Branch request filters">
					${Object.entries(tabs).map(([k, t]) => `
						<button type="button" role="tab" aria-selected="${k === creTab ? "true" : "false"}" class="eo-tab ${k === creTab ? "active" : ""}" data-cre-tab="${k}">
							${EO.esc(t.label)}<span class="eo-tab-count ${t.tone}">${t.count}</span>
						</button>`).join("")}
				</div>
				${queueTable(cur.rows, cur.empty, false, false, false, creTab === "action")}
			</div>
		`);

		$root.find("[data-cre-tab]").on("click", function () { creTab = $(this).data("cre-tab"); renderCRE(boot, data, p, c); });
		$root.find("[data-cre-go]").on("click", function () { window.location.href = $(this).data("cre-go"); });
	}

	function renderHR(boot, data, p, c) {
		if (!hrTab) hrTab = pickDefaultHrTab(c, p.can_allocate_id);

		const tabs = {
			...(p.can_allocate_id ? {
				id: {
					label: "Needs ID",
					count: c.id_pending || 0,
					tone: (c.id_pending || 0) > 0 ? "is-pulse" : "",
					rows: data.pending_id_queue || [],
					empty: "All submitted requests already have an Employee ID.",
				},
			} : {}),
			review: {
				label: "To Verify",
				count: c.pending_review || 0,
				tone: (c.pending_review || 0) > 0 ? "is-pulse" : "",
				rows: data.pending_review_queue || [],
				empty: "No requests waiting for HR verification.",
			},
			approve: {
				label: "Ready to Approve",
				count: c.verified || 0,
				tone: (c.verified || 0) > 0 ? "is-pulse" : "",
				rows: data.ready_to_approve_queue || [],
				empty: "No verified requests waiting for final approval.",
			},
			clarification: {
				label: "Sent Back",
				count: c.clarification || 0,
				tone: "",
				rows: data.clarification_queue || [],
				empty: "No requests currently waiting on branch corrections.",
			},
			all: {
				label: "All Recent",
				count: c.total || 0,
				tone: "",
				rows: data.recent_requests || [],
				empty: "No onboarding requests created yet.",
			},
		};
		const cur = tabs[hrTab] || tabs.review || tabs.all;

		const createdRows = (data.recent_created || []).length
			? `<div class="eo-table-wrap eo-scroll-table eo-sub-scroll"><table class="eo-table">
				<thead><tr><th>Emp ID</th><th>Employee</th><th>Branch</th><th></th></tr></thead>
				<tbody>${data.recent_created.map((r) => `<tr>
					<td class="eo-mono"><a class="eo-link" href="/desk/employee/${encodeURIComponent(r.employee_id || r.name)}">${EO.esc(r.employee_id || "—")}</a></td>
					<td><strong>${EO.esc(r.employee_name)}</strong></td>
					<td>${EO.esc(r.branch || "—")}</td>
					<td style="text-align:right;white-space:nowrap;"><a class="eo-btn eo-btn-xs" href="/desk/employee/${encodeURIComponent(r.employee_id || r.name)}">View</a></td>
				</tr>`).join("")}</tbody>
			</table></div>`
			: `<div class="eo-sub-scroll eo-queue-empty"><div class="eo-empty">No employees created via onboarding yet.</div></div>`;

		const branchBody = (data.branch_summary || []).length
			? `<div class="eo-table-wrap eo-scroll-table eo-sub-scroll"><table class="eo-table">
				<thead><tr><th>Branch</th><th style="text-align:right;">Total</th><th style="text-align:right;">Created</th></tr></thead>
				<tbody>${data.branch_summary.map((r) => `<tr>
					<td><strong>${EO.esc(r.branch || "—")}</strong><div style="font-size:11.5px;color:#737373;">${EO.esc(r.company || "")}</div></td>
					<td class="eo-mono" style="text-align:right;">${r.total}</td>
					<td class="eo-mono" style="text-align:right;">${r.created}</td>
				</tr>`).join("")}</tbody>
			</table></div>`
			: `<div class="eo-sub-scroll eo-queue-empty"><div class="eo-empty">No branch requests yet.</div></div>`;

		const activityBody = (data.recent_activity || []).length
			? `<div class="eo-table-wrap eo-scroll-table eo-sub-scroll"><table class="eo-table">
				<thead><tr><th>When</th><th>Action</th><th>Request</th><th>By</th></tr></thead>
				<tbody>${data.recent_activity.map((a) => `<tr>
					<td style="font-size:12px;white-space:nowrap;">${EO.esc(a.action_timestamp ? frappe.datetime.str_to_user(a.action_timestamp) : "—")}</td>
					<td><strong>${EO.esc(a.action)}</strong></td>
					<td>${a.onboarding_request ? `<a class="eo-link eo-mono" href="/desk/eo-request-form?name=${encodeURIComponent(a.onboarding_request)}">${EO.esc(a.onboarding_request)}</a>` : "—"}</td>
					<td>${EO.esc((a.action_by || "—").split("@")[0])}</td>
				</tr>`).join("")}</tbody>
			</table></div>`
			: `<div class="eo-sub-scroll eo-queue-empty"><div class="eo-empty">No recent activity yet.</div></div>`;

		$root.html(`
			<div class="eo-header">
				<div>
					<h1 class="eo-title">Dashboard</h1>
					<p class="eo-subtitle">See what needs your review, approval, or Employee ID allocation across all branches.</p>
				</div>
				<div class="eo-actions">
					${p.can_create ? `<a href="/desk/eo-request-form" class="eo-btn eo-btn-primary">+ New Onboarding</a>` : `<a href="/desk/eo-hr-verification" class="eo-btn eo-btn-primary">Open Verification Queue</a>`}
				</div>
			</div>

			${!boot.drive_configured ? `<div class="eo-alert eo-alert-warning"><strong>Google Drive not connected.</strong> ${p.can_manage_settings ? `Finish setup in <a class="eo-link" href="/desk/eo-settings">Settings</a>.` : `Ask a System Manager to connect Google Drive.`}</div>` : ""}

			<div class="${p.can_allocate_id ? "eo-kpi-strip-5" : "eo-kpi-strip-4"}">
				${p.can_allocate_id ? `
				<button type="button" class="eo-kpi-btn ${hrTab === "id" ? "is-active" : ""}" data-hr-tab="id">
					<div class="eo-kpi-label">Needs Employee ID</div>
					<div class="eo-kpi-value" style="${(c.id_pending || 0) > 0 ? "color:var(--eo-warning);" : ""}">${c.id_pending || 0}</div>
					<div class="eo-kpi-hint">Waiting for ID allocation</div>
				</button>` : ""}
				<button type="button" class="eo-kpi-btn ${hrTab === "review" ? "is-active" : ""}" data-hr-tab="review">
					<div class="eo-kpi-label">To Verify</div>
					<div class="eo-kpi-value" style="${(c.pending_review || 0) > 0 ? "color:var(--eo-info);" : ""}">${c.pending_review || 0}</div>
					<div class="eo-kpi-hint">Submitted &amp; in review</div>
				</button>
				<button type="button" class="eo-kpi-btn ${hrTab === "approve" ? "is-active" : ""}" data-hr-tab="approve">
					<div class="eo-kpi-label">Ready to Approve</div>
					<div class="eo-kpi-value" style="${(c.verified || 0) > 0 ? "color:var(--eo-success);" : ""}">${c.verified || 0}</div>
					<div class="eo-kpi-hint">Verified &amp; ready</div>
				</button>
				<button type="button" class="eo-kpi-btn ${hrTab === "clarification" ? "is-active" : ""}" data-hr-tab="clarification">
					<div class="eo-kpi-label">Sent Back</div>
					<div class="eo-kpi-value" style="${(c.clarification || 0) > 0 ? "color:var(--eo-warning);" : ""}">${c.clarification || 0}</div>
					<div class="eo-kpi-hint">Waiting on branch fixes</div>
				</button>
				<button type="button" class="eo-kpi-btn" data-hr-go="/desk/eo-requests?status=${encodeURIComponent("Employee Created")}">
					<div class="eo-kpi-label">Employees Created</div>
					<div class="eo-kpi-value" style="color:var(--eo-success);">${c.created || 0}</div>
					<div class="eo-kpi-hint">${c.total || 0} total · ${c.rejected || 0} rejected</div>
				</button>
			</div>

			<div class="eo-card">
				<div class="eo-card-title">
					<span>Action Queue</span>
					<a href="/desk/eo-requests" class="eo-link" style="font-size:12.5px;">Open all requests</a>
				</div>
				<div class="eo-tabs" role="tablist" aria-label="HR action queue filters">
					${Object.entries(tabs).map(([k, t]) => `
						<button type="button" role="tab" aria-selected="${k === hrTab ? "true" : "false"}" class="eo-tab ${k === hrTab ? "active" : ""}" data-hr-tab="${k}">
							${EO.esc(t.label)}<span class="eo-tab-count ${t.tone}">${t.count}</span>
						</button>`).join("")}
				</div>
				${queueTable(cur.rows, cur.empty, true, Boolean(p.can_allocate_id), true, hrTab === "clarification")}
			</div>

			<div class="eo-two-col eo-two-col-matched">
				<div class="eo-card">
					<div class="eo-card-title eo-card-title-fixed">
						<span>Recently Created Employees</span>
						<a href="/desk/employee" class="eo-link" style="font-size:12.5px;">All employees</a>
					</div>
					${createdRows}
				</div>
				<div class="eo-card">
					<div class="eo-card-title eo-card-title-fixed">
						<div class="eo-tabs" role="tablist" aria-label="Summary view" style="margin:0;border-bottom:none;gap:18px;">
							<button type="button" role="tab" aria-selected="${bottomTab === "branches" ? "true" : "false"}" class="eo-tab ${bottomTab === "branches" ? "active" : ""}" data-bot-tab="branches" style="padding:4px 0 8px;">By Branch</button>
							<button type="button" role="tab" aria-selected="${bottomTab === "activity" ? "true" : "false"}" class="eo-tab ${bottomTab === "activity" ? "active" : ""}" data-bot-tab="activity" style="padding:4px 0 8px;">Recent Activity</button>
						</div>
					</div>
					${bottomTab === "branches" ? branchBody : activityBody}
				</div>
			</div>
		`);

		$root.find("[data-hr-tab]").on("click", function () { hrTab = $(this).data("hr-tab"); renderHR(boot, data, p, c); });
		$root.find("[data-bot-tab]").on("click", function () { bottomTab = $(this).data("bot-tab"); renderHR(boot, data, p, c); });
		$root.find("[data-hr-go]").on("click", function () { window.location.href = $(this).data("hr-go"); });
	}

	wrapper._eoRender = render;
	await render();
};

frappe.pages["eo-dashboard"].on_page_show = (w) => {
	if (w._eoRender) w._eoRender();
};
