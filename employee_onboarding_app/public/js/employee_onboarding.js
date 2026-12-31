/* Employee Onboarding — Shared UI Helpers (Mirrored from holiday_management) */
window.EO = window.EO || {};

EO.esc = (s) => frappe.utils.escape_html(s == null ? "" : String(s));

EO.api = function (methodPath, args = {}, opts = {}) {
	return frappe
		.call({
			method: `employee_onboarding_app.employee_onboarding.api.${methodPath}`,
			args,
			freeze: Boolean(opts.freeze),
			freeze_message: opts.freeze_message,
		})
		.then((r) => r.message);
};

EO.loadBootstrap = async function (force = false) {
	if (!force && EO._bootstrap) return EO._bootstrap;
	EO._bootstrap = await EO.api("onboarding.get_bootstrap_data");
	return EO._bootstrap;
};

EO.TONE = {
	"Employee ID Pending": "warning",
	"Employee ID Allocated": "info",
	"Draft – Details Pending": "warning",
	"Submitted for HR Verification": "info",
	"HR Verification in Progress": "info",
	"Clarification Required": "warning",
	"Verified – Ready for Approval": "info",
	"Employee Created": "success",
	Rejected: "danger",
	Pending: "warning",
	Uploaded: "success",
	Failed: "danger",
	Replaced: "neutral",
	Verified: "success",
	Active: "success",
	Inactive: "danger",
	Allocated: "info",
	Used: "success",
	Connected: "success",
};

EO.badge = (label) => `<span class="eo-badge eo-badge-${EO.TONE[label] || "neutral"}">${EO.esc(label || "")}</span>`;
EO.formatDate = (v) => { try { return v ? frappe.datetime.str_to_user(v) : "—"; } catch (e) { return v || "—"; } };
EO.formatCurrency = (v) => (v == null || v === "" || Number.isNaN(Number(v)) ? "—" : `₹ ${Number(v).toLocaleString("en-IN", { maximumFractionDigits: 2 })}`);
EO.formatBytes = (b) => { b = Number(b || 0); return !b ? "" : b < 1024 ? `${b} B` : b < 1048576 ? `${(b/1024).toFixed(1)} KB` : `${(b/1048576).toFixed(2)} MB`; };
EO.getParam = (k) => new URL(window.location.href).searchParams.get(k) || "";

EO.skeletonRows = function (cols = 6, rows = 6) {
	const widths = ["58%", "78%", "64%", "48%", "70%", "42%", "55%"];
	return Array.from({ length: rows }).map((_, r) => `<tr>${
		Array.from({ length: cols }).map((__, c) =>
			`<td><div class="eo-skel eo-skel-line" style="width:${widths[(r + c) % widths.length]};"></div></td>`
		).join("")
	}</tr>`).join("");
};

EO.skeletonPage = function (titleW = 220, cols = 6) {
	return `<div class="eo-header" aria-busy="true">
		<div><div class="eo-skel eo-skel-title" style="width:${titleW}px;"></div><div class="eo-skel eo-skel-sub" style="width:320px;"></div></div>
		<div class="eo-skel" style="width:140px;height:38px;"></div>
	</div>
	<div class="eo-card" aria-busy="true">
		<div class="eo-skel-bar"><div class="eo-skel" style="width:110px;height:28px;"></div><div class="eo-skel" style="width:130px;height:28px;"></div><div class="eo-skel" style="width:96px;height:28px;"></div></div>
		<div class="eo-table-wrap"><table class="eo-table"><tbody>${EO.skeletonRows(cols, 6)}</tbody></table></div>
	</div>`;
};

