frappe.pages["eo-hr-verification"].on_page_load = async function (wrapper) {
	const page = frappe.ui.make_app_page({ parent: wrapper, title: "HR Verification", single_column: true });
	page.main.addClass("eo-shell");
	const $nav = $('<div class="eo-nav-mount"></div>').appendTo(page.main);
	const $root = $('<main class="eo-container" aria-label="HR Verification"></main>').appendTo(page.main);

	const QUEUES = [
		{ id: "", label: "All" },
		{ id: "Submitted for HR Verification", label: "Pending Review" },
		{ id: "HR Verification in Progress", label: "In Progress" },
		{ id: "Clarification Required", label: "Clarification Sent" },
		{ id: "Verified – Ready for Approval", label: "Ready for Approval" },
		{ id: "Employee Created", label: "Completed" },
		{ id: "Rejected", label: "Rejected" },
	];
	let boot = null, active = "Submitted for HR Verification", search = "", searchTimer = null;

	async function loadRows() {
		$root.find("#hrv-tbody").html(EO.skeletonRows(7, 6));
		const data = await EO.api("onboarding.list_requests", { status: active, search, page: 1, page_size: 50 });
		const rows = data.items.length
			? data.items.map((r) => `<tr>
				<td class="eo-mono"><strong>${EO.esc(r.employee_id || "—")}</strong></td>
				<td><a class="eo-link" href="/desk/eo-request-form?name=${encodeURIComponent(r.name)}"><strong>${EO.esc(r.employee_name)}</strong></a><div style="font-size:11.5px;color:#737373;">${EO.esc(r.name)}</div></td>
				<td>${EO.esc(r.company)}<div style="font-size:11.5px;color:#737373;">${EO.esc([r.branch, r.department].filter(Boolean).join(" · "))}</div></td>
				<td>${EO.esc(r.designation || "—")}</td>
				<td>${EO.formatDate(r.date_of_joining)}</td>
				<td>${EO.badge(r.status)}</td>
				<td><a class="eo-btn eo-btn-sm ${r.status === "Employee Created" || r.status === "Rejected" ? "" : "eo-btn-primary"}" href="/desk/eo-request-form?name=${encodeURIComponent(r.name)}">${r.status === "Verified – Ready for Approval" && boot.permissions.can_approve ? "Approve / Review" : r.status === "Employee Created" ? "View" : "Open Review"}</a></td>
			</tr>`).join("")
			: `<tr><td colspan="7" class="eo-empty">${active ? `No requests in <strong>${EO.esc(active)}</strong>.` : "No onboarding requests found."}</td></tr>`;
		$root.find("#hrv-tbody").html(rows);
		$root.find("#hrv-clear").toggle(Boolean(search));
	}

	async function render() {
		if (!boot) $root.html(EO.skeletonPage(190, 7));
		boot = await EO.loadBootstrap(false);
		$nav.html(EO.renderNav("eo-hr-verification", boot));

		$root.html(`
			<div class="eo-header">
				<div><h1 class="eo-title">HR Verification</h1><p class="eo-subtitle">Dedicated HR review queue — inspect details, verify Drive documents, return, reject, or approve in one click.</p></div>
				<div class="eo-actions">
					${boot.permissions && (boot.permissions.is_hr_manager || boot.permissions.can_manage_settings) ? `<button type="button" class="eo-btn" id="hrv-yt-btn">Change Intro Video</button>` : ""}
					<a href="/desk/eo-reports" class="eo-btn">View Reports</a>
				</div>
			</div>
			<div class="eo-card">
				<div class="eo-tabs">${QUEUES.map((q) => `<button type="button" class="eo-tab ${active === q.id ? "active" : ""}" data-q="${EO.esc(q.id)}">${EO.esc(q.label)}</button>`).join("")}</div>
				<div style="display:flex;gap:10px;margin-bottom:16px;max-width:460px;align-items:center;">
					<input type="text" id="hrv-q" value="${EO.esc(search)}" placeholder="Search name, ID, or ref..." style="flex:1;min-height:38px;padding:6px 12px;border:1px solid #a8a8a8;border-radius:8px;font-size:13.5px;"/>
					<button type="button" class="eo-btn eo-btn-ghost" id="hrv-clear" style="${search ? "" : "display:none;"}">Clear</button>
				</div>
				<div class="eo-table-wrap"><table class="eo-table"><thead><tr><th>Emp ID</th><th>Candidate</th><th>Company / Branch / Dept</th><th>Designation</th><th>DOJ</th><th>Status</th><th></th></tr></thead><tbody id="hrv-tbody">${EO.skeletonRows(7, 6)}</tbody></table></div>
			</div>
		`);
		$root.find(".eo-tab").on("click", function () {
			active = $(this).data("q");
			$root.find(".eo-tab").removeClass("active");
			$(this).addClass("active");
			loadRows();
		});
		$root.find("#hrv-q").on("input", function () { search = $(this).val() || ""; clearTimeout(searchTimer); searchTimer = setTimeout(loadRows, 260); });
		$root.find("#hrv-clear").on("click", () => { search = ""; $root.find("#hrv-q").val(""); loadRows(); });
		$root.find("#hrv-yt-btn").on("click", () => {
			const d = new frappe.ui.Dialog({
				title: "Change Company Introduction Video (YouTube)",
				fields: [
					{
						fieldtype: "Data",
						fieldname: "youtube_url",
						label: "YouTube Video URL",
						default: (boot && boot.intro_video_youtube_url) || "",
						description: "Paste any YouTube link (e.g. https://youtu.be/meTpzQStuYI). Leave blank to fall back to the built-in corporate MP4.",
					},
				],
				primary_action_label: "Save Video Link",
				async primary_action(v) {
					const res = await EO.api("onboarding.update_intro_video_url", { youtube_url: (v && v.youtube_url) || "" }, { freeze: true });
					EO._bootstrap = null;
					boot = await EO.loadBootstrap(true);
					d.hide();
					frappe.show_alert({
						message: res.intro_video_youtube_id
							? __("Updated intro video to YouTube ID {0}.", [res.intro_video_youtube_id])
							: __("Cleared YouTube URL — using built-in corporate video."),
						indicator: "green",
					});
				},
			});
			d.show();
		});
		await loadRows();
	}
	wrapper._eoRender = render;
	await render();
};
frappe.pages["eo-hr-verification"].on_page_show = (w) => { if (w._eoRender) w._eoRender(); };
