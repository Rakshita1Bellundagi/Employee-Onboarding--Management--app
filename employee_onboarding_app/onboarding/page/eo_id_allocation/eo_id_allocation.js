frappe.pages["eo-id-allocation"].on_page_load = async function (wrapper) {
	const page = frappe.ui.make_app_page({ parent: wrapper, title: "Employee ID Allocation", single_column: true });
	page.main.addClass("eo-shell");
	const $nav = $('<div class="eo-nav-mount"></div>').appendTo(page.main);
	const $root = $('<main class="eo-container" aria-label="Employee ID Allocation"></main>').appendTo(page.main);
	let tab = "series";

	async function render() {
		$root.html(EO.skeletonPage(240, 8));
		const [boot, series, logs] = await Promise.all([
			EO.loadBootstrap(false),
			EO.api("employee_id.list_id_series"),
			EO.api("employee_id.list_allocation_logs", { limit: 200 }),
		]);
		$nav.html(EO.renderNav("eo-id-allocation", boot));
		const companies = (boot.masters && boot.masters.companies) || [];

		const seriesRows = series.map((s) => {
			const pad = Number(s.sequence_padding || 4);
			const next = Number(s.effective_next_number || s.next_employee_number || 1);
			const nextId = s.next_employee_id || `${s.series_prefix}${String(next).padStart(pad, "0")}`;
			const dbMaxHint = s.db_max_sequence && s.db_max_sequence >= Number(s.next_employee_number || 1)
				? `<div style="font-size:11px;color:#065f46;">Synced from DB (${EO.esc(`${s.series_prefix}${String(s.db_max_sequence).padStart(pad, "0")}`)})</div>`
				: "";
			const sharedList = Array.isArray(s.linked_divisions) && s.linked_divisions.length > 1
				? `<div style="font-size:11px;color:#1e3a8a;font-weight:600;">Shared by: ${EO.esc(s.linked_divisions.join(" · "))}</div>`
				: "";
			const cOpts = `<option value="">— Unmapped —</option>` + companies.map((c) => `<option value="${EO.esc(c)}" ${s.company === c ? "selected" : ""}>${EO.esc(c)}</option>`).join("");
			return `<tr data-s="${EO.esc(s.name)}">
				<td class="eo-mono"><strong>${EO.esc(s.series_prefix)}</strong></td>
				<td><strong>${EO.esc(s.division)}</strong>${sharedList}</td>
				<td><select class="s-comp" style="min-height:32px;padding:4px 8px;border:1px solid #a8a8a8;border-radius:6px;">${cOpts}</select></td>
				<td><input type="number" class="s-next eo-mono" min="1" value="${next}" style="width:86px;min-height:32px;padding:4px 8px;border:1px solid #a8a8a8;border-radius:6px;"/></td>
				<td class="eo-mono"><strong>${EO.esc(nextId)}</strong>${dbMaxHint}</td>
				<td class="eo-mono">${EO.esc(s.last_allocated_employee_id || "—")}</td>
				<td class="eo-mono">${s.allocation_count || 0}</td>
				<td><label class="eo-checkbox-row" style="padding:0 !important;"><input type="checkbox" class="s-act" ${s.active ? "checked" : ""}/><span>${EO.badge(s.active ? "Active" : "Inactive")}</span></label></td>
				<td><div class="eo-actions"><button type="button" class="eo-btn eo-btn-sm eo-btn-primary s-save">Save</button><button type="button" class="eo-btn eo-btn-sm eo-btn-danger s-del">Delete</button></div></td>
			</tr>`;
		}).join("");

		const logRows = logs.length ? logs.map((l) => `<tr>
			<td class="eo-mono"><strong>${EO.esc(l.employee_id)}</strong></td>
			<td>${EO.esc(l.division)}</td>
			<td>${l.onboarding_request ? `<a class="eo-link eo-mono" href="/desk/eo-request-form?name=${encodeURIComponent(l.onboarding_request)}">${EO.esc(l.onboarding_request)}</a>` : "—"}</td>
			<td>${EO.esc(l.allocated_by || "—")}</td>
			<td>${EO.esc(l.allocation_timestamp ? frappe.datetime.str_to_user(l.allocation_timestamp) : "—")}</td>
			<td>${EO.badge(l.allocation_status)}</td>
			<td>${EO.esc(l.reason || "—")}</td>
		</tr>`).join("") : `<tr><td colspan="7" class="eo-empty">No allocations logged yet.</td></tr>`;

		$root.html(`
			<div class="eo-header"><div><h1 class="eo-title">Employee ID Allocation</h1><p class="eo-subtitle">Atomic row-locked 5-digit series (10001..90001, 14001, 26001) synced with the database.</p></div>
			<div class="eo-actions"><button type="button" class="eo-btn eo-btn-primary" id="id-new">+ New Series / Division</button></div></div>
			<div class="eo-card">
				<div class="eo-tabs">
					<button type="button" class="eo-tab ${tab === "series" ? "active" : ""}" data-tab="series">ID Series (${series.length})</button>
					<button type="button" class="eo-tab ${tab === "logs" ? "active" : ""}" data-tab="logs">Allocation History (${logs.length})</button>
				</div>
				${tab === "series"
					? `<div class="eo-table-wrap"><table class="eo-table"><thead><tr><th>Prefix</th><th>Division</th><th>Parent Company</th><th>Next Seq</th><th>Next ID</th><th>Last ID</th><th>Count</th><th>Status</th><th></th></tr></thead><tbody>${seriesRows}</tbody></table></div>`
					: `<div class="eo-table-wrap eo-scroll-table"><table class="eo-table"><thead><tr><th>Employee ID</th><th>Division</th><th>Request</th><th>Allocated By</th><th>Timestamp</th><th>Status</th><th>Reason</th></tr></thead><tbody>${logRows}</tbody></table></div>`}
			</div>
		`);
		$root.find(".eo-tab").on("click", function () { tab = $(this).data("tab"); render(); });
		$root.find(".s-save").on("click", async function () {
			const $tr = $(this).closest("tr");
			await EO.api("employee_id.update_id_series", { series_name: $tr.data("s"), company: $tr.find(".s-comp").val() || "", next_employee_number: parseInt($tr.find(".s-next").val(), 10), active: $tr.find(".s-act").is(":checked") ? 1 : 0 }, { freeze: true });
			frappe.show_alert({ message: __("Series saved."), indicator: "green" });
			render();
		});
		$root.find(".s-del").on("click", async function () {
			const name = $(this).closest("tr").data("s");
			if (!(await EO.confirm({ title: "Delete Series", message: `Delete unused series '${name}'?`, primaryLabel: "Delete", isDanger: true }))) return;
			await EO.api("employee_id.delete_id_series", { series_name: name }, { freeze: true });
			render();
		});
		$root.find("#id-new").on("click", () => {
			const d = new frappe.ui.Dialog({
				title: "New Division & ID Series",
				fields: [
					{ fieldtype: "Data", fieldname: "division_name", label: "Division Name", reqd: 1 },
					{ fieldtype: "Data", fieldname: "division_code", label: "Division Code", reqd: 1 },
					{
						fieldtype: "Data",
						fieldname: "series_prefix",
						label: "Numeric Prefix",
						reqd: 1,
						onchange() {
							const pref = String(d.get_value("series_prefix") || "").trim();
							if (/^\d+$/.test(pref) && pref.length < 5) d.set_value("sequence_padding", 5 - pref.length);
						},
					},
					{ fieldtype: "Int", fieldname: "sequence_padding", label: "Sequence Padding (total 5 digits: 4 for 1-digit prefix, 3 for 2-digit)", default: 4, reqd: 1 },
					{ fieldtype: "Select", fieldname: "company", label: "Parent Company", options: ["", ...companies].join("\n") },
					{ fieldtype: "Int", fieldname: "next_employee_number", label: "Next Sequence", default: 1, reqd: 1 },
					{ fieldtype: "Check", fieldname: "active", label: "Active", default: 0 },
				],
				primary_action_label: "Create",
				async primary_action(v) { await EO.api("employee_id.create_id_series", v, { freeze: true }); d.hide(); render(); },
			});
			d.show();
		});
	}
	wrapper._eoRender = render;
	await render();
};
frappe.pages["eo-id-allocation"].on_page_show = (w) => { if (w._eoRender) w._eoRender(); };