EO.skeletonDetail = function () {
	const kv = (n) => Array.from({ length: n }).map(() =>
		`<div><div class="eo-skel eo-skel-lbl"></div><div class="eo-skel eo-skel-line" style="width:74%;"></div></div>`
	).join("");
	return `<div class="eo-header" aria-busy="true">
		<div><div class="eo-skel eo-skel-title" style="width:240px;"></div><div class="eo-skel eo-skel-sub" style="width:280px;"></div></div>
		<div class="eo-actions"><div class="eo-skel" style="width:120px;height:32px;border-radius:999px;"></div><div class="eo-skel" style="width:100px;height:34px;"></div></div>
	</div>
	<div class="eo-card" aria-busy="true"><div class="eo-skel eo-skel-line" style="width:180px;margin-bottom:18px;"></div><div class="eo-kv-grid">${kv(6)}</div></div>
	<div class="eo-two-col" aria-busy="true">
		<div class="eo-card"><div class="eo-skel eo-skel-line" style="width:150px;margin-bottom:18px;"></div><div class="eo-kv-grid">${kv(6)}</div></div>
		<div class="eo-card"><div class="eo-skel eo-skel-line" style="width:165px;margin-bottom:18px;"></div><div class="eo-kv-grid">${kv(5)}</div></div>
	</div>
	<div class="eo-card" aria-busy="true"><div class="eo-skel eo-skel-line" style="width:210px;margin-bottom:18px;"></div><div class="eo-table-wrap"><table class="eo-table"><tbody>${EO.skeletonRows(5, 3)}</tbody></table></div></div>`;
};

EO.ensurePageA11yAndSeo = function (title, description) {
	try {
		// Fix Lighthouse Accessibility audit: disallow user-scalable=no and ensure maximum-scale >= 5
		let vp = document.querySelector('meta[name="viewport"]');
		if (!vp) {
			vp = document.createElement("meta");
			vp.setAttribute("name", "viewport");
			document.head.appendChild(vp);
		}
		vp.setAttribute("content", "width=device-width, initial-scale=1, maximum-scale=5, user-scalable=yes");

		// Fix Lighthouse SEO audit: ensure meta description exists
		let desc = document.querySelector('meta[name="description"]');
		if (!desc) {
			desc = document.createElement("meta");
			desc.setAttribute("name", "description");
			document.head.appendChild(desc);
		}
		desc.setAttribute("content", description || "Anusharan Group Employee Onboarding Management System — direct ERPNext onboarding with secure Google Drive document storage.");
		if (title) document.title = title;
	} catch (e) {}
};

EO.patchDeskA11yAndSeo = function () {
	try {
		// 1. Ensure icon-only Frappe shell buttons have an accessible name (only fills missing labels)
		document.querySelectorAll("button").forEach((btn) => {
			if (btn.getAttribute("aria-label") || btn.getAttribute("aria-labelledby")) return;
			const txt = (btn.textContent || "").trim();
			if (txt) return;
			const fallback =
				btn.getAttribute("title") ||
				btn.getAttribute("data-original-title") ||
				btn.getAttribute("data-label") ||
				(btn.className.includes("close") ? "Close" : "") ||
				(btn.className.includes("search") ? "Search" : "") ||
				(btn.className.includes("notification") ? "Notifications" : "") ||
				(btn.className.includes("sidebar") ? "Toggle sidebar" : "") ||
				"Menu action";
			btn.setAttribute("aria-label", fallback);
		});
		// 2. Fix Frappe [aria-expanded] / [aria-hidden] on elements with incompatible roles
		document.querySelectorAll("[aria-controls]").forEach((el) => {
			const targetId = el.getAttribute("aria-controls");
			if (targetId && !document.getElementById(targetId)) el.removeAttribute("aria-controls");
		});
		document.querySelectorAll(".sidebar-item-container [aria-expanded]").forEach((el) => {
			if (!el.getAttribute("role") && el.tagName !== "BUTTON" && el.tagName !== "A") {
				el.setAttribute("role", "button");
			}
		});
		// 3. Give Frappe shell links missing href a clean button role for screen readers
		document.querySelectorAll(".desk-sidebar a:not([href]), .body-sidebar a:not([href]), .navbar a:not([href])").forEach((a) => {
			if (!a.getAttribute("role")) a.setAttribute("role", "button");
		});
	} catch (e) {}
};

