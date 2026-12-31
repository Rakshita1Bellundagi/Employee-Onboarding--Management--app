frappe.pages["eo-request-form"].on_page_load = async function (wrapper) {
	const page = frappe.ui.make_app_page({ parent: wrapper, title: "Onboarding Request", single_column: true });
	page.main.addClass("eo-shell");
	const $nav = $('<div class="eo-nav-mount"></div>').appendTo(page.main);
	const $root = $('<main class="eo-container" aria-label="Onboarding Request Form"></main>').appendTo(page.main);

	const STEPS = [
		{ id: 1, label: "Identification" }, { id: 2, label: "Personal" },
		{ id: 3, label: "Employment" }, { id: 4, label: "Salary & Exp" },
		{ id: 5, label: "Statutory" }, { id: 6, label: "Bank" },
		{ id: 7, label: "Documents" }, { id: 8, label: "Declarations" },
		{ id: 9, label: "Review & Submit" },
	];
	const INTRO_VIDEO_URL = "/assets/employee_onboarding_app/videos/nagshanti_kia_intro.mp4";
	// Document types handled inline in Steps 4, 5, and 6 (removed from Step 8 upload buttons)
	const INLINE_DOC_TYPES = new Set([
		"PAN",
		"Aadhaar",
		"Bank Passbook",
		"Previous Salary Slips",
		"Previous Employer Documents",
	]);
	const EDITABLE = new Set(["Employee ID Pending", "Employee ID Allocated", "Draft – Details Pending", "Clarification Required"]);

	// Bank Name -> standard 4-letter IFSC prefix map (matches validation_service.py)
	const BANK_IFSC_LIST = [
		["CANARA BANK", "CNRB"],
		["KARNATAKA VIKAS GRAMEENA BANK", "KVGB"],
		["KARNATAKA BANK", "KARB"],
		["STATE BANK OF INDIA", "SBIN"],
		["HDFC BANK", "HDFC"],
		["ICICI BANK", "ICIC"],
		["AXIS BANK", "UTIB"],
		["KOTAK MAHINDRA BANK", "KKBK"],
		["BANK OF BARODA", "BARB"],
		["PUNJAB NATIONAL BANK", "PUNB"],
		["UNION BANK OF INDIA", "UBIN"],
		["INDIAN BANK", "IDIB"],
		["BANK OF INDIA", "BKID"],
		["CENTRAL BANK OF INDIA", "CBIN"],
		["IDFC FIRST BANK", "IDFB"],
		["INDUSIND BANK", "INDB"],
		["FEDERAL BANK", "FDRL"],
		["SOUTH INDIAN BANK", "SIBL"],
		["YES BANK", "YESB"],
		["BANDHAN BANK", "BDBL"],
		["INDIAN OVERSEAS BANK", "IOBA"],
		["UCO BANK", "UCBA"],
		["BANK OF MAHARASHTRA", "MAHB"],
		["PUNJAB & SIND BANK", "PSIB"],
		["KARUR VYSYA BANK", "KVBL"],
		["CITY UNION BANK", "CIUB"],
		["IDBI BANK", "IBKL"],
		["RBL BANK", "RATN"],
		["SYNDICATE BANK", "SYNB"],
		["VIJAYA BANK", "VIJB"],
		["CORPORATION BANK", "CORP"],
	];
	const BANK_IFSC_ALIAS = {
		CANARA: "CNRB",
		KVGB: "KVGB",
		"KARNATAKA VIKAS GRAMIN BANK": "KVGB",
		KBL: "KARB",
		SBI: "SBIN",
		HDFC: "HDFC",
		ICICI: "ICIC",
		AXIS: "UTIB",
		KOTAK: "KKBK",
		BOB: "BARB",
		PNB: "PUNB",
		"UNION BANK": "UBIN",
		BOI: "BKID",
		IDFC: "IDFB",
		IOB: "IOBA",
		IDBI: "IBKL",
	};

	function getExpectedIfscPrefix(bankName) {
		const nm = String(bankName || "").trim().toUpperCase().replace(/\s+/g, " ");
		if (!nm) return "";
		if (BANK_IFSC_ALIAS[nm]) return BANK_IFSC_ALIAS[nm];
		const exact = BANK_IFSC_LIST.find(([b]) => b === nm);
		if (exact) return exact[1];
		const hit = BANK_IFSC_LIST.find(([b]) => nm.includes(b) || (nm.length >= 4 && b.includes(nm)));
		return hit ? hit[1] : "";
	}

	let boot = null, doc = null, step = 1, lang = "English", modeOverride = "auto", liveMeta = {};
	let autosaveTimer = null, autosaveInFlight = false, autosaveStatusText = "";
	let stashedExp = null;

	const draftStorageKey = () => `eo_draft:${(boot && boot.user) || "anon"}:${(doc && doc.name) || "new"}`;

	function writeLocalBackup() {
		try {
			if (!doc || mode() !== "edit") return;
			const snap = { ...doc };
			delete snap.documents; delete snap.drive_folders; delete snap.submission_errors;
			delete snap.approval_errors; delete snap.approval_logs;
			localStorage.setItem(draftStorageKey(), JSON.stringify({ step, ts: Date.now(), data: snap }));
		} catch (e) {}
	}

	function clearLocalBackup() {
		try { localStorage.removeItem(draftStorageKey()); } catch (e) {}
	}

	function setSavePill(txt, tone = "#3f3f46") {
		autosaveStatusText = txt;
		const $el = $root.find("#rf-autosave-pill");
		if ($el.length) $el.text(txt).css("color", tone);
	}

	function scheduleAutosave() {
		if (!doc || mode() !== "edit") return;
		writeLocalBackup();
		if (!doc.name) {
			setSavePill("Saved locally (confirm Step 1 to submit)", "#3f3f46");
			return;
		}
		setSavePill("Saving...", "#78350f");
		clearTimeout(autosaveTimer);
		autosaveTimer = setTimeout(runAutosave, 1400);
	}

	async function runAutosave() {
		if (!doc || !doc.name || mode() !== "edit" || autosaveInFlight) return;
		autosaveInFlight = true;
		try {
			readDom();
			const payload = { ...doc };
			delete payload.documents; delete payload.drive_folders; delete payload.submission_errors;
			delete payload.approval_errors; delete payload.approval_logs;
			const res = await frappe.call({
				method: "employee_onboarding_app.employee_onboarding.api.onboarding.autosave_request",
				args: { request_name: doc.name, payload: JSON.stringify(payload), last_step: step },
				quiet: true,
			});
			const m = res && res.message;
			if (m && m.saved) {
				const t = new Date();
				const hh = String(t.getHours()).padStart(2, "0");
				const mm = String(t.getMinutes()).padStart(2, "0");
				doc.last_step = m.last_step || step;
				clearLocalBackup();
				setSavePill(`Auto-saved at ${hh}:${mm}`, "#065f46");
			}
		} catch (e) {
			writeLocalBackup();
			setSavePill("Offline — saved locally", "#78350f");
		} finally {
			autosaveInFlight = false;
		}
	}

	const opts = (list, cur, ph = "Select...") => `<option value="">${EO.esc(ph)}</option>` + (list || []).map((v) => {
		const val = typeof v === "string" ? v : v.name;
		const lbl = typeof v === "string" ? v : (v.division_name ? `${v.division_name}${v.active ? "" : " (Inactive)"}${v.in_scope === false ? " — Out of scope" : ""}` : v.name);
		return `<option value="${EO.esc(val)}" ${cur === val ? "selected" : ""}>${EO.esc(lbl)}</option>`;
	}).join("");

	const expThreshold = () => Number((boot && boot.experience_doc_threshold_years) ?? 1);
	const needsExperienceDocs = () => Boolean(doc.is_experienced) || Number(doc.total_experience || 0) > expThreshold();
	const isStep1Locked = () => Boolean(
		(doc && doc.employee_id) ||
		(doc && doc.name && !((boot && boot.permissions && boot.permissions.can_edit_any)))
	);

	const VERHOEFF_D = [
		[0,1,2,3,4,5,6,7,8,9],[1,2,3,4,0,6,7,8,9,5],[2,3,4,0,1,7,8,9,5,6],[3,4,0,1,2,8,9,5,6,7],[4,0,1,2,3,9,5,6,7,8],
		[5,9,8,7,6,0,4,3,2,1],[6,5,9,8,7,1,0,4,3,2],[7,6,5,9,8,2,1,0,4,3],[8,7,6,5,9,3,2,1,0,4],[9,8,7,6,5,4,3,2,1,0],
	];
	const VERHOEFF_P = [
		[0,1,2,3,4,5,6,7,8,9],[1,5,7,6,2,8,3,0,9,4],[5,8,0,3,7,9,6,1,4,2],[8,9,1,6,0,4,3,5,2,7],
		[9,4,5,3,1,2,6,8,7,0],[4,2,8,6,5,7,3,9,0,1],[2,7,9,3,8,0,6,4,1,5],[7,0,4,6,9,1,3,2,5,8],
	];
	const BLOCKED_PANS = new Set(["ABCDE1234F","AAAAA1111A","AAAAA0000A","XXXXX1234X","ABCPE1234F"]);

	function verhoeffCheck(num) {
		if (!/^\d+$/.test(num)) return false;
		let c = 0;
		for (let i = 0; i < num.length; i++) {
			c = VERHOEFF_D[c][VERHOEFF_P[i % 8][Number(num[num.length - 1 - i])]];
		}
		return c === 0;
	}

	function checkPanLive(raw, empName) {
		const pan = String(raw || "").trim().toUpperCase().replace(/\s+/g, "");
		if (!pan) return { show: false, ok: true, msg: "", color: "#3f3f46" };
		if (!/^[A-Z]{5}[0-9]{4}[A-Z]$/.test(pan)) return { show: true, ok: false, msg: "Expected 5 letters, 4 digits, 1 letter (e.g. ABCPK1234F).", color: "#881337" };
		if (BLOCKED_PANS.has(pan)) return { show: true, ok: false, msg: "Sample/placeholder PAN is not allowed.", color: "#881337" };
		if (pan[3] !== "P") return { show: true, ok: false, msg: `4th character must be 'P' (Individual), found '${pan[3]}'.`, color: "#881337" };
		const parts = String(empName || "").trim().toUpperCase().split(/\s+/).filter(Boolean);
		if (parts.length && !parts.some((w) => w[0] === pan[4])) {
			return { show: true, ok: true, msg: `Valid format · Check surname initial: PAN 5th letter is '${pan[4]}'.`, color: "#78350f" };
		}
		return { show: true, ok: true, msg: "Valid individual PAN format.", color: "#065f46" };
	}

	function checkAadhaarLive(raw) {
		const aad = String(raw || "").replace(/\D/g, "");
		if (!aad) return { show: false, ok: true, msg: "", color: "#3f3f46" };
		if (!/^[2-9]\d{11}$/.test(aad)) return { show: true, ok: false, msg: "Must be 12 digits starting with 2–9.", color: "#881337" };
		if (/^(\d)\1+$/.test(aad) || "01234567890123456789".includes(aad) || "98765432109876543210".includes(aad)) {
			return { show: true, ok: false, msg: "Repeated or sequential dummy digits are not allowed.", color: "#881337" };
		}
		if (!verhoeffCheck(aad)) return { show: true, ok: false, msg: "Invalid Aadhaar number (Verhoeff checksum failed — check for typos).", color: "#881337" };
		return { show: true, ok: true, msg: "Valid Aadhaar checksum.", color: "#065f46" };
	}

	function deptOptsHtml(company, branch, cur, ph = "— Optional —") {
		const m = (boot && boot.masters) || {};
		const compMap = m.company_department_map || {};
		const brMap = m.branch_department_map || {};
		const compDepts = company && Array.isArray(compMap[company]) ? compMap[company] : (m.departments || []);
		const brDepts = branch && Array.isArray(brMap[branch]) ? brMap[branch].filter((d) => !compDepts.length || compDepts.includes(d)) : [];
		const rest = compDepts.filter((d) => !brDepts.includes(d));
		const makeOpt = (v) => `<option value="${EO.esc(v)}" ${cur === v ? "selected" : ""}>${EO.esc(v)}</option>`;
		let html = `<option value="">${EO.esc(ph)}</option>`;
		if (brDepts.length) {
			html += `<optgroup label="${EO.esc(`Used in ${branch}`)}">${brDepts.map(makeOpt).join("")}</optgroup>`;
			if (rest.length) html += `<optgroup label="${EO.esc(company ? `Other in ${company}` : "Other Departments")}">${rest.map(makeOpt).join("")}</optgroup>`;
		} else {
			html += compDepts.map(makeOpt).join("");
		}
		if (cur && !compDepts.includes(cur)) html += makeOpt(cur);
		return html;
	}

	function desigOptsHtml(company, cur, ph = "Select...") {
		const m = (boot && boot.masters) || {};
		const all = m.designations || [];
		const compDesigs = company && m.company_designation_map && Array.isArray(m.company_designation_map[company])
			? m.company_designation_map[company]
			: [];
		const rest = all.filter((d) => !compDesigs.includes(d));
		const makeOpt = (v) => `<option value="${EO.esc(v)}" ${cur === v ? "selected" : ""}>${EO.esc(v)}</option>`;
		let html = `<option value="">${EO.esc(ph)}</option>`;
		if (compDesigs.length) {
			html += `<optgroup label="${EO.esc(`In ${company}`)}">${compDesigs.map(makeOpt).join("")}</optgroup>`;
			if (rest.length) html += `<optgroup label="Other Designations">${rest.map(makeOpt).join("")}</optgroup>`;
		} else {
			html += all.map(makeOpt).join("");
		}
		if (cur && !all.includes(cur) && !compDesigs.includes(cur)) html += makeOpt(cur);
		return html;
	}

	function suggestedBranchesForCompany(company, division) {
		const m = (boot && boot.masters) || {};
		const dmap = m.division_branch_map || {};
		if (division && Array.isArray(dmap[division]) && dmap[division].length) return dmap[division];
		const all = m.branches || [];
		const cmap = m.company_branch_map || {};
		if (company && Array.isArray(cmap[company]) && cmap[company].length) return cmap[company];
		return all;
	}

	function docRowByType(dt) {
		return (doc.documents || []).find((r) => r.document_type === dt && r.upload_status !== "Replaced") || null;
	}

	function inlineUploadCard(dt, label, hint, isMandatory) {
		const ex = docRowByType(dt);
		const canUploadNow = Boolean(doc.name && doc.employee_id && boot.drive_configured);
		const lockReason = !doc.name
			? "Save Step 1 draft first"
			: !doc.employee_id
				? "Waiting for Employee ID allocation"
				: !boot.drive_configured
					? "Google Drive not configured"
					: "";
		const btnLabel = ex && ex.upload_status === "Uploaded" ? "Replace" : ex && ex.upload_status === "Failed" ? "Retry" : `Upload ${label}`;
		const sz = EO.getDocSizeRangeKB(dt);
		return `<div class="eo-doc-row eo-inline-doc" data-dt="${EO.esc(dt)}" style="margin-top:10px;background:#fafafa;">
			<div>
				<div style="font-size:13.5px;font-weight:700;color:#09090b;">
					${EO.esc(label)} ${isMandatory ? `<span class="eo-badge eo-badge-warning">Required</span>` : `<span class="eo-badge eo-badge-neutral">Optional</span>`}
					${EO.badge(ex ? ex.upload_status : "Pending")}
				</div>
				<div style="font-size:12px;color:#3f3f46;margin-top:3px;">
					${EO.esc(hint)} · <strong>Max: ${sz.maxKB} KB</strong>
					${ex && ex.stored_file_name ? ` · <strong>${EO.esc(ex.stored_file_name)}</strong> (v${ex.version || 1}, ${EO.formatBytes(ex.file_size)})` : ""}
					${lockReason && !ex ? ` · <span style="color:#78350f;">${EO.esc(lockReason)}</span>` : ""}
					${ex && ex.last_error ? `<div style="color:#881337;">${EO.esc(ex.last_error)}</div>` : ""}
				</div>
			</div>
			<div class="eo-actions">
				<input type="file" class="doc-file" accept=".pdf,.jpg,.jpeg,.png" style="display:none;" data-dt="${EO.esc(dt)}" data-req="${isMandatory ? 1 : 0}" data-autosave="1"/>
				<button type="button" class="eo-btn eo-btn-sm eo-btn-primary doc-up" ${canUploadNow ? "" : "disabled"}>${EO.esc(btnLabel)}</button>
				${ex && (ex.upload_status === "Pending" || ex.upload_status === "Failed") && !ex.google_drive_file_id ? `<button type="button" class="eo-btn eo-btn-sm eo-btn-danger doc-rm" data-row="${EO.esc(ex.name)}">Remove</button>` : ""}
				${ex && ex.google_drive_file_id ? `<button type="button" class="eo-btn eo-btn-sm doc-prev" data-row="${EO.esc(ex.name)}" data-fn="${EO.esc(ex.stored_file_name)}" data-mt="${EO.esc(ex.mime_type)}">Preview</button>` : ""}
			</div>
		</div>`;
	}

	const emptyDoc = () => {
		const m = (boot && boot.masters) || {};
		const inScopeDivs = (m.divisions || []).filter((d) => d.active && d.in_scope !== false);
		const preDiv = inScopeDivs.length === 1 ? inScopeDivs[0].name : "";
		const preComp = preDiv ? (inScopeDivs[0].company || "") : ((m.companies || []).length === 1 ? m.companies[0] : "");
		const brCandidates = suggestedBranchesForCompany(preComp);
		const preBranch = brCandidates.length === 1 ? brCandidates[0] : ((m.branches || []).length === 1 ? m.branches[0] : "");
		return {
			name: "", status: "Employee ID Pending", employee_id: "", employee_name: "",
			company: preComp, division: preDiv, branch: preBranch, department: "", designation: "",
			post_applied_for: "", employment_type: "", date_of_joining: "", hrms_onboarding_template: "",
			date_of_birth: "", age: 0, gender: "", blood_group: "", marital_status: "", mobile_number: "",
			alternative_contact_number: "", email_id: "", father_name: "", mother_name: "", spouse_name: "",
			present_address: "", same_as_present_address: 0, permanent_address: "", pin_code: "",
			is_experienced: 0, salary_offered: "", annual_ctc: "", previous_employer: "",
			previous_employment_experience: "", total_experience: "", qualification: "", additional_qualification: "",
			pf_applicable: 0, esic_applicable: 0, uan_number: "", esic_number: "",
			pan_number: "", aadhaar_number: "", bank_name: "", bank_ifsc: "", bank_account_number: "",
			declaration_language: "English", disclaimer_acknowledged: 0, internal_transfer_consent: 0,
			terms_accepted: 0, additional_disclaimer_accepted: 0, intro_video_watched: 0, last_step: 1,
			documents: [], drive_folders: [], submission_errors: [], approval_errors: [], approval_logs: [],
		};
	};

	function mode() {
		const p = (boot && boot.permissions) || {};
		if (!doc.name) return "edit";
		const hrEdit = p.can_edit_any && !["Employee Created", "Rejected"].includes(doc.status);
		if (modeOverride === "edit" && (hrEdit || (EDITABLE.has(doc.status) && p.can_edit_draft))) return "edit";
		if (modeOverride === "review") return "review";
		if (p.is_hr && (!EDITABLE.has(doc.status) || doc.status === "Employee ID Pending")) return "review";
		return EDITABLE.has(doc.status) && p.can_edit_draft ? "edit" : "review";
	}

	function readDom() {
		[
			"employee_name","company","division","branch","department","designation","post_applied_for",
			"employment_type","date_of_joining","hrms_onboarding_template","date_of_birth","gender","blood_group",
			"marital_status","mobile_number","alternative_contact_number","email_id","father_name","mother_name","spouse_name",
			"present_address","permanent_address","pin_code","salary_offered","annual_ctc","previous_employer",
			"previous_employment_experience","total_experience","qualification","additional_qualification",
			"uan_number","esic_number","pan_number","aadhaar_number","bank_name","bank_ifsc","bank_account_number",
		].forEach((f) => {
			const $e = $root.find(`[data-f="${f}"]`);
			if (!$e.length) return;
			let val = $e.val();
			if (typeof val === "string" && !$e.is("select") && $e.attr("type") !== "email" && $e.attr("type") !== "date" && $e.attr("type") !== "number") {
				val = val.toUpperCase();
			}
			doc[f] = val;
		});
		["same_as_present_address","is_experienced","pf_applicable","esic_applicable","disclaimer_acknowledged","internal_transfer_consent","terms_accepted","additional_disclaimer_accepted"]
			.forEach((c) => { const $e = $root.find(`[data-f="${c}"]`); if ($e.length) doc[c] = $e.is(":checked") ? 1 : 0; });
		if (doc.same_as_present_address && doc.present_address) doc.permanent_address = doc.present_address;
		if (!$root.find("#rf-exp-chk").length && Number(doc.total_experience || 0) > expThreshold()) doc.is_experienced = 1;
		doc.last_step = step;
		doc.declaration_language = lang;
	}

	function confirmEmpIdRequestPopup() {
		return new Promise((resolve) => {
			let settled = false;
			const done = (v) => { if (!settled) { settled = true; resolve(v); } };
			const docChecklist = [
				["Aadhaar Card", "Required", "Always"],
				["PAN Card", "Required", "Always"],
				["Bank Passbook", "Required", "Always"],
				["Photograph", "Required", "Always"],
				["Class X Certificate", "Required", "Always"],
				["Signed Resume", "Required", "Always"],
				["Experience / Relieving Letter", "If applicable", "If you have work experience"],
				["Previous Salary Slips", "Optional", "If experienced"],
				["Educational Certs (XII / Grad / Other)", "If applicable", "If qualified beyond Class X"],
				["Cancelled Cheque", "If applicable", "If passbook unavailable"],
				["Technical Cert / Driving Licence", "If applicable", "If role requires"],
				["Family Aadhaar", "If applicable", "Only if approved (with note)"],
			];
			const html = `
				<div class="eo-confirm-body">
					<div class="eo-confirm-summary-bar">
						<div><div class="eo-confirm-lbl">Employee Name</div><div class="eo-confirm-val">${EO.esc(doc.employee_name)}</div></div>
						<div><div class="eo-confirm-lbl">Division</div><div class="eo-confirm-val">${EO.esc(doc.division)}</div></div>
						<div><div class="eo-confirm-lbl">Company</div><div class="eo-confirm-val">${EO.esc(doc.company)}</div></div>
						<div><div class="eo-confirm-lbl">Branch / Dept</div><div class="eo-confirm-val">${EO.esc([doc.branch, doc.department].filter(Boolean).join(" · "))}</div></div>
					</div>
					<div class="eo-confirm-warn">
						<strong>Locked after confirmation:</strong> Only HR Manager can edit Step 1 before ID allocation; after allocation, Step 1 is locked for everyone.
					</div>
					<div class="eo-confirm-head">Documents Checklist (PDF / JPG / PNG)</div>
					<div class="eo-table-wrap eo-confirm-table-wrap">
						<table class="eo-table eo-confirm-table">
							<thead><tr><th>Document Name</th><th>Required / If Applicable</th><th>Condition</th></tr></thead>
							<tbody>${docChecklist.map(([nm, req, cond]) => `<tr>
								<td><strong>${EO.esc(nm)}</strong></td>
								<td>${req === "Required" ? `<span class="eo-badge eo-badge-warning">Required</span>` : req === "If applicable" ? `<span class="eo-badge eo-badge-info">If applicable</span>` : `<span class="eo-badge eo-badge-neutral">Optional</span>`}</td>
								<td>${EO.esc(cond)}</td>
							</tr>`).join("")}</tbody>
						</table>
					</div>
					<div class="eo-confirm-note">
						<strong>Also keep ready:</strong> DOB (min 18 yrs), Gender, Blood Group, Mobile, Email, Address &amp; PIN, Designation, Employment Type, DOJ, PAN, Aadhaar, Bank Name, matching IFSC, Account No.
					</div>
				</div>`;
			const d = new frappe.ui.Dialog({
				title: "Confirm & Request Employee ID",
				size: "extra-large",
				fields: [{ fieldtype: "HTML", options: html }],
				primary_action_label: "Confirm & Request Emp ID",
				secondary_action_label: "Go Back & Edit",
				primary_action() { d.hide(); done(true); },
				secondary_action() { d.hide(); done(false); },
			});
			d.$wrapper.addClass("eo-confirm-modal");
			d.$wrapper.on("hidden.bs.modal", () => done(false));
			d.show();
		});
	}

	async function saveDraft(silent = false, targetStep = null) {
		readDom();
		const isFirstRequest = !doc.name;
		if (!doc.employee_name || !doc.division || !doc.branch) { frappe.msgprint(__("Employee Name, Division, and Branch are required.")); return false; }
		if (!doc.company) { const d = (boot.masters.divisions || []).find((x) => x.name === doc.division); if (d && d.company) doc.company = d.company; }
		if (!doc.company) { frappe.msgprint(__("Please select a Company (or ask HR to map one for this division).")); return false; }

		// Requirement #4: Pop-up checklist confirmation before creating Step 1 request for Employee ID
		if (isFirstRequest) {
			const confirmed = await confirmEmpIdRequestPopup();
			if (!confirmed) return false;
		}

		clearTimeout(autosaveTimer);
		const payload = { ...doc, last_step: targetStep || step };
		delete payload.documents; delete payload.drive_folders; delete payload.submission_errors; delete payload.approval_errors; delete payload.approval_logs;
		const r = await EO.api("onboarding.save_request", { payload: JSON.stringify(payload) }, { freeze: true, freeze_message: isFirstRequest ? "Requesting Employee ID..." : "Saving..." });
		doc.name = r.name;
		clearLocalBackup();
		const u = new URL(window.location.href); u.searchParams.set("name", doc.name); window.history.replaceState({}, "", u.toString());
		doc = await EO.api("onboarding.get_request_detail", { name: doc.name, for_edit: 1 });
		if (r.auto_allocated) frappe.show_alert({ message: __("Employee ID {0} auto-allocated & Drive folders created!", [r.employee_id]), indicator: "green" });
		else if (isFirstRequest) frappe.show_alert({ message: __("Request {0} submitted to HR for Employee ID allocation.", [doc.name]), indicator: "green" });
		else if (!silent) frappe.show_alert({ message: __("Saved ({0}).", [doc.name]), indicator: "green" });
		if (r.allocation_warning) frappe.msgprint({ title: __("Auto-allocation Skipped"), message: EO.esc(r.allocation_warning), indicator: "orange" });
		if (r.folder_warning) frappe.msgprint({ title: __("Drive Folder Warning"), message: EO.esc(r.folder_warning), indicator: "orange" });
		return true;
	}

	function missingRequiredDocs() {
		const uploaded = new Set(
			(doc.documents || [])
				.filter((r) => r.upload_status === "Uploaded" && r.google_drive_file_id)
				.map((r) => r.document_type)
		);
		const required = Array.isArray(doc.mandatory_documents) && doc.mandatory_documents.length
			? doc.mandatory_documents
			: (boot.document_catalog || [])
				.filter((it) => it.default_mandatory === "always" || (it.default_mandatory === "experienced" && needsExperienceDocs()))
				.map((it) => it.document_type);
		return required.filter((dt) => !uploaded.has(dt));
	}

	function fmtSec(s) {
		s = Math.max(0, Math.floor(Number(s || 0)));
		return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
	}

	function loadYouTubeIframeApi() {
		if (window.YT && window.YT.Player) return Promise.resolve(window.YT);
		if (window._eoYtApiPromise) return window._eoYtApiPromise;
		window._eoYtApiPromise = new Promise((resolve, reject) => {
			const prev = window.onYouTubeIframeAPIReady;
			window.onYouTubeIframeAPIReady = function () {
				if (typeof prev === "function") prev();
				resolve(window.YT);
			};
			const tag = document.createElement("script");
			tag.src = "https://www.youtube.com/iframe_api";
			tag.async = true;
			tag.onerror = () => {
				window._eoYtApiPromise = null;
				reject(new Error("Could not load YouTube Player API. Check internet access."));
			};
			document.head.appendChild(tag);
		});
		return window._eoYtApiPromise;
	}

	function openIntroVideoModal(forceLocalFallback = false) {
		return new Promise((resolve) => {
			const ytId = forceLocalFallback ? "" : String((boot && boot.intro_video_youtube_id) || "").trim();
			const useYouTube = Boolean(ytId);

			let finished = false;
			let started = false;
			let allowClose = false;
			let maxTime = 0;
			let ytPlayer = null;
			let pollTimer = null;

			const mediaMarkup = useYouTube
				? `<div id="eo-yt-player-host" class="eo-yt-host"></div>`
				: `<video id="eo-intro-video" playsinline preload="auto"
						controlsList="nodownload noplaybackrate noremoteplayback"
						disablePictureInPicture disableRemotePlayback>
						<source src="${INTRO_VIDEO_URL}?v=1" type="video/mp4"/>
						Your browser does not support HTML5 video playback.
					</video>`;

			const bodyHtml = `
				<div class="eo-video-stage" id="eo-vid-stage">
					${mediaMarkup}
					<div class="eo-video-start-overlay" id="eo-vid-overlay">
						<div class="eo-video-start-title">Welcome to Nagshanti Kia · Anusharan Group</div>
						<div class="eo-video-start-sub" id="eo-vid-sub">Please watch the complete company introduction video before proceeding to Declarations.</div>
						<div class="eo-actions" style="justify-content:center;">
							<button type="button" class="eo-video-start-btn" id="eo-vid-start">
								<svg viewBox="0 0 24 24" width="18" height="18" fill="currentColor" aria-hidden="true"><polygon points="6 4 20 12 6 20 6 4"></polygon></svg>
								<span>Start Video</span>
							</button>
							<button type="button" class="eo-btn eo-btn-sm" id="eo-vid-fallback" style="display:none;background:#27272a;color:#fafafa;border-color:#52525b;">Play Backup Video</button>
						</div>
					</div>
				</div>
				<div class="eo-video-progress-wrap">
					<div class="eo-video-progress-track"><div class="eo-video-progress-fill" id="eo-vid-bar"></div></div>
					<div class="eo-video-time" id="eo-vid-time">0:00 / --:--</div>
				</div>
				<div class="eo-video-foot">
					<div class="eo-video-note" id="eo-vid-note">Please watch the complete video to unlock Declarations (skip, mute, and close are disabled).</div>
					<button type="button" class="eo-btn eo-btn-success" id="eo-vid-proceed" disabled>Watched – Proceed to Declaration</button>
				</div>`;

			const d = new frappe.ui.Dialog({
				title: "Company Introduction — Nagshanti Kia (Mandatory)",
				size: "extra-large",
				static: true,
				fields: [{ fieldtype: "HTML", options: bodyHtml }],
			});
			d.$wrapper.addClass("eo-video-modal");
			d.$wrapper.find(".modal-footer").hide();

			// Non-closable modal until video finishes playing completely
			d.$wrapper.on("hide.bs.modal", (e) => {
				if (!allowClose) {
					e.preventDefault();
					e.stopImmediatePropagation();
					return false;
				}
			});
			const keyGuard = (e) => {
				if (!allowClose) {
					const k = (e.key || "").toLowerCase();
					if (["escape", " ", "arrowleft", "arrowright", "arrowup", "arrowdown", "m", "k", "j", "l", "f", "0", "1", "2", "3", "4", "5", "6", "7", "8", "9"].includes(k)) {
						e.preventDefault();
						e.stopPropagation();
					}
				}
			};
			document.addEventListener("keydown", keyGuard, true);

			d.show();
			if (d.$wrapper.data("bs.modal")) {
				d.$wrapper.data("bs.modal")._config.backdrop = "static";
				d.$wrapper.data("bs.modal")._config.keyboard = false;
			}
			d.$wrapper.on("contextmenu", (e) => { e.preventDefault(); return false; });

			const $overlay = d.$wrapper.find("#eo-vid-overlay");
			const $startBtn = d.$wrapper.find("#eo-vid-start");
			const $fallbackBtn = d.$wrapper.find("#eo-vid-fallback");
			const $sub = d.$wrapper.find("#eo-vid-sub");
			const $bar = d.$wrapper.find("#eo-vid-bar");
			const $time = d.$wrapper.find("#eo-vid-time");
			const $note = d.$wrapper.find("#eo-vid-note");
			const $proceed = d.$wrapper.find("#eo-vid-proceed");

			const cleanup = () => {
				if (pollTimer) { clearInterval(pollTimer); pollTimer = null; }
				document.removeEventListener("keydown", keyGuard, true);
				if (ytPlayer && typeof ytPlayer.destroy === "function") {
					try { ytPlayer.destroy(); } catch (e) {}
				}
			};

			const unlockComplete = (dur) => {
				finished = true;
				maxTime = dur || maxTime;
				if (pollTimer) { clearInterval(pollTimer); pollTimer = null; }
				$bar.css("width", "100%");
				$time.text(`${fmtSec(maxTime)} / ${fmtSec(maxTime)}`);
				$overlay.hide();
				$note.addClass("is-done").text("Completed! Click 'Watched – Proceed to Declaration' to continue.");
				$proceed.prop("disabled", false).focus();
			};

			$fallbackBtn.on("click", async () => {
				allowClose = true;
				cleanup();
				d.hide();
				const ok = await openIntroVideoModal(true);
				resolve(ok);
			});

			const showYtError = (msg) => {
				$overlay.find(".eo-video-start-title").text("Video Could Not Load");
				$sub.text(msg || "Unable to play this YouTube video (check internet connection or embedding permission).");
				$startBtn.hide();
				$fallbackBtn.show();
				$overlay.show();
			};

			if (useYouTube) {
				let ready = false;
				let wantPlay = false;

				const startPolling = () => {
					if (pollTimer) return;
					pollTimer = setInterval(() => {
						if (!ytPlayer || finished) return;
						try {
							if (typeof ytPlayer.isMuted === "function" && ytPlayer.isMuted()) ytPlayer.unMute();
							if (typeof ytPlayer.getVolume === "function" && ytPlayer.getVolume() < 100) ytPlayer.setVolume(100);
							if (typeof ytPlayer.getPlaybackRate === "function" && ytPlayer.getPlaybackRate() !== 1) ytPlayer.setPlaybackRate(1);
							const cur = Number(ytPlayer.getCurrentTime() || 0);
							const dur = Number(ytPlayer.getDuration() || 0);
							if (dur > 0) {
								if (cur > maxTime && cur - maxTime <= 1.8) {
									maxTime = cur;
								} else if (cur > maxTime + 1.8) {
									ytPlayer.seekTo(maxTime, true);
									return;
								}
								const pct = Math.min(100, (maxTime / dur) * 100);
								$bar.css("width", `${pct.toFixed(1)}%`);
								$time.text(`${fmtSec(maxTime)} / ${fmtSec(dur)}`);
							}
						} catch (e) {}
					}, 250);
				};

				loadYouTubeIframeApi()
					.then((YT) => {
						ytPlayer = new YT.Player("eo-yt-player-host", {
							width: "100%",
							height: "100%",
							videoId: ytId,
							playerVars: {
								controls: 0,
								disablekb: 1,
								fs: 0,
								rel: 0,
								modestbranding: 1,
								playsinline: 1,
								iv_load_policy: 3,
								origin: window.location.origin,
							},
							events: {
								onReady() {
									ready = true;
									try {
										const dur = Number(ytPlayer.getDuration() || 0);
										if (dur > 0) $time.text(`0:00 / ${fmtSec(dur)}`);
										ytPlayer.unMute();
										ytPlayer.setVolume(100);
									} catch (e) {}
									if (wantPlay) {
										started = true;
										$overlay.hide();
										ytPlayer.playVideo();
										startPolling();
									}
								},
								onStateChange(ev) {
									if (ev.data === YT.PlayerState.PLAYING) {
										started = true;
										$overlay.hide();
										startPolling();
										try { ytPlayer.unMute(); ytPlayer.setVolume(100); } catch (e) {}
									} else if (ev.data === YT.PlayerState.PAUSED) {
										if (started && !finished) {
											$overlay.find(".eo-video-start-title").text("Video Paused");
											$sub.text("Please resume and watch the entire video to continue to Declarations.");
											$startBtn.find("span").text("Resume Video");
											$startBtn.show();
											$overlay.show();
										}
									} else if (ev.data === YT.PlayerState.ENDED) {
										const dur = Number((ytPlayer && ytPlayer.getDuration()) || 0);
										if (dur > 0 && maxTime >= dur - 2.5) {
											unlockComplete(dur);
										} else {
											try {
												ytPlayer.seekTo(maxTime, true);
												ytPlayer.playVideo();
											} catch (e) {}
										}
									}
								},
								onError(ev) {
									const code = ev && ev.data;
									const reason = (code === 101 || code === 150)
										? "Embedding is disabled by the YouTube video owner. Ask HR to enable embedding or choose another video."
										: "Could not play the configured YouTube video. Check internet connectivity or use the backup video.";
									showYtError(reason);
								},
							},
						});
					})
					.catch((err) => showYtError(err.message));

				$startBtn.on("click", () => {
					wantPlay = true;
					if (!ready || !ytPlayer) {
						$startBtn.find("span").text("Loading Video...");
						return;
					}
					started = true;
					try { ytPlayer.unMute(); ytPlayer.setVolume(100); } catch (e) {}
					$overlay.hide();
					ytPlayer.playVideo();
					startPolling();
				});
			} else {
				const $v = d.$wrapper.find("#eo-intro-video");
				const video = $v[0];
				const enforceAudioAndSpeed = () => {
					if (video.muted) video.muted = false;
					if (video.volume < 1) video.volume = 1;
					if (video.playbackRate !== 1) video.playbackRate = 1;
				};
				$v.on("volumechange", enforceAudioAndSpeed);
				$v.on("ratechange", enforceAudioAndSpeed);
				$v.on("seeking", () => {
					if (!finished && Math.abs(video.currentTime - maxTime) > 0.75) video.currentTime = maxTime;
				});
				$v.on("timeupdate", () => {
					enforceAudioAndSpeed();
					const dur = video.duration || 60;
					if (video.currentTime > maxTime && video.currentTime - maxTime <= 1.8) maxTime = video.currentTime;
					else if (!finished && video.currentTime > maxTime + 1.8) { video.currentTime = maxTime; return; }
					$bar.css("width", `${Math.min(100, (maxTime / dur) * 100).toFixed(1)}%`);
					$time.text(`${fmtSec(maxTime)} / ${fmtSec(dur)}`);
				});
				$v.on("pause", () => {
					if (started && !finished && !video.ended) {
						$overlay.find(".eo-video-start-title").text("Video Paused");
						$sub.text("Please resume and watch the entire video to continue to Declarations.");
						$startBtn.find("span").text("Resume Video");
						$overlay.show();
					}
				});
				$v.on("ended", () => {
					const dur = video.duration || 60;
					if (maxTime >= dur - 2.0) unlockComplete(dur);
					else { video.currentTime = maxTime; video.play().catch(() => {}); }
				});
				$startBtn.on("click", () => {
					started = true;
					enforceAudioAndSpeed();
					$overlay.hide();
					video.play().catch((err) => {
						frappe.show_alert({ message: __("Please click Start Video again to enable playback: {0}", [err.message || "blocked"]), indicator: "orange" });
						$overlay.show();
					});
				});
			}

			$proceed.on("click", async () => {
				if (!finished) return;
				$proceed.addClass("is-busy").prop("disabled", true).html(`<span class="eo-btn-spinner" aria-hidden="true"></span> Saving...`);
				try {
					const r = await EO.api("onboarding.mark_intro_video_watched", { request_name: doc.name });
					doc.intro_video_watched = 1;
					doc.intro_video_watched_on = r.intro_video_watched_on;
				} catch (e) {
					$proceed.removeClass("is-busy").prop("disabled", false).text("Watched – Proceed to Declaration");
					return;
				}
				allowClose = true;
				cleanup();
				d.hide();
				resolve(true);
			});
		});
	}

	async function tryProceedPastDocuments(targetStep) {
		const missing = missingRequiredDocs();
		if (missing.length) {
			frappe.msgprint({
				title: __("Required Documents Missing"),
				message: __("Please upload all required documents before proceeding to Declarations:<ul style='margin:6px 0 0 18px;'>{0}</ul>", [
					missing.map((m) => `<li>${EO.esc(m)}</li>`).join(""),
				]),
				indicator: "orange",
			});
			return false;
		}
		if (!doc.intro_video_watched) {
			const watched = await openIntroVideoModal();
			if (!watched) return false;
		}
		step = targetStep;
		scheduleAutosave();
		render();
		return true;
	}

	async function reload() { if (doc && doc.name) doc = await EO.api("onboarding.get_request_detail", { name: doc.name, for_edit: boot.permissions.can_edit_draft || boot.permissions.can_edit_any ? 1 : 0 }); }

	function header(m) {
		const p = boot.permissions || {};
		const hrEdit = p.can_edit_any && !["Employee Created", "Rejected"].includes(doc.status);
		return `<div class="eo-header">
			<div><h1 class="eo-title">${doc.name ? EO.esc(doc.employee_name || doc.name) : "New Onboarding Request"}</h1>
			<p class="eo-subtitle">${doc.name ? `<span class="eo-mono">${EO.esc(doc.name)}</span>` : "Save Step 1 to request an Employee ID."} ${doc.employee_id ? ` · Employee ID: <strong class="eo-mono">${EO.esc(doc.employee_id)}</strong>` : ""}${m === "edit" ? ` · <span id="rf-autosave-pill" style="font-weight:600;color:#3f3f46;">${EO.esc(autosaveStatusText || (doc.name ? "Auto-save active" : ""))}</span>` : ""}</p></div>
			<div class="eo-actions">
				${EO.badge(doc.status)}
				${doc.name && (hrEdit || (p.is_hr && EDITABLE.has(doc.status))) ? `<button type="button" class="eo-btn eo-btn-sm" id="rf-mode">${m === "edit" ? "HR Review View" : "Edit Details"}</button>` : ""}
				${doc.name && p.can_delete && doc.status !== "Employee Created" ? `<button type="button" class="eo-btn eo-btn-sm eo-btn-danger" id="rf-del">Delete</button>` : ""}
				<a href="/desk/eo-requests" class="eo-btn eo-btn-sm">All Requests</a>
			</div>
		</div>
		${doc.status === "Clarification Required" && doc.clarification_remarks ? `<div class="eo-alert eo-alert-warning"><strong>HR Clarification Remarks:</strong> ${EO.esc(doc.clarification_remarks)}</div>` : ""}
		${doc.status === "Rejected" && doc.rejection_reason ? `<div class="eo-alert eo-alert-danger"><strong>Rejected:</strong> ${EO.esc(doc.rejection_reason)}</div>` : ""}
		${doc.status === "Employee Created" && doc.created_employee ? `<div class="eo-alert eo-alert-success"><strong>Employee Created:</strong> ${p.is_hr ? `<a class="eo-link eo-mono" href="/desk/employee/${encodeURIComponent(doc.created_employee)}">${EO.esc(doc.created_employee)}</a>` : `<strong class="eo-mono">${EO.esc(doc.created_employee)}</strong>`} ${doc.created_hrms_onboarding && p.is_hr ? ` · HRMS Checklist: <a class="eo-link" href="/desk/employee-onboarding/${encodeURIComponent(doc.created_hrms_onboarding)}">${EO.esc(doc.created_hrms_onboarding)}</a>` : ""}</div>` : ""}`;
	}

	function stepHtml() {
		const m = boot.masters || {}; const dec = boot.declarations || {}; const cat = boot.document_catalog || [];
		if (step === 1) {
			const locked = isStep1Locked();
			const disAttr = locked ? "disabled" : "";
			const roAttr = locked ? "readonly" : "";
			const allActiveDivs = (m.divisions || []).filter((x) => x.active || x.name === doc.division);
			const compDivs = doc.company ? allActiveDivs.filter((x) => !x.company || x.company === doc.company) : allActiveDivs;
			const divChoices = compDivs.length ? compDivs : allActiveDivs;
			const divObj = (m.divisions || []).find((x) => x.name === doc.division);
			const brList = suggestedBranchesForCompany(doc.company, doc.division);
			const scopeWarn = !locked && divObj && divObj.company && divObj.in_scope === false
				? `<div class="eo-alert eo-alert-warning" style="margin-top:0;"><strong>Out of scope:</strong> Division <strong>${EO.esc(divObj.division_name)}</strong> belongs to <strong>${EO.esc(divObj.company)}</strong>, which is outside your assigned company access. Please choose an authorised division.</div>`
				: "";
			const suggestHint = !locked && divObj && divObj.company && divObj.in_scope !== false
				? `<div style="font-size:12px;color:#065f46;font-weight:600;margin-top:4px;">Mapped to ${EO.esc(divObj.division_name)} (${brList.length} matching branch${brList.length === 1 ? "" : "es"}).</div>`
				: "";
			return `<div class="eo-card-title">1. Employee Identification</div>
				${locked ? `<div class="eo-alert eo-alert-info"><strong>Locked:</strong> ${doc.employee_id ? `Employee ID <strong class="eo-mono">${EO.esc(doc.employee_id)}</strong> has already been allocated. Step 1 identification details cannot be changed.` : "Step 1 identification details were confirmed and locked after requesting Employee ID. Only an HR Manager can edit before ID allocation."}</div>`
					: !doc.employee_id ? `<div class="eo-alert ${boot.auto_allocate_id_on_save ? "eo-alert-success" : "eo-alert-info"}">${boot.auto_allocate_id_on_save ? "<strong>Auto-allocation ON:</strong> Confirming Step 1 allocates the Employee ID and creates the Google Drive folders immediately." : "Fill Step 1 and click <strong>Draft &amp; Request Emp ID</strong>. HR will allocate the Employee ID before Step 2 unlocks."}</div>` : ""}
				${scopeWarn}
				<div class="eo-form-grid-2">
					<div class="eo-field"><label>Employee ID (read-only after allocation)</label><input class="eo-mono" value="${EO.esc(doc.employee_id || "Pending Allocation")}" readonly/></div>
					<div class="eo-field"><label>Enter Full Name (As per Aadhaar Card) <span class="eo-req">*</span></label><input data-f="employee_name" value="${EO.esc(doc.employee_name)}" placeholder="Full name as per Aadhaar card" ${roAttr}/></div>
					<div class="eo-field"><label>Company <span class="eo-req">*</span></label><select data-f="company" id="rf-comp" ${disAttr}>${opts(m.companies, doc.company)}</select></div>
					<div class="eo-field"><label>Branch <span class="eo-req">*</span></label><select data-f="branch" id="rf-br" ${disAttr}>${opts(brList, doc.branch)}</select></div>
					<div class="eo-field"><label>Division (ID Series) <span class="eo-req">*</span></label><select data-f="division" id="rf-div" ${disAttr}>${opts(divChoices, doc.division)}</select>${suggestHint}</div>
					<div class="eo-field"><label>Department (optional)</label><select data-f="department" id="rf-dept" ${disAttr}>${deptOptsHtml(doc.company, doc.branch, doc.department, "— Optional —")}</select></div>
				</div>`;
		}
		if (step === 2) {
			const sameAddr = Boolean(doc.same_as_present_address);
			const showSpouse = Boolean(doc.marital_status && doc.marital_status !== "Single");
			return `<div class="eo-card-title">2. Personal Information</div><div class="eo-form-grid-2">
				<div class="eo-field"><label>Date of Birth <span class="eo-req">*</span></label><input type="date" data-f="date_of_birth" value="${EO.esc(doc.date_of_birth)}"/><div id="rf-age-warn" style="display:${doc.age && doc.age < 18 ? "block" : "none"};font-size:12px;color:#881337;margin-top:4px;font-weight:600;">Employee must be at least 18 years old.</div><div id="rf-age-60-note" style="display:${doc.age && doc.age > 60 ? "block" : "none"};font-size:12px;color:#78350f;margin-top:4px;font-weight:600;">Note: Age is above 60 — HR must verify PF / EPS &amp; ESIC applicability during review.</div></div>
				<div class="eo-field"><label>Age (auto-calculated, min 18 yrs)</label><input id="rf-age" value="${doc.age ? `${doc.age} yrs` : "—"}" readonly/></div>
				<div class="eo-field"><label>Gender <span class="eo-req">*</span></label><select data-f="gender">${opts(m.genders, doc.gender)}</select></div>
				<div class="eo-field"><label>Blood Group</label><select data-f="blood_group">${opts(["A+","A-","B+","B-","AB+","AB-","O+","O-"], doc.blood_group)}</select></div>
				<div class="eo-field"><label>Marital Status</label><select id="rf-marital" data-f="marital_status">${opts(["Single","Married","Divorced","Widowed"], doc.marital_status)}</select></div>
				<div class="eo-field"><label>Mobile Number <span class="eo-req">*</span></label><input data-f="mobile_number" value="${EO.esc(doc.mobile_number)}" placeholder="10-digit mobile"/></div>
				<div class="eo-field"><label>Alternative Contact Number</label><input data-f="alternative_contact_number" value="${EO.esc(doc.alternative_contact_number)}"/></div>
				<div class="eo-field"><label>Email ID <span class="eo-req">*</span></label><input type="email" data-f="email_id" value="${EO.esc(doc.email_id)}"/></div>
				<div class="eo-field"><label>PIN Code <span class="eo-req">*</span></label><input class="eo-mono" data-f="pin_code" value="${EO.esc(doc.pin_code)}" placeholder="6 digits"/></div>
				<div class="eo-field"><label>Father's Name</label><input data-f="father_name" value="${EO.esc(doc.father_name)}"/></div>
				<div class="eo-field"><label>Mother's Name</label><input data-f="mother_name" value="${EO.esc(doc.mother_name)}"/></div>
				<div class="eo-field" id="rf-spouse-wrap" style="${showSpouse ? "" : "display:none;"}"><label>Spouse's Name</label><input id="rf-spouse" data-f="spouse_name" value="${EO.esc(showSpouse ? doc.spouse_name : "")}"/></div>
				<div class="eo-field eo-span-full"><label>Present Address <span class="eo-req">*</span></label><textarea id="rf-addr-pres" data-f="present_address">${EO.esc(doc.present_address)}</textarea></div>
				<div class="eo-field eo-span-full"><label class="eo-checkbox-row"><input type="checkbox" id="rf-addr-same" data-f="same_as_present_address" ${sameAddr ? "checked" : ""}/><span>Permanent address same as present</span></label></div>
				<div class="eo-field eo-span-full"><label>Permanent Address</label><textarea id="rf-addr-perm" data-f="permanent_address" ${sameAddr ? "readonly" : ""}>${EO.esc(sameAddr ? doc.present_address : doc.permanent_address)}</textarea></div>
			</div>`;
		}
		// Requirement #1: Removed HRMS Onboarding Checklist Template field from Step 3
		if (step === 3) {
			const desigHint = (boot.permissions && boot.permissions.is_hr && (m.designations || []).length <= 3)
				? `<div style="font-size:12px;color:#3f3f46;margin-top:4px;">Only ${(m.designations || []).length} designation(s) exist in ERPNext — <a class="eo-link" target="_blank" rel="noopener" href="/desk/designation">add more Designations</a>.</div>`
				: "";
			return `<div class="eo-card-title">3. Employment Details</div><div class="eo-form-grid-2">
			<div class="eo-field"><label>Designation <span class="eo-req">*</span></label><select data-f="designation">${desigOptsHtml(doc.company, doc.designation)}</select>${desigHint}</div>
			<div class="eo-field"><label>Employment Type <span class="eo-req">*</span></label><select data-f="employment_type">${opts(m.employment_types, doc.employment_type)}</select></div>
			<div class="eo-field"><label>Date of Joining <span class="eo-req">*</span></label><input type="date" data-f="date_of_joining" value="${EO.esc(doc.date_of_joining)}"/></div>
			<div class="eo-field"><label>Post Applied For</label><input data-f="post_applied_for" value="${EO.esc(doc.post_applied_for)}"/></div>
		</div>`;
		}
		if (step === 4) {
			const th = expThreshold();
			const overTh = Number(doc.total_experience || 0) > th;
			const showExp = Boolean(doc.is_experienced) || overTh;
			return `<div class="eo-card-title">4. Salary &amp; Experience</div><div class="eo-form-grid-2">
				<div class="eo-field eo-span-full"><label class="eo-checkbox-row"><input type="checkbox" id="rf-exp-chk" data-f="is_experienced" ${showExp ? "checked" : ""}/><span>Experienced candidate (requires Experience / Relieving Letter; Previous Salary Slips are optional)</span></label></div>
				<div class="eo-field"><label>Salary Offered (₹)</label><input type="number" data-f="salary_offered" value="${EO.esc(doc.salary_offered)}"/></div>
				<div class="eo-field"><label>Annual CTC (₹)</label><input type="number" data-f="annual_ctc" value="${EO.esc(doc.annual_ctc)}"/></div>
				<div class="eo-field"><label>Qualification</label><input data-f="qualification" value="${EO.esc(doc.qualification)}"/></div>
				<div class="eo-field rf-exp-only" style="${showExp ? "" : "display:none;"}"><label>Additional Qualification</label><input data-f="additional_qualification" value="${EO.esc(doc.additional_qualification)}"/></div>
				<div class="eo-field rf-exp-only" style="${showExp ? "" : "display:none;"}"><label>Previous Employer</label><input data-f="previous_employer" value="${EO.esc(doc.previous_employer)}"/></div>
				<div class="eo-field rf-exp-only" style="${showExp ? "" : "display:none;"}"><label>Total Experience (Years)</label><input type="number" step="0.1" min="0" id="rf-exp-yrs" data-f="total_experience" value="${EO.esc(doc.total_experience)}"/></div>
				<div class="eo-field eo-span-full rf-exp-only" style="${showExp ? "" : "display:none;"}"><label>Previous Employment Experience</label><textarea data-f="previous_employment_experience">${EO.esc(doc.previous_employment_experience)}</textarea></div>
			</div>
			<div id="rf-exp-docs" style="margin-top:18px;${showExp ? "" : "display:none;"}">
				<div style="font-size:13.5px;font-weight:700;color:#09090b;margin-bottom:4px;">Supporting Experience Documents</div>
				<div style="font-size:12px;color:#3f3f46;margin-bottom:6px;">${overTh ? `Total experience exceeds ${th} year(s) — Experience / Relieving Letter is required.` : "Upload previous employment documents directly to Google Drive."}</div>
				${inlineUploadCard("Previous Employer Documents", "Experience / Relieving Letter", "Folder: Previous Employment · PDF/JPG/PNG", true)}
				${inlineUploadCard("Previous Salary Slips", "Previous Salary Slips", "Folder: Previous Employment · Last 2 months' slips (optional)", false)}
			</div>`;
		}
		if (step === 5) {
			const pc = checkPanLive(doc.pan_number, doc.employee_name);
			const ac = checkAadhaarLive(doc.aadhaar_number);
			return `<div class="eo-card-title">5. Statutory Details</div>
			${Number(doc.age || 0) > 60 ? `<div class="eo-alert eo-alert-warning"><strong>Age ${EO.esc(doc.age)} yrs (&gt; 60) — Statutory Review Note:</strong> Please confirm PF / EPS (pension ceases at 58) and ESIC applicability with HR before checking PF/ESIC applicable.</div>` : ""}
			<div class="eo-form-grid-2">
				<div class="eo-field"><label class="eo-checkbox-row"><input type="checkbox" data-f="pf_applicable" ${doc.pf_applicable ? "checked" : ""}/><span>PF Applicable</span></label></div>
				<div class="eo-field"><label class="eo-checkbox-row"><input type="checkbox" data-f="esic_applicable" ${doc.esic_applicable ? "checked" : ""}/><span>ESIC Applicable</span></label></div>
				<div class="eo-field"><label>UAN Number (12 digits)</label><input class="eo-mono" data-f="uan_number" value="${EO.esc(doc.uan_number)}"/></div>
				<div class="eo-field"><label>ESIC Number (17 digits)</label><input class="eo-mono" data-f="esic_number" value="${EO.esc(doc.esic_number)}"/></div>
				<div class="eo-field"><label>PAN Number <span class="eo-req">*</span></label><input id="rf-pan" class="eo-mono" maxlength="10" data-f="pan_number" value="${EO.esc(doc.pan_number)}" placeholder="e.g. ABCPK1234F"/><div id="rf-pan-hint" style="font-size:12px;margin-top:4px;font-weight:600;color:${pc.color};display:${pc.show ? "block" : "none"};">${EO.esc(pc.msg)}</div></div>
				<div class="eo-field"><label>Aadhaar Number <span class="eo-req">*</span></label><input id="rf-aad" class="eo-mono" maxlength="12" data-f="aadhaar_number" value="${EO.esc(doc.aadhaar_number)}" placeholder="12-digit Aadhaar"/><div id="rf-aad-hint" style="font-size:12px;margin-top:4px;font-weight:600;color:${ac.color};display:${ac.show ? "block" : "none"};">${EO.esc(ac.msg)}</div></div>
			</div>
			<div style="margin-top:18px;">
				<div style="font-size:13.5px;font-weight:700;color:#09090b;margin-bottom:4px;">Required Identity Documents</div>
				${inlineUploadCard("PAN", "PAN Card", "Folder: Personal Documents · PDF/JPG/PNG", true)}
				${inlineUploadCard("Aadhaar", "Aadhaar Card", "Folder: Personal Documents · PDF/JPG/PNG", true)}
			</div>`;
		}
		if (step === 6) {
			const hasBank = Boolean(String(doc.bank_name || "").trim());
			const expected = getExpectedIfscPrefix(doc.bank_name);
			const curIfsc = hasBank ? String(doc.bank_ifsc || "").trim().toUpperCase() : "";
			const mismatch = Boolean(hasBank && expected && curIfsc.length >= 4 && !curIfsc.startsWith(expected));
			return `<div class="eo-card-title">6. Bank Details</div>
				<div class="eo-alert eo-alert-info">Start typing the Bank Name to see matching suggestions and auto-fill the IFSC prefix (e.g. type <strong>CAN</strong> → Canara Bank <strong>CNRB0...</strong>, <strong>KV</strong> → KVGB <strong>KVGB0...</strong>).</div>
				<div class="eo-form-grid-2">
					<div class="eo-field">
						<label>Bank Name <span class="eo-req">*</span></label>
						<div class="eo-suggest-wrap">
							<input id="rf-bank-name" autocomplete="off" data-f="bank_name" value="${EO.esc(doc.bank_name)}" placeholder="Start typing bank name..."/>
							<div id="rf-bank-menu" class="eo-suggest-menu" style="display:none;" role="listbox" aria-label="Bank name suggestions"></div>
						</div>
					</div>
					<div class="eo-field">
						<label>Bank IFSC <span class="eo-req">*</span></label>
						<input id="rf-bank-ifsc" class="eo-mono" data-f="bank_ifsc" maxlength="11" value="${EO.esc(curIfsc)}" ${hasBank ? "" : "disabled"} placeholder="${!hasBank ? "Enter Bank Name first" : expected ? `${expected}0001234` : "e.g. CNRB0001234"}"/>
						<div id="rf-ifsc-hint" style="font-size:12px;margin-top:4px;font-weight:600;color:${!hasBank ? "#3f3f46" : mismatch ? "#881337" : "#065f46"};display:${!hasBank || expected ? "block" : "none"};">${!hasBank ? "Enter Bank Name first to enable IFSC." : mismatch ? `Mismatch: ${EO.esc(doc.bank_name)} IFSC must start with '${expected}0'.` : (expected ? `Expected format: ${expected}0XXXXXX (11 characters)` : "")}</div>
					</div>
					<div class="eo-field eo-span-full"><label>Bank Account Number <span class="eo-req">*</span></label><input class="eo-mono" data-f="bank_account_number" value="${EO.esc(doc.bank_account_number)}" placeholder="9 to 18 digits"/></div>
				</div>
				<div style="margin-top:18px;">
					<div style="font-size:13.5px;font-weight:700;color:#09090b;margin-bottom:4px;">Required Bank Proof</div>
					${inlineUploadCard("Bank Passbook", "Bank Passbook", "Folder: Bank Documents · Front page with IFSC & Account No.", true)}
				</div>`;
		}
		if (step === 7) {
			if (!doc.name || !doc.employee_id) return `<div class="eo-card-title">7. Documents (Google Drive)</div><div class="eo-alert eo-alert-warning">Save Step 1 and wait for Employee ID allocation before uploading documents to Google Drive.</div>`;
			const byType = {}; (doc.documents || []).forEach((r) => { if (r.upload_status !== "Replaced") byType[r.document_type] = r; });
			const statusChip = (dt, label, goStep) => {
				const r = docRowByType(dt);
				return `<button type="button" class="eo-btn eo-btn-xs rf-jump" data-go="${goStep}">${EO.esc(label)}: ${r ? EO.esc(r.upload_status) : "Pending"}</button>`;
			};
			const remaining = cat.filter((it) => !INLINE_DOC_TYPES.has(it.document_type));
			return `<div class="eo-card-title"><span>7. Other Supporting Documents</span><div class="eo-actions">${doc.intro_video_watched ? `<span class="eo-badge eo-badge-success">Intro Video Watched</span>` : ""}<span style="font-size:12px;color:#3f3f46;font-weight:600;">PDF/JPG/PNG · Direct to Google Drive</span></div></div>
				<div class="eo-alert eo-alert-info" style="display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap;">
					<span><strong>Uploaded in their dedicated steps:</strong></span>
					<div class="eo-actions">
						${statusChip("PAN", "PAN", 5)}
						${statusChip("Aadhaar", "Aadhaar", 5)}
						${statusChip("Bank Passbook", "Bank Passbook", 6)}
						${needsExperienceDocs() ? `${statusChip("Previous Employer Documents", "Experience Letter", 4)}${statusChip("Previous Salary Slips", "Salary Slips", 4)}` : ""}
					</div>
				</div>
				<div class="eo-doc-list">${remaining.map((it) => {
					const ex = byType[it.document_type]; const req = it.default_mandatory === "always";
					const sz = EO.getDocSizeRangeKB(it.document_type);
					return `<div class="eo-doc-row" data-dt="${EO.esc(it.document_type)}">
						<div><div style="font-size:14px;font-weight:700;">${EO.esc(it.document_type)} ${req ? `<span class="eo-badge eo-badge-warning">Required</span>` : `<span class="eo-badge eo-badge-neutral">Optional</span>`} ${EO.badge(ex ? ex.upload_status : "Pending")}</div>
						<div style="font-size:12px;color:#3f3f46;margin-top:3px;">Folder: <strong>${EO.esc(it.destination_subfolder)}</strong> · <strong>Max: ${sz.maxKB} KB</strong> ${ex && ex.stored_file_name ? ` · ${EO.esc(ex.stored_file_name)} (v${ex.version || 1}, ${EO.formatBytes(ex.file_size)})` : ""} ${ex && ex.last_error ? `<div style="color:#881337;">${EO.esc(ex.last_error)}</div>` : ""}</div>
						${it.document_type === "Family Aadhaar" ? `<input class="doc-just" value="${EO.esc((ex && ex.justification) || "")}" placeholder="Justification required" style="margin-top:6px;min-height:34px;padding:4px 8px;border:1.5px solid #52525b;border-radius:6px;width:300px;max-width:100%;"/>` : ""}</div>
						<div class="eo-actions"><input type="file" class="doc-file" accept=".pdf,.jpg,.jpeg,.png" style="display:none;" data-dt="${EO.esc(it.document_type)}" data-req="${req ? 1 : 0}"/>
						<button type="button" class="eo-btn eo-btn-sm eo-btn-primary doc-up" ${boot.drive_configured ? "" : "disabled"}>${ex && ex.upload_status === "Uploaded" ? "Replace" : ex && ex.upload_status === "Failed" ? "Retry" : "Upload"}</button>
						${ex && (ex.upload_status === "Pending" || ex.upload_status === "Failed") && !ex.google_drive_file_id ? `<button type="button" class="eo-btn eo-btn-sm eo-btn-danger doc-rm" data-row="${EO.esc(ex.name)}">Remove</button>` : ""}
						${ex && ex.google_drive_file_id ? `<button type="button" class="eo-btn eo-btn-sm doc-prev" data-row="${EO.esc(ex.name)}" data-fn="${EO.esc(ex.stored_file_name)}" data-mt="${EO.esc(ex.mime_type)}">Preview</button>` : ""}</div>
					</div>`;
				}).join("")}</div>`;
		}
		if (step === 8) {
			const txt = lang === "Hindi" ? dec.hi : lang === "Kannada" ? dec.kn : dec.en;
			return `<div class="eo-card-title"><span>8. Declarations &amp; Consent</span><span class="eo-badge eo-badge-neutral">Version ${EO.esc(dec.version || "v1.0-DRAFT")}</span></div>
				<div class="eo-tabs">${["English","Hindi","Kannada"].map((l) => `<button type="button" class="eo-tab d-lang ${lang === l ? "active" : ""}" data-l="${l}">${l}</button>`).join("")}</div>
				<div class="eo-declaration-box">${EO.esc(txt || "Declaration text to be provided by HR / Legal in Settings.")}</div>
				${dec.additional ? `<div class="eo-declaration-box">${EO.esc(dec.additional)}</div>` : ""}
				<label class="eo-checkbox-row"><input type="checkbox" data-f="disclaimer_acknowledged" ${doc.disclaimer_acknowledged ? "checked" : ""}/><span>Employee disclaimer acknowledged (${EO.esc(lang)}) <span class="eo-req">*</span></span></label>
				<label class="eo-checkbox-row"><input type="checkbox" data-f="internal_transfer_consent" ${doc.internal_transfer_consent ? "checked" : ""}/><span>Consent for internal transfer during employment <span class="eo-req">*</span></span></label>
				<label class="eo-checkbox-row"><input type="checkbox" data-f="terms_accepted" ${doc.terms_accepted ? "checked" : ""}/><span>Acceptance of Terms &amp; Conditions <span class="eo-req">*</span></span></label>
				<label class="eo-checkbox-row"><input type="checkbox" data-f="additional_disclaimer_accepted" ${doc.additional_disclaimer_accepted ? "checked" : ""}/><span>Additional disclaimer accepted</span></label>`;
		}
		const errs = doc.submission_errors || [];
		const banner = !doc.name
			? `<div class="eo-alert eo-alert-warning"><strong>Not saved yet.</strong> Complete Step 1 and click <strong>Draft &amp; Request Emp ID</strong> first.</div>`
			: !doc.employee_id
				? `<div class="eo-alert eo-alert-warning"><strong>Waiting for Employee ID.</strong> HR must allocate the Employee ID before submission.</div>`
				: errs.length
					? `<div class="eo-alert eo-alert-warning"><strong>${errs.length} item(s) still required:</strong><ul style="margin:6px 0 0 18px;">${errs.map((e) => `<li>${EO.esc(e)}</li>`).join("")}</ul></div>`
					: `<div class="eo-alert eo-alert-success"><strong>Ready to submit!</strong> All required fields, declarations, and documents are complete.</div>`;
		return `<div class="eo-card-title">9. Review &amp; Submit for HR Verification</div>${banner}
			<div class="eo-kv-grid">
				<div><div class="eo-kv-label">Employee ID</div><div class="eo-kv-value eo-mono">${EO.esc(doc.employee_id || "Pending Allocation")}</div></div>
				<div><div class="eo-kv-label">Employee Name</div><div class="eo-kv-value">${EO.esc(doc.employee_name || "—")}</div></div>
				<div><div class="eo-kv-label">Company / Branch / Dept</div><div class="eo-kv-value">${EO.esc([doc.company, doc.branch, doc.department].filter(Boolean).join(" · ") || "—")}</div></div>
				<div><div class="eo-kv-label">DOJ</div><div class="eo-kv-value">${EO.formatDate(doc.date_of_joining)}</div></div>
				<div><div class="eo-kv-label">Documents Uploaded</div><div class="eo-kv-value">${(doc.documents || []).filter((d) => d.upload_status === "Uploaded").length}</div></div>
			</div>`;
	}

	function renderEdit() {
		const p = (boot && boot.permissions) || {};
		const hasEmpId = Boolean(doc.employee_id);
		const isClarif = doc.status === "Clarification Required";
		const canSub = doc.name && hasEmpId && ["Employee ID Allocated","Draft – Details Pending","Clarification Required"].includes(doc.status) && !(doc.submission_errors || []).length;
		const locked = isStep1Locked();
		const draftBtnLabel = !hasEmpId && !doc.name ? "Draft & Request Emp ID" : "Save Draft";
		const hideStep1Save = step === 1 && locked;
		const nextLocked = !hasEmpId && step === 1;
		const step9Action = p.is_hr
			? `<button type="button" class="eo-btn eo-btn-primary" id="rf-save-review" ${doc.name ? "" : "disabled"}>Save &amp; Open HR Review</button>`
			: `<button type="button" class="eo-btn eo-btn-success" id="rf-sub" ${canSub ? "" : "disabled"}>${isClarif ? "Resubmit to HR" : "Submit for HR Verification"}</button>`;
		return `${header("edit")}<div class="eo-steps">${STEPS.map((s, i) => `<button type="button" class="eo-step ${s.id === step ? "active" : s.id < step ? "done" : ""}" data-s="${s.id}" ${!hasEmpId && s.id > 1 ? 'title="Employee ID must be allocated first"' : ""}><span class="eo-step-num">${s.id}</span><span>${EO.esc(s.label)}</span></button>${i < STEPS.length - 1 ? `<div class="eo-step-line ${s.id < step ? "done" : ""}"></div>` : ""}`).join("")}</div>
			<div class="eo-card">${stepHtml()}<div class="eo-footer-bar">
				<div class="eo-actions"><button type="button" class="eo-btn" id="rf-prev" ${step <= 1 ? "disabled" : ""}>Back</button></div>
				<div class="eo-actions">
					${hideStep1Save ? "" : `<button type="button" class="eo-btn ${!hasEmpId && !doc.name ? "eo-btn-primary" : ""}" id="rf-save">${EO.esc(draftBtnLabel)}</button>`}
					${step < 9
						? `<button type="button" class="eo-btn ${hasEmpId || doc.name ? "eo-btn-primary" : ""}" id="rf-next" ${nextLocked ? 'disabled title="Allocate Employee ID before proceeding to Step 2"' : ""}>Save &amp; Next</button>`
						: step9Action}
				</div>
			</div></div>`;
	}

	function renderReview() {
		const p = boot.permissions || {};
		const docs = (doc.documents || []).filter((d) => d.upload_status !== "Replaced");
		const revBtn = (f) => p.can_reveal_sensitive ? `<button type="button" class="eo-btn eo-btn-xs eo-btn-ghost rf-rev" data-f="${f}">Reveal</button>` : "";
		const docRows = docs.length ? docs.map((r) => {
			const lm = liveMeta[r.name];
			return `<tr data-row="${EO.esc(r.name)}">
				<td><strong>${EO.esc(r.document_type)}</strong><div style="font-size:11.5px;color:#3f3f46;">${EO.esc(r.destination_subfolder || "")} · v${r.version || 1}</div></td>
				<td>${EO.esc(r.stored_file_name || "—")}<div style="font-size:11.5px;color:#3f3f46;">${EO.formatBytes(r.file_size)}</div></td>
				<td>${EO.badge(r.upload_status)} ${lm ? EO.badge(lm.status === "ok" ? (lm.trashed ? "Inactive" : "Connected") : "Failed") : ""}</td>
				<td>${r.google_drive_file_id ? `<div class="eo-actions"><button type="button" class="eo-btn eo-btn-xs doc-prev" data-row="${EO.esc(r.name)}" data-fn="${EO.esc(r.stored_file_name)}" data-mt="${EO.esc(r.mime_type)}">Preview</button><a class="eo-btn eo-btn-xs" target="_blank" rel="noopener" href="/api/method/employee_onboarding_app.employee_onboarding.api.documents.download_document?request_name=${encodeURIComponent(doc.name)}&row_name=${encodeURIComponent(r.name)}">Download</a></div>` : "—"}</td>
				<td><select class="v-st" ${p.can_verify ? "" : "disabled"} style="min-height:32px;padding:2px 6px;border:1.5px solid #52525b;border-radius:6px;"><option value="Pending" ${r.verification_status === "Pending" ? "selected" : ""}>Pending</option><option value="Verified" ${r.verification_status === "Verified" ? "selected" : ""}>Verified</option><option value="Rejected" ${r.verification_status === "Rejected" ? "selected" : ""}>Rejected</option></select></td>
				<td><input class="v-rm" value="${EO.esc(r.hr_remarks || "")}" placeholder="Remarks..." ${p.can_verify ? "" : "disabled"} style="min-height:32px;padding:4px 8px;border:1.5px solid #52525b;border-radius:6px;width:100%;min-width:160px;"/></td>
			</tr>`;
		}).join("") : `<tr><td colspan="6" class="eo-empty">No documents uploaded yet.</td></tr>`;

		const acts = [];
		if (p.can_allocate_id && doc.status === "Employee ID Pending") acts.push(`<button type="button" class="eo-btn eo-btn-primary" id="act-alloc">Allocate Employee ID</button>`);
		if (p.can_verify && doc.status === "Submitted for HR Verification") acts.push(`<button type="button" class="eo-btn" id="act-start">Start Verification</button>`);
		if (p.can_verify && doc.status === "HR Verification in Progress") acts.push(`<button type="button" class="eo-btn eo-btn-primary" id="act-ver" ${(doc.approval_errors || []).length ? "disabled" : ""}>Complete Verification</button>`);
		if (p.can_return && ["Submitted for HR Verification","HR Verification in Progress","Verified – Ready for Approval"].includes(doc.status)) acts.push(`<button type="button" class="eo-btn" id="act-ret">Return for Correction</button>`);
		if (p.can_reject && !["Employee Created","Rejected"].includes(doc.status)) acts.push(`<button type="button" class="eo-btn eo-btn-danger" id="act-rej">Reject</button>`);
		if (p.can_approve && doc.status === "Verified – Ready for Approval") acts.push(`<button type="button" class="eo-btn eo-btn-success" id="act-app">Approve &amp; Create Employee</button>`);

		return `${header("review")}
			${Number(doc.age || 0) > 60 ? `<div class="eo-alert eo-alert-warning"><strong>HR Statutory Notice — Employee Age is ${EO.esc(doc.age)} years (&gt; 60):</strong> Verify PF / EPS and ESIC applicability before creating the Employee record (EPS pension membership ceases at age 58; confirm new PF / ESIC account eligibility with payroll/compliance).</div>` : ""}
			<div class="eo-card"><div class="eo-card-title">1. Employee Summary</div><div class="eo-kv-grid">
				<div><div class="eo-kv-label">Employee ID</div><div class="eo-kv-value eo-mono"><strong>${EO.esc(doc.employee_id || "Pending")}</strong></div></div>
				<div><div class="eo-kv-label">Employee Name</div><div class="eo-kv-value">${EO.esc(doc.employee_name)}</div></div>
				<div><div class="eo-kv-label">Company</div><div class="eo-kv-value">${EO.esc(doc.company || "—")}</div></div>
				<div><div class="eo-kv-label">Division</div><div class="eo-kv-value">${EO.esc(doc.division || "—")}</div></div>
				<div><div class="eo-kv-label">Branch</div><div class="eo-kv-value">${EO.esc(doc.branch || "—")}</div></div>
				<div><div class="eo-kv-label">Department</div><div class="eo-kv-value">${EO.esc(doc.department || "—")}</div></div>
				<div><div class="eo-kv-label">Designation</div><div class="eo-kv-value">${EO.esc(doc.designation || "—")}</div></div>
				<div><div class="eo-kv-label">Employment Type</div><div class="eo-kv-value">${EO.esc(doc.employment_type || "—")}</div></div>
				<div><div class="eo-kv-label">Date of Joining</div><div class="eo-kv-value">${EO.formatDate(doc.date_of_joining)}</div></div>
			</div></div>
			<div class="eo-two-col">
				<div class="eo-card"><div class="eo-card-title">2. Personal Details</div><div class="eo-kv-grid">
					<div><div class="eo-kv-label">Date of Birth</div><div class="eo-kv-value">${EO.formatDate(doc.date_of_birth)}</div></div>
					<div><div class="eo-kv-label">Age</div><div class="eo-kv-value">${doc.age ? `${doc.age} yrs` : "—"}</div></div>
					<div><div class="eo-kv-label">Blood Group</div><div class="eo-kv-value">${EO.esc(doc.blood_group || "—")}</div></div>
					<div><div class="eo-kv-label">Mobile Number</div><div class="eo-kv-value eo-mono">${EO.esc(doc.mobile_number || "—")}</div></div>
					<div><div class="eo-kv-label">Alt Contact</div><div class="eo-kv-value eo-mono">${EO.esc(doc.alternative_contact_number || "—")}</div></div>
					<div><div class="eo-kv-label">Email</div><div class="eo-kv-value">${EO.esc(doc.email_id || "—")}</div></div>
					<div><div class="eo-kv-label">Father's Name</div><div class="eo-kv-value">${EO.esc(doc.father_name || "—")}</div></div>
					<div><div class="eo-kv-label">Mother's Name</div><div class="eo-kv-value">${EO.esc(doc.mother_name || "—")}</div></div>
					${doc.marital_status && doc.marital_status !== "Single" ? `<div><div class="eo-kv-label">Spouse's Name</div><div class="eo-kv-value">${EO.esc(doc.spouse_name || "—")}</div></div>` : ""}
					<div class="eo-span-full"><div class="eo-kv-label">Present Address</div><div class="eo-kv-value">${EO.esc(doc.present_address || "—")}${doc.pin_code ? ` — PIN: ${EO.esc(doc.pin_code)}` : ""}</div></div>
					<div class="eo-span-full"><div class="eo-kv-label">Permanent Address</div><div class="eo-kv-value">${EO.esc(doc.permanent_address || "—")}</div></div>
				</div></div>
				<div class="eo-card"><div class="eo-card-title">3. Employment &amp; Salary</div><div class="eo-kv-grid">
					<div><div class="eo-kv-label">Salary Offered</div><div class="eo-kv-value eo-mono">${EO.formatCurrency(doc.salary_offered)}</div></div>
					<div><div class="eo-kv-label">Annual CTC</div><div class="eo-kv-value eo-mono">${EO.formatCurrency(doc.annual_ctc)}</div></div>
					<div><div class="eo-kv-label">Experience</div><div class="eo-kv-value">${doc.is_experienced || Number(doc.total_experience || 0) > expThreshold() ? `${doc.total_experience || 0} yrs` : "Fresher"}</div></div>
					<div><div class="eo-kv-label">Qualification</div><div class="eo-kv-value">${EO.esc(doc.qualification || "—")}</div></div>
					<div class="eo-span-full"><div class="eo-kv-label">Previous Employer</div><div class="eo-kv-value">${EO.esc(doc.previous_employer || "—")}</div></div>
				</div></div>
			</div>
			<div class="eo-card"><div class="eo-card-title">4. Statutory &amp; Bank Details (Masked)</div><div class="eo-kv-grid">
				<div><div class="eo-kv-label">PF Applicable</div><div class="eo-kv-value">${doc.pf_applicable ? `<span class="eo-badge eo-badge-success">Yes</span>` : `<span class="eo-badge eo-badge-neutral">No</span>`}</div></div>
				<div><div class="eo-kv-label">ESIC Applicable</div><div class="eo-kv-value">${doc.esic_applicable ? `<span class="eo-badge eo-badge-success">Yes</span>` : `<span class="eo-badge eo-badge-neutral">No</span>`}</div></div>
				<div><div class="eo-kv-label">UAN Number</div><div class="eo-kv-value eo-mono">${EO.esc(doc.uan_number || "—")}</div></div>
				<div><div class="eo-kv-label">ESIC Number</div><div class="eo-kv-value eo-mono">${EO.esc(doc.esic_number || "—")}</div></div>
				<div><div class="eo-kv-label">PAN Number</div><div class="eo-kv-value eo-mono"><span id="rv-pan_number">${EO.esc(doc.masked_pan_number || "—")}</span>${doc.masked_pan_number ? revBtn("pan_number") : ""}</div></div>
				<div><div class="eo-kv-label">Aadhaar Number</div><div class="eo-kv-value eo-mono"><span id="rv-aadhaar_number">${EO.esc(doc.masked_aadhaar_number || "—")}</span>${doc.masked_aadhaar_number ? revBtn("aadhaar_number") : ""}</div></div>
				<div><div class="eo-kv-label">Bank Name</div><div class="eo-kv-value">${EO.esc(doc.bank_name || "—")}</div></div>
				<div><div class="eo-kv-label">Bank IFSC</div><div class="eo-kv-value eo-mono">${EO.esc(doc.bank_ifsc || "—")}</div></div>
				<div><div class="eo-kv-label">Account Number</div><div class="eo-kv-value eo-mono"><span id="rv-bank_account_number">${EO.esc(doc.masked_bank_account_number || "—")}</span>${doc.masked_bank_account_number ? revBtn("bank_account_number") : ""}</div></div>
			</div></div>
			<div class="eo-card">
				<div class="eo-card-title">
					<span>5. Document Verification</span>
					<div class="eo-actions">
						<span id="v-dirty" style="display:none;font-size:12px;color:#78350f;font-weight:700;">Unsaved changes</span>
						${doc.drive_folder_url && p.is_hr ? `<a class="eo-btn eo-btn-sm" target="_blank" rel="noopener" href="${EO.esc(doc.drive_folder_url)}">Open Drive Folder</a>` : ""}
						<button type="button" class="eo-btn eo-btn-sm" id="rf-meta" ${boot.drive_configured ? "" : "disabled"}>Refresh Drive Metadata</button>
						${p.can_verify && docs.length ? `<button type="button" class="eo-btn eo-btn-sm eo-btn-primary" id="v-save-all">Save All Verification</button>` : ""}
					</div>
				</div>
				<div class="eo-table-wrap"><table class="eo-table" id="v-table"><thead><tr><th>Category</th><th>File</th><th>Drive Status</th><th>Secure View</th><th>Verification</th><th>HR Remarks</th></tr></thead><tbody>${docRows}</tbody></table></div>
				${doc.drive_financial_year ? `<div style="font-size:12px;color:#3f3f46;margin-top:10px;">Drive path: <code>Anusharan Employee Records / ${EO.esc(doc.drive_financial_year)} / ${EO.esc(doc.company)} / ${EO.esc(doc.branch)}${doc.department ? ` / ${EO.esc(doc.department)}` : ""} / ${EO.esc(doc.employee_id || "")} - ${EO.esc(doc.employee_name || "")}</code></div>` : ""}
			</div>
			<div class="eo-card">
				<div class="eo-card-title">
					<span>6. Declarations</span>
					${p.can_view_logs ? `<a class="eo-link" style="font-size:12.5px;" href="/desk/eo-history?request=${encodeURIComponent(doc.name)}">View History</a>` : ""}
				</div>
				<p style="font-size:13.5px;color:#18181b;margin:0;">Language: <strong>${EO.esc(doc.declaration_language)}</strong> · Version: <strong>${EO.esc(doc.declaration_version || "—")}</strong> · Acknowledged: ${doc.acknowledged_on ? EO.esc(frappe.datetime.str_to_user(doc.acknowledged_on)) : "Pending"} (${EO.esc(doc.acknowledgement_method || "—")})</p>
			</div>
			<div class="eo-sticky-bar"><div><strong>7. HR Decision:</strong> ${EO.badge(doc.status)}</div><div class="eo-actions">${acts.join("")}</div></div>`;
	}

	function updateIfscHelper(autoPrefill = false) {
		const bName = String($root.find("#rf-bank-name").val() || "").trim();
		const expected = getExpectedIfscPrefix(bName);
		const $ifsc = $root.find("#rf-bank-ifsc");
		const $hint = $root.find("#rf-ifsc-hint");
		if (!$ifsc.length) return;
		if (!bName) {
			$ifsc.prop("disabled", true).val("").attr("placeholder", "Enter Bank Name first");
			doc.bank_ifsc = "";
			$hint.show().text("Enter Bank Name first to enable IFSC.").css("color", "#3f3f46");
			return;
		}
		$ifsc.prop("disabled", false).attr("placeholder", expected ? `${expected}0001234` : "e.g. CNRB0001234");
		let cur = String($ifsc.val() || "").trim().toUpperCase();
		if (autoPrefill && expected) {
			if (!cur || cur.length <= 5 || /^[A-Z]{4}0?$/.test(cur)) {
				cur = `${expected}0`;
				$ifsc.val(cur);
				doc.bank_ifsc = cur;
			}
		}
		if (!expected) {
			$hint.hide();
			return;
		}
		const mismatch = cur.length >= 4 && !cur.startsWith(expected);
		$hint.show();
		if (mismatch) {
			$hint.text(`Mismatch: ${bName.toUpperCase()} IFSC must start with '${expected}0'.`).css("color", "#881337");
		} else {
			$hint.text(`Expected format: ${expected}0XXXXXX (11 characters)`).css("color", "#065f46");
		}
	}

	function bind(m) {
		$root.find("#rf-mode").on("click", async () => { modeOverride = m === "edit" ? "review" : "edit"; if (modeOverride === "edit") await reload(); render(); });
		$root.find("#rf-del").on("click", async () => { if (!(await EO.confirm({ title: "Delete Request", message: `Delete '${doc.name}'?`, primaryLabel: "Delete", isDanger: true }))) return; clearLocalBackup(); await EO.api("onboarding.delete_request", { request_name: doc.name }, { freeze: true }); frappe.set_route("eo-requests"); });
		$root.find(".doc-prev").on("click", function () { EO.openPreview({ requestName: doc.name, rowName: $(this).data("row"), fileName: $(this).data("fn"), mimeType: $(this).data("mt") }); });
		if (m === "edit") {
			// Auto-uppercase every text input / textarea live (preserving cursor; excludes email)
			$root.find('input[type="text"]:not([readonly]), input:not([type]):not([readonly]), textarea:not([readonly])').on("input", function () {
				const cur = this.value;
				const up = cur.toUpperCase();
				if (cur !== up) {
					const s = this.selectionStart, e = this.selectionEnd;
					this.value = up;
					if (s != null && e != null) { try { this.setSelectionRange(s, e); } catch (err) {} }
				}
			});
			// Reliable debounced auto-save on every editable field change
			$root.find("[data-f]").on("input change", () => {
				scheduleAutosave();
			});
			// Hide & clear Spouse's Name when Marital Status is Single (or blank)
			$root.find("#rf-marital").on("change", function () {
				const st = $(this).val() || "";
				const show = Boolean(st && st !== "Single");
				$root.find("#rf-spouse-wrap").toggle(show);
				if (!show) {
					$root.find("#rf-spouse").val("");
					doc.spouse_name = "";
				}
				doc.marital_status = st;
				scheduleAutosave();
			});
			// Requirement #5: Auto-copy Present Address -> Permanent Address live
			$root.find("#rf-addr-same").on("change", function () {
				const checked = $(this).is(":checked");
				const $perm = $root.find("#rf-addr-perm");
				const pres = String($root.find("#rf-addr-pres").val() || "").toUpperCase();
				if (checked) {
					$perm.val(pres).prop("readonly", true);
					doc.permanent_address = pres;
				} else {
					$perm.prop("readonly", false);
				}
				doc.same_as_present_address = checked ? 1 : 0;
				scheduleAutosave();
			});
			$root.find("#rf-addr-pres").on("input", function () {
				if ($root.find("#rf-addr-same").is(":checked")) {
					const pres = String($(this).val() || "").toUpperCase();
					$root.find("#rf-addr-perm").val(pres);
					doc.permanent_address = pres;
				}
			});
			// Requirement #3: Custom typeahead bank dropdown (only shows matches for what user types)
			let bankIdx = -1;
			function closeBankMenu() {
				bankIdx = -1;
				$root.find("#rf-bank-menu").hide().empty();
			}
			function renderBankMatches(raw) {
				const q = String(raw || "").trim().toUpperCase();
				const $menu = $root.find("#rf-bank-menu");
				if (!q) { closeBankMenu(); return; }
				const aliasHit = BANK_IFSC_ALIAS[q] ? BANK_IFSC_LIST.find(([, p]) => p === BANK_IFSC_ALIAS[q]) : null;
				const matches = [];
				if (aliasHit) matches.push(aliasHit);
				BANK_IFSC_LIST.forEach((pair) => {
					if (matches.includes(pair)) return;
					const [name, prefix] = pair;
					if (name.includes(q) || prefix.includes(q) || (q.includes("KVGB") && prefix === "KVGB")) matches.push(pair);
				});
				const top = matches.slice(0, 6);
				if (!top.length) { closeBankMenu(); return; }
				bankIdx = -1;
				$menu.html(top.map(([name, prefix]) =>
					`<button type="button" class="eo-suggest-item" role="option" data-bank="${EO.esc(name)}" data-pref="${EO.esc(prefix)}"><span>${EO.esc(name)}</span><span class="eo-suggest-code">${EO.esc(prefix)}0...</span></button>`
				).join("")).show();
			}
			function pickBank(name, prefix) {
				$root.find("#rf-bank-name").val(name);
				doc.bank_name = name;
				closeBankMenu();
				updateIfscHelper(true);
				if (prefix && !doc.bank_ifsc) {
					$root.find("#rf-bank-ifsc").val(`${prefix}0`);
					doc.bank_ifsc = `${prefix}0`;
				}
				scheduleAutosave();
			}
			$root.find("#rf-bank-name").on("input", function () {
				renderBankMatches($(this).val());
				updateIfscHelper(true);
			});
			$root.find("#rf-bank-name").on("keydown", function (e) {
				const $items = $root.find("#rf-bank-menu .eo-suggest-item");
				if (!$items.length) return;
				if (e.key === "ArrowDown") {
					e.preventDefault();
					bankIdx = (bankIdx + 1) % $items.length;
					$items.removeClass("is-active").eq(bankIdx).addClass("is-active");
				} else if (e.key === "ArrowUp") {
					e.preventDefault();
					bankIdx = (bankIdx - 1 + $items.length) % $items.length;
					$items.removeClass("is-active").eq(bankIdx).addClass("is-active");
				} else if (e.key === "Enter" && bankIdx >= 0) {
					e.preventDefault();
					const $sel = $items.eq(bankIdx);
					pickBank($sel.data("bank"), $sel.data("pref"));
				} else if (e.key === "Escape") {
					closeBankMenu();
				}
			});
			$root.find("#rf-bank-menu").on("mousedown", ".eo-suggest-item", function (e) {
				e.preventDefault();
				pickBank($(this).data("bank"), $(this).data("pref"));
			});
			$root.find("#rf-bank-name").on("blur", () => setTimeout(closeBankMenu, 140));
			$root.find("#rf-bank-ifsc").on("input change", () => updateIfscHelper(false));

			$root.find("#rf-pan").on("input change", function () {
				const pc = checkPanLive($(this).val(), doc.employee_name);
				$root.find("#rf-pan-hint").toggle(pc.show).text(pc.msg).css("color", pc.color);
			});
			$root.find("#rf-aad").on("input change", function () {
				const ac = checkAadhaarLive($(this).val());
				$root.find("#rf-aad-hint").toggle(ac.show).text(ac.msg).css("color", ac.color);
			});
			$root.find("#rf-comp").on("change", function () {
				readDom();
				const matchingDivs = (boot.masters.divisions || []).filter((x) => x.active && x.company === doc.company);
				if (matchingDivs.length === 1) doc.division = matchingDivs[0].name;
				else if (!matchingDivs.some((x) => x.name === doc.division)) doc.division = "";
				const brs = suggestedBranchesForCompany(doc.company, doc.division);
				if (!brs.includes(doc.branch)) doc.branch = brs.length === 1 ? brs[0] : "";
				const compDepts = (boot.masters.company_department_map || {})[doc.company] || [];
				if (doc.department && compDepts.length && !compDepts.includes(doc.department)) doc.department = "";
				render();
			});
			$root.find("#rf-br").on("change", function () {
				readDom();
				const brUp = String(doc.branch || "").toUpperCase();
				const compDivs = (boot.masters.divisions || []).filter((x) => x.active && (!doc.company || x.company === doc.company));
				if (compDivs.length > 1) {
					const hit = compDivs.find((x) => {
						const code = String(x.division_code || "").toUpperCase();
						return code && brUp.includes(code);
					});
					if (hit) doc.division = hit.name;
				}
				render();
			});
			$root.find("#rf-div").on("change", function () {
				readDom();
				const d = (boot.masters.divisions || []).find((x) => x.name === doc.division);
				if (d && d.company && (boot.masters.companies || []).includes(d.company)) {
					doc.company = d.company;
					const brs = suggestedBranchesForCompany(doc.company, doc.division);
					doc.branch = brs.length === 1 ? brs[0] : (brs.includes(doc.branch) ? doc.branch : "");
				} else if (d && d.company) {
					doc.company = "";
				}
				render();
			});
			$root.find("#rf-exp-yrs").on("input change", function () {
				const yrs = parseFloat($(this).val() || "0") || 0;
				if (yrs > expThreshold()) {
					$root.find("#rf-exp-chk").prop("checked", true);
					doc.is_experienced = 1;
					$root.find(".rf-exp-only").show();
					$root.find("#rf-exp-docs").show();
				}
			});
			$root.find("#rf-exp-chk").on("change", function () {
				const checked = $(this).is(":checked");
				const expFields = ["previous_employer", "total_experience", "previous_employment_experience", "additional_qualification"];
				if (checked) {
					doc.is_experienced = 1;
					if (stashedExp) {
						expFields.forEach((k) => {
							const $f = $root.find(`[data-f="${k}"]`);
							if ($f.length && !String($f.val() || "").trim() && stashedExp[k]) {
								$f.val(stashedExp[k]);
								doc[k] = stashedExp[k];
							}
						});
					}
				} else {
					stashedExp = {};
					expFields.forEach((k) => {
						const $f = $root.find(`[data-f="${k}"]`);
						stashedExp[k] = $f.length ? $f.val() : doc[k];
					});
					doc.is_experienced = 0;
					doc.total_experience = 0;
					$root.find("#rf-exp-yrs").val("");
					$root.find('[data-f="previous_employer"], [data-f="previous_employment_experience"], [data-f="additional_qualification"]').val("");
					doc.previous_employer = "";
					doc.previous_employment_experience = "";
					doc.additional_qualification = "";
				}
				$root.find(".rf-exp-only").toggle(checked);
				$root.find("#rf-exp-docs").toggle(checked);
				scheduleAutosave();
			});
			$root.find('[data-f="date_of_birth"]').on("change", function () {
				const v = $(this).val();
				if (v) {
					const b = new Date(v), t = new Date();
					let a = t.getFullYear() - b.getFullYear();
					if (t.getMonth() < b.getMonth() || (t.getMonth() === b.getMonth() && t.getDate() < b.getDate())) a--;
					$root.find("#rf-age").val(`${a} yrs`);
					$root.find("#rf-age-warn").toggle(a < 18);
					$root.find("#rf-age-60-note").toggle(a > 60);
				} else {
					$root.find("#rf-age").val("—");
					$root.find("#rf-age-warn").hide();
					$root.find("#rf-age-60-note").hide();
				}
			});
			$root.find(".d-lang").on("click", function () { readDom(); lang = $(this).data("l"); render(); });
			$root.find(".eo-step").on("click", async function () {
				const target = Number($(this).data("s"));
				if (!doc.employee_id && target > 1) {
					frappe.show_alert({ message: __("Click 'Draft & Request Emp ID' and wait for HR to allocate the Employee ID first."), indicator: "orange" });
					return;
				}
				if (target >= 8 && !doc.intro_video_watched && !(boot.permissions && boot.permissions.is_hr)) {
					readDom();
					if (step === 7 || target === 8) {
						await tryProceedPastDocuments(target);
						return;
					}
				}
				readDom();
				step = target;
				scheduleAutosave();
				render();
			});
			$root.find(".rf-jump").on("click", function () { readDom(); step = Number($(this).data("go")); scheduleAutosave(); render(); });
			$root.find("#rf-prev").on("click", () => { readDom(); if (step > 1) { step--; scheduleAutosave(); render(); } });
			$root.find("#rf-save").on("click", async () => { if (await saveDraft(false, step)) render(); });
			$root.find("#rf-next").on("click", async () => {
				const nextStep = step < 9 ? step + 1 : 9;
				if (step === 7) {
					if (!(await saveDraft(true, 7))) return;
					if (!doc.intro_video_watched && !(boot.permissions && boot.permissions.is_hr)) {
						await tryProceedPastDocuments(8);
						return;
					}
					if (!doc.intro_video_watched && (boot.permissions && boot.permissions.is_hr)) {
						// Even HR testing Step 7->8 sees the video unless already watched (so HR can preview/test it too!)
						await tryProceedPastDocuments(8);
						return;
					}
				}
				if (await saveDraft(true, nextStep)) { step = nextStep; render(); }
			});
			$root.find(".doc-rm").on("click", async function () { await EO.api("onboarding.remove_pending_document", { request_name: doc.name, row_name: $(this).data("row") }, { freeze: true }); await reload(); render(); });
			$root.find(".doc-up").on("click", function () { $(this).siblings(".doc-file").trigger("click"); });
			$root.find(".doc-file").on("change", async function () {
				const f = this.files && this.files[0]; if (!f) return;
				const docType = $(this).data("dt");
				if (!EO.validateUploadSize(docType, f)) {
					this.value = "";
					return;
				}
				const autoSave = String($(this).data("autosave") || "") === "1";
				if (autoSave) {
					const ok = await saveDraft(true, step);
					if (!ok) { this.value = ""; return; }
				}
				frappe.dom.freeze("Uploading to Google Drive...");
				try {
					await EO.uploadDocument({ requestName: doc.name, documentType: docType, file: f, isMandatory: $(this).data("req"), justification: $(this).closest(".eo-doc-row").find(".doc-just").val() || "" });
					frappe.show_alert({ message: __("Uploaded to Google Drive."), indicator: "green" });
				} catch (e) { frappe.msgprint({ title: __("Upload Failed"), message: EO.esc(e.message), indicator: "red" }); }
				finally { this.value = ""; frappe.dom.unfreeze(); await reload(); render(); }
			});
			$root.find("#rf-save-review").on("click", async () => {
				if (await saveDraft(true, step)) {
					modeOverride = "review";
					render();
				}
			});
			$root.find("#rf-sub").on("click", async () => {
				const isClarif = doc.status === "Clarification Required";
				const ok = await EO.confirm({
					title: isClarif ? "Resubmit to HR" : "Submit to HR",
					message: isClarif ? "Resubmit this corrected request to HR for verification?" : "Submit this request for HR verification?",
					primaryLabel: isClarif ? "Resubmit" : "Submit",
				});
				if (!ok) return;
				clearLocalBackup();
				await EO.api("onboarding.submit_for_hr_verification", { request_name: doc.name }, { freeze: true });
				await reload();
				modeOverride = "auto";
				render();
			});
		} else {
			$root.find(".rf-rev").on("click", async function () { const f = $(this).data("f"); const r = await EO.api("onboarding.reveal_sensitive_field", { request_name: doc.name, fieldname: f }); $root.find(`#rv-${f}`).text(r.value || "—"); $(this).remove(); });
			$root.find("#rf-meta").on("click", async () => { const r = await EO.api("documents.refresh_document_metadata", { request_name: doc.name, force: 1 }, { freeze: true }); liveMeta = {}; (r || []).forEach((x) => (liveMeta[x.row_name] = x)); render(); });
			$root.find(".v-st, .v-rm").on("change input", () => { $root.find("#v-dirty").show(); });
			$root.find("#v-save-all").on("click", async () => {
				const items = [];
				$root.find("#v-table tbody tr[data-row]").each(function () {
					const $tr = $(this);
					items.push({ row_name: $tr.data("row"), verification_status: $tr.find(".v-st").val(), hr_remarks: $tr.find(".v-rm").val() || "" });
				});
				if (!items.length) return;
				const r = await EO.api("onboarding.save_all_verifications", { request_name: doc.name, items: JSON.stringify(items) }, { freeze: true, freeze_message: "Saving verification..." });
				frappe.show_alert({ message: r.updated ? __("Saved {0} document update(s).", [r.updated]) : __("No changes to save."), indicator: "green" });
				await reload(); render();
			});
			$root.find("#act-alloc").on("click", async function () {
				if (!(await EO.confirm({ title: "Allocate Employee ID", message: `Allocate next Employee ID for division '${doc.division}'?`, primaryLabel: "Allocate" }))) return;
				const $btn = $(this).addClass("is-busy").prop("disabled", true).html(`<span class="eo-btn-spinner" aria-hidden="true"></span> Allocating...`);
				try {
					const r = await EO.api("employee_id.allocate_employee_id", { request_name: doc.name });
					const extra = r.folder_status === "queued" ? " · Drive folders creating in background" : "";
					frappe.show_alert({ message: __("Allocated {0}{1}", [r.employee_id, extra]), indicator: "green" });
					await reload();
					render();
				} catch (e) {
					$btn.removeClass("is-busy").prop("disabled", false).text("Allocate Employee ID");
				}
			});
			$root.find("#act-start").on("click", async () => { await EO.api("onboarding.start_verification", { request_name: doc.name }); await reload(); render(); });
			$root.find("#act-ver").on("click", async () => { await EO.api("onboarding.mark_verified_ready_for_approval", { request_name: doc.name }); await reload(); render(); });
			$root.find("#act-ret").on("click", async () => { const rm = await EO.promptText({ title: "Return for Correction", label: "Clarification Remarks", primaryLabel: "Return" }); if (!rm) return; await EO.api("onboarding.return_for_correction", { request_name: doc.name, remarks: rm }); await reload(); render(); });
			$root.find("#act-rej").on("click", async () => { const rs = await EO.promptText({ title: "Reject Request", label: "Rejection Reason", primaryLabel: "Reject", isDanger: true }); if (!rs) return; await EO.api("onboarding.reject_request", { request_name: doc.name, reason: rs }); await reload(); render(); });
			$root.find("#act-app").on("click", async () => { if (!(await EO.confirm({ title: "Approve & Create Employee", message: `Create Employee master '${doc.employee_id}' for ${doc.employee_name}?`, primaryLabel: "Approve & Create Employee" }))) return; const r = await EO.api("employee_creation.create_employee_from_onboarding", { request_name: doc.name }, { freeze: true }); frappe.show_alert({ message: r.already_created ? __("Already created: {0}", [r.employee]) : __("Employee {0} created!", [r.employee]), indicator: "green" }); await reload(); render(); });
		}
	}

	function render() { $nav.html(EO.renderNav("eo-request-form", boot)); const m = mode(); $root.html(m === "edit" ? renderEdit() : renderReview()); bind(m); }

	function restoreLocalIfPresent() {
		try {
			const raw = localStorage.getItem(draftStorageKey());
			if (!raw) return false;
			const parsed = JSON.parse(raw);
			if (!parsed || !parsed.data) return false;
			// Only restore onto editable drafts (never overwrite locked/terminal records)
			if (doc.name && !EDITABLE.has(doc.status)) { clearLocalBackup(); return false; }
			const locked = isStep1Locked();
			Object.keys(parsed.data).forEach((k) => {
				if (["name", "status", "employee_id", "documents", "drive_folders"].includes(k)) return;
				if (locked && ["employee_name", "company", "division", "branch", "department"].includes(k)) return;
				const v = parsed.data[k];
				if (v !== undefined && v !== null && v !== "") doc[k] = v;
			});
			if (parsed.step && (!doc.employee_id ? parsed.step === 1 : true)) {
				step = Math.max(1, Math.min(9, Number(parsed.step) || 1));
			}
			setSavePill("Recovered unsaved local progress", "#78350f");
			return true;
		} catch (e) {
			return false;
		}
	}

	function resetToNew() {
		clearTimeout(autosaveTimer);
		frappe.route_options = null;
		step = 1;
		modeOverride = "edit";
		liveMeta = {};
		autosaveStatusText = "";
		stashedExp = null;
		doc = emptyDoc();
		lang = "English";
		page.set_title("New Onboarding Request");
		frappe.utils.set_title("New Onboarding Request");
		render();
	}

	async function init() {
		clearTimeout(autosaveTimer);
		const optsRoute = frappe.route_options || {};
		const isForcedNew = Boolean(optsRoute.eo_new) || EO.getParam("new") === "1";
		const nm = isForcedNew ? "" : (EO.getParam("name") || optsRoute.name || "");
		if (nm) $root.html(EO.skeletonDetail());
		else $root.html(EO.skeletonPage(240, 4));
		boot = await EO.loadBootstrap(false);
		frappe.route_options = null;
		if (isForcedNew) {
			window.history.replaceState({}, "", "/desk/eo-request-form");
			resetToNew();
			return;
		}
		modeOverride = nm ? "auto" : "edit";
		liveMeta = {};
		autosaveStatusText = "";
		stashedExp = null;
		doc = nm
			? await EO.api("onboarding.get_request_detail", { name: nm, for_edit: boot.permissions.can_edit_draft || boot.permissions.can_edit_any ? 1 : 0 })
			: emptyDoc();
		// Resume directly at DB-persisted last_step (if Employee ID exists)
		step = doc.name && doc.employee_id ? Math.max(1, Math.min(9, Number(doc.last_step) || 1)) : 1;
		if (doc.name && EDITABLE.has(doc.status)) {
			const recovered = restoreLocalIfPresent();
			if (recovered) scheduleAutosave();
		}
		lang = doc.declaration_language || "English";
		page.set_title(doc.name ? (doc.employee_name || doc.name) : "New Onboarding Request");
		frappe.utils.set_title(doc.name ? (doc.employee_name || doc.name) : "New Onboarding Request");
		render();
	}

	window._eoResetNewRequest = resetToNew;
	wrapper._eoInit = init;
	await init();
};
frappe.pages["eo-request-form"].on_page_show = (w) => { if (w._eoInit) w._eoInit(); };