EO.renderNav = function (activePage, bootstrap) {
	EO.ensurePageA11yAndSeo();
	const p = (bootstrap && bootstrap.permissions) || {};
	const branchOnly = Boolean(p.is_branch_only);

	// Role-personalized primary links — zero unnecessary or inaccessible buttons
	const links = branchOnly
		? [
			{ id: "eo-dashboard", label: "Dashboard", href: "/desk/eo-dashboard" },
			{ id: "eo-request-form", label: "New Onboarding", href: "/desk/eo-request-form?new=1" },
			{ id: "eo-requests", label: "Requests", href: "/desk/eo-requests" },
			{ id: "eo-documents", label: "Documents", href: "/desk/eo-documents" },
		]
		: [
			{ id: "eo-dashboard", label: "Dashboard", href: "/desk/eo-dashboard", show: true },
			{ id: "eo-request-form", label: "New Onboarding", href: "/desk/eo-request-form?new=1", show: Boolean(p.can_create) },
			{ id: "eo-requests", label: "Requests", href: "/desk/eo-requests", show: true },
			{ id: "eo-hr-verification", label: "HR Verification", href: "/desk/eo-hr-verification", show: Boolean(p.is_hr) },
			{ id: "eo-id-allocation", label: "ID Allocation", href: "/desk/eo-id-allocation", show: Boolean(p.can_allocate_id) },
			{ id: "eo-history", label: "History", href: "/desk/eo-history", show: Boolean(p.can_view_logs) },
		].filter((i) => i.show);

	const linksHtml = links
		.map((i) => `<a href="${i.href}" class="${i.id === activePage ? "active" : ""}" ${i.id === activePage ? 'aria-current="page"' : ""}>${EO.esc(i.label)}</a>`)
		.join("");

	// Hide "More" / "HR Records" completely from CRE / Branch Manager users
	let dd = "";
	if (!branchOnly && p.is_hr) {
		const moreActive = ["eo-documents", "eo-reports", "eo-settings", "eo-hr-records"].includes(activePage);
		dd = `
			<div class="eo-nav-dd ${moreActive ? "active" : ""}">
				<button type="button" class="eo-nav-dd-toggle ${moreActive ? "active" : ""}" aria-expanded="false" aria-controls="eo-more-menu" aria-label="More onboarding and HR links">
					<span>More</span>
					<svg viewBox="0 0 16 16" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><polyline points="4 6 8 10 12 6"></polyline></svg>
				</button>
				<div id="eo-more-menu" class="eo-nav-dd-menu" aria-label="More links">
					<div class="eo-nav-dd-label">Onboarding Tools</div>
					<a href="/desk/eo-documents">Documents</a>
					${p.can_view_reports ? `<a href="/desk/eo-reports">Reports</a>` : ""}
					${p.can_manage_settings ? `<a href="/desk/eo-settings">Settings</a>` : ""}
					<div class="eo-nav-dd-sep" role="separator"></div>
					<div class="eo-nav-dd-label">HR Records</div>
					<a href="/desk/employee">Employees</a>
					<a href="/desk/employee-onboarding">HRMS Onboarding</a>
					<a href="/desk/employee-onboarding-template">Onboarding Templates</a>
					${p.is_hr_manager ? `<a href="/desk/onboarding-division">Onboarding Divisions</a>` : ""}
				</div>
			</div>`;
	}

	if (!EO._navBound) {
		EO._navBound = true;
		$(document).on("click", ".eo-nav-toggle", function (e) {
			e.stopPropagation();
			const $nav = $(this).closest(".eo-nav");
			const willOpen = !$nav.hasClass("is-open");
			$nav.toggleClass("is-open", willOpen);
			$(this).attr("aria-expanded", willOpen ? "true" : "false");
		});
		$(document).on("click", ".eo-nav-dd-toggle", function (e) {
			e.stopPropagation();
			const $dd = $(this).closest(".eo-nav-dd");
			const open = !$dd.hasClass("open");
			$(".eo-nav-dd.open").removeClass("open").find(".eo-nav-dd-toggle").attr("aria-expanded", "false");
			if (open) {
				$dd.addClass("open");
				$(this).attr("aria-expanded", "true");
			}
		});
		$(document).on("click", (e) => {
			if (!$(e.target).closest(".eo-nav-dd").length) {
				$(".eo-nav-dd.open").removeClass("open").find(".eo-nav-dd-toggle").attr("aria-expanded", "false");
			}
			if (!$(e.target).closest(".eo-nav").length) {
				$(".eo-nav.is-open").removeClass("is-open").find(".eo-nav-toggle").attr("aria-expanded", "false");
			}
		});
		$(document).on("click", ".eo-nav-refresh", async function (e) {
			e.preventDefault();
			e.stopPropagation();
			const $btn = $(this);
			if ($btn.hasClass("is-spinning")) return;
			$btn.addClass("is-spinning").prop("disabled", true);
			try {
				await Promise.all([
					EO.api("onboarding.refresh_my_onboarding_cache").catch(() => null),
					EO.loadBootstrap(true),
				]);
				const route = (typeof frappe.get_route === "function" && frappe.get_route()) || [];
				const pageName = route[0] || "";
				const cur = (frappe.pages && frappe.pages[pageName]) || null;
				const wrapper =
					(cur && cur.wrapper) ||
					document.querySelector(`.page-container[data-page-route="${pageName}"]`) ||
					(cur && cur.$wrapper && cur.$wrapper[0]);
				if (pageName === "eo-request-form") {
					if (EO.getParam("name") && wrapper && typeof wrapper._eoInit === "function") {
						await wrapper._eoInit();
					} else if (typeof frappe.show_alert === "function") {
						frappe.show_alert({ message: __("Updated latest options."), indicator: "green" });
					}
				} else if (wrapper && typeof wrapper._eoRender === "function") {
					await wrapper._eoRender();
				} else if (cur && cur.page && typeof cur.page._eoRender === "function") {
					await cur.page._eoRender();
				} else {
					window.location.reload();
					return;
				}
				if (typeof frappe.show_alert === "function") {
					frappe.show_alert({ message: __("Refreshed with latest updates."), indicator: "green" });
				}
			} catch (err) {
				if (typeof frappe.show_alert === "function") {
					frappe.show_alert({ message: __("Could not refresh. Please try again."), indicator: "red" });
				}
			} finally {
				$(".eo-nav-refresh").removeClass("is-spinning").prop("disabled", false);
			}
		});
		$(document).on("click", 'a[href="/desk/eo-request-form"], a[href="/desk/eo-request-form?new=1"]', function (e) {
			frappe.route_options = { eo_new: 1 };
			const route = (typeof frappe.get_route === "function" && frappe.get_route()) || [];
			if (route[0] === "eo-request-form" && typeof window._eoResetNewRequest === "function") {
				e.preventDefault();
				window.history.replaceState({}, "", "/desk/eo-request-form");
				window._eoResetNewRequest();
			}
		});
	}

	const refreshBtn = `<button type="button" class="eo-nav-refresh" title="Refresh latest updates" aria-label="Refresh latest updates">
		<svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><polyline points="23 4 23 10 17 10"></polyline><path d="M20.49 15a9 9 0 1 1-2.12-9.36L23 10"></path></svg>
	</button>`;

	return `<nav class="eo-nav" aria-label="Employee Onboarding navigation"><div class="eo-nav-inner">
		<a href="/desk/eo-dashboard" class="eo-nav-brand">
			<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1" aria-hidden="true"><circle cx="9" cy="7" r="4"></circle><path d="M2 21v-2a4 4 0 0 1 4-4h6a4 4 0 0 1 4 4v2"></path><line x1="19" y1="8" x2="19" y2="14"></line><line x1="16" y1="11" x2="22" y2="11"></line></svg>
			Employee Onboarding
		</a>
		<div id="eo-primary-links" class="eo-nav-links">${linksHtml}${dd}</div>
		<div class="eo-nav-controls">
			${refreshBtn}
			<button type="button" class="eo-nav-toggle" aria-expanded="false" aria-controls="eo-primary-links" aria-label="Toggle navigation menu"><svg viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="currentColor" stroke-width="2.2" aria-hidden="true"><line x1="3" y1="6" x2="21" y2="6"></line><line x1="3" y1="12" x2="21" y2="12"></line><line x1="3" y1="18" x2="21" y2="18"></line></svg></button>
		</div>
	</div></nav>`;
};

EO.confirm = ({ title, message, primaryLabel = "Confirm", isDanger = false }) => new Promise((resolve) => {
	let done = false;
	const end = (v) => { if (!done) { done = true; resolve(v); } };
	const d = new frappe.ui.Dialog({
		title,
		fields: [{ fieldtype: "HTML", options: `<p style="font-size:14px;color:#525252;margin:0;line-height:1.55;">${EO.esc(message)}</p>` }],
		primary_action_label: primaryLabel,
		secondary_action_label: "Cancel",
		primary_action() { d.hide(); end(true); },
		secondary_action() { d.hide(); end(false); },
	});
	d.$wrapper.on("hidden.bs.modal", () => end(false));
	if (isDanger) d.get_primary_btn().removeClass("btn-primary").addClass("btn-danger");
	d.show();
});

EO.promptText = ({ title, label, placeholder = "", primaryLabel = "Submit", isDanger = false }) => new Promise((resolve) => {
	let done = false;
	const end = (v) => { if (!done) { done = true; resolve(v); } };
	const d = new frappe.ui.Dialog({
		title,
		fields: [{ fieldtype: "Small Text", fieldname: "val", label, description: placeholder, reqd: 1 }],
		primary_action_label: primaryLabel,
		secondary_action_label: "Cancel",
		primary_action(v) { const t = String((v && v.val) || "").trim(); if (!t) return; d.hide(); end(t); },
		secondary_action() { d.hide(); end(null); },
	});
	d.$wrapper.on("hidden.bs.modal", () => end(null));
	if (isDanger) d.get_primary_btn().removeClass("btn-primary").addClass("btn-danger");
	d.show();
});

EO.LARGE_DOC_TYPES = new Set(["PAN", "Aadhaar", "Bank Passbook", "Photograph"]);

EO.getDocSizeRangeKB = function (documentType) {
	const cat = (EO._bootstrap && EO._bootstrap.document_catalog) || [];
	const item = cat.find((d) => d.document_type === documentType);
	if (item && item.max_kb) {
		return { minKB: 0, maxKB: Number(item.max_kb) };
	}
	return EO.LARGE_DOC_TYPES.has(documentType)
		? { minKB: 0, maxKB: 200 }
		: { minKB: 0, maxKB: 100 };
};

EO.validateUploadSize = function (documentType, file) {
	if (!file) return false;
	const { maxKB } = EO.getDocSizeRangeKB(documentType);
	const maxBytes = maxKB * 1024;
	if (file.size > maxBytes) {
		const actualKB = (file.size / 1024).toFixed(1);
		const msg = `File size (${actualKB} KB) exceeds the maximum allowed limit. Please upload ${documentType} up to ${maxKB} KB only.`;
		frappe.msgprint({ title: __("File Too Large"), message: EO.esc(msg), indicator: "red" });
		return false;
	}
	return true;
};

EO.uploadDocument = async function ({ requestName, documentType, file, isMandatory = 0, justification = "", operationId = "" }) {
	const { maxKB } = EO.getDocSizeRangeKB(documentType);
	if (!file || file.size > maxKB * 1024) {
		const actualKB = file ? (file.size / 1024).toFixed(1) : "0.0";
		throw new Error(`File size (${actualKB} KB) exceeds the maximum allowed limit. Please upload ${documentType} up to ${maxKB} KB only.`);
	}
	const opId = operationId || `op-${Date.now()}-${Math.random().toString(36).slice(2, 10)}`;
	const fd = new FormData();
	fd.append("request_name", requestName);
	fd.append("document_type", documentType);
	fd.append("is_mandatory", isMandatory ? "1" : "0");
	fd.append("upload_operation_id", opId);
	if (justification) fd.append("justification", justification);
	fd.append("file", file, file.name);
	const res = await fetch("/api/method/employee_onboarding_app.employee_onboarding.api.documents.upload_document", {
		method: "POST",
		headers: { "X-Frappe-CSRF-Token": frappe.csrf_token },
		body: fd,
		credentials: "same-origin",
	});
	const payload = await res.json().catch(() => ({}));
	if (!res.ok || payload.exc) {
		let msg = `Upload failed (HTTP ${res.status}).`;
		try { msg = JSON.parse(JSON.parse(payload._server_messages)[0]).message || msg; } catch (e) {}
		throw new Error(msg);
	}
	return payload.message;
};

EO.openPreview = async function ({ requestName, rowName, fileName, mimeType }) {
	const base = "/api/method/employee_onboarding_app.employee_onboarding.api.documents";
	const pUrl = `${base}.preview_document?request_name=${encodeURIComponent(requestName)}&row_name=${encodeURIComponent(rowName)}`;
	const dUrl = `${base}.download_document?request_name=${encodeURIComponent(requestName)}&row_name=${encodeURIComponent(rowName)}`;
	let ctx = null;
	try {
		ctx = await EO.api("documents.get_document_preview_context", { request_name: requestName, row_name: rowName });
	} catch (e) { ctx = null; }

	const infoBar = ctx && (ctx.fields || []).length
		? `<div style="background:#f8fafc;border:1px solid #d4d4d4;border-radius:10px;padding:12px 16px;margin-bottom:14px;">
			<div style="display:flex;align-items:center;justify-content:space-between;gap:10px;margin-bottom:10px;flex-wrap:wrap;">
				<strong style="font-size:13px;color:#171717;">Entered ${EO.esc(ctx.document_type)} Details (Verify against document below)</strong>
				${EO.badge(ctx.verification_status || "Pending")}
			</div>
			<div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(190px,1fr));gap:10px 18px;">
				${ctx.fields.map((f) => `<div>
					<div style="font-size:11px;font-weight:600;color:#737373;text-transform:uppercase;letter-spacing:0.03em;margin-bottom:2px;">${EO.esc(f.label)}</div>
					<div style="font-size:13.5px;font-weight:600;color:#171717;display:flex;align-items:center;gap:6px;flex-wrap:wrap;" class="${f.mono ? "eo-mono" : ""}">
						<span class="pv-val" data-pf="${EO.esc(f.reveal_field || "")}">${EO.esc(f.value)}</span>
						${f.reveal_field ? `<button type="button" class="eo-btn eo-btn-xs eo-btn-ghost pv-rev" data-pf="${EO.esc(f.reveal_field)}">Reveal</button>` : ""}
					</div>
				</div>`).join("")}
			</div>
		</div>`
		: "";

	const mediaHtml = String(mimeType || "").startsWith("image/")
		? `<div style="text-align:center;background:#fafafa;padding:12px;border-radius:8px;border:1px solid #cfcfcf;"><img src="${pUrl}" style="max-width:100%;max-height:62vh;object-fit:contain;"/></div>`
		: `<iframe class="eo-preview-frame" style="height:62vh;" src="${pUrl}"></iframe>`;

	const d = new frappe.ui.Dialog({
		title: fileName || "Document Preview",
		size: "extra-large",
		fields: [{ fieldtype: "HTML", options: `${infoBar}${mediaHtml}` }],
		primary_action_label: "Download",
		primary_action: () => window.open(dUrl, "_blank"),
	});
	d.show();
	d.$wrapper.find(".pv-rev").on("click", async function () {
		const field = $(this).data("pf");
		const $btn = $(this);
		try {
			const r = await EO.api("onboarding.reveal_sensitive_field", { request_name: requestName, fieldname: field });
			d.$wrapper.find(`.pv-val[data-pf="${field}"]`).text(r.value || "—");
			$btn.remove();
		} catch (e) {}
	});
};

EO.injectNavOnHRRecordPages = async function () {
	if (!window.frappe || typeof frappe.get_route !== "function") return;
	const route = frappe.get_route() || [];
	const targets = ["Employee", "Employee Onboarding", "Employee Onboarding Template", "Onboarding Division", "Employee ID Allocation Series", "Employee ID Allocation Log", "Onboarding Approval Log", "Onboarding Integration Log"];
	const isTarget = route.length >= 2 && ["List", "Form", "Report", "Tree"].includes(route[0]) && targets.includes(route[1]);
	const $c = frappe.container && frappe.container.page ? $(frappe.container.page) : $(".page-container:visible").first();
	if (route[0] && route[0].startsWith("eo-")) {
		setTimeout(() => EO.patchDeskA11yAndSeo(), 120);
	}
	if (!isTarget) { $c.children(".eo-injected-nav").remove(); return; }
	if (!$c.length) return;
	if (!EO._bootstrap) { try { await EO.loadBootstrap(); } catch (e) { return; } }
	if (EO._bootstrap && EO._bootstrap.permissions && EO._bootstrap.permissions.is_branch_only) {
		$c.children(".eo-injected-nav").remove();
		return;
	}
	const html = `<div class="eo-shell eo-injected-nav">${EO.renderNav("eo-hr-records", EO._bootstrap)}</div>`;
	const $ex = $c.children(".eo-injected-nav");
	if ($ex.length) $ex.replaceWith(html); else $c.prepend(html);
};

if (!EO._pageBound) {
	EO._pageBound = true;
	$(document).on("page-change", () => setTimeout(() => EO.injectNavOnHRRecordPages(), 60));
	$(document).ready(() => setTimeout(() => EO.injectNavOnHRRecordPages(), 200));
}
