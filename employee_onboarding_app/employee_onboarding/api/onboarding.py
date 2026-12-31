# Copyright (c) 2026, Adithya and contributors
# For license information, please see license.txt

from __future__ import annotations

import json

import frappe
from frappe import _
from frappe.utils import now_datetime

from employee_onboarding_app.employee_onboarding.integrations.google_drive.oauth import is_drive_configured
from employee_onboarding_app.employee_onboarding.services.audit_service import (
	log_approval_event,
	log_integration_event,
)
from employee_onboarding_app.employee_onboarding.services.cache_service import (
	TTL_DASHBOARD,
	TTL_MASTERS,
	dashboard_key,
	get_or_set,
	invalidate_all,
	invalidate_dashboards,
	masters_key,
)
from employee_onboarding_app.employee_onboarding.services.notification_service import (
	notify_hr_team,
	notify_request_owner,
)
from employee_onboarding_app.employee_onboarding.services.permission_service import (
	assert_can_access_request,
	assert_company_branch_access,
	get_permission_flags,
	get_request_permission_query_conditions,
	get_user_scope,
	is_admin,
	mask_aadhaar,
	mask_bank_account,
	mask_pan,
	require_flag,
)
from employee_onboarding_app.employee_onboarding.services.validation_service import (
	DOCUMENT_CATALOG,
	extract_youtube_video_id,
	get_mandatory_document_types,
	validate_ready_for_approval,
	validate_ready_for_submission,
)
from employee_onboarding_app.employee_onboarding.workflows.onboarding import (
	BRANCH_EDITABLE_STATUSES,
	STATUS_CLARIFICATION,
	STATUS_CREATED,
	STATUS_DRAFT,
	STATUS_ID_ALLOCATED,
	STATUS_ID_PENDING,
	STATUS_IN_VERIFICATION,
	STATUS_REJECTED,
	STATUS_SUBMITTED,
	STATUS_VERIFIED,
	assert_transition,
)

EDITABLE_FIELDS = {
	"employee_name", "company", "division", "branch", "department", "designation",
	"post_applied_for", "employment_type", "date_of_joining", "hrms_onboarding_template",
	"date_of_birth", "gender", "blood_group", "marital_status", "mobile_number", "alternative_contact_number",
	"email_id", "father_name", "mother_name", "spouse_name", "present_address", "same_as_present_address",
	"permanent_address", "pin_code",
	"is_experienced", "salary_offered", "annual_ctc", "previous_employer",
	"previous_employment_experience", "total_experience", "qualification", "additional_qualification",
	"pf_applicable", "esic_applicable", "uan_number", "esic_number",
	"pan_number", "aadhaar_number", "bank_name", "bank_ifsc", "bank_account_number",
	"declaration_language", "disclaimer_acknowledged", "internal_transfer_consent",
	"terms_accepted", "additional_disclaimer_accepted", "applicable_options_json", "last_step",
}

LOCKED_STEP1_FIELDS = {"employee_name", "company", "division", "branch", "department"}


def _scoped_names(doctype: str, allowed: list[str] | None) -> list[str]:
	filters = {"name": ["in", allowed]} if allowed is not None else {}
	return frappe.get_all(doctype, filters=filters, pluck="name", order_by="name asc")


def _build_company_branch_map(companies: list[str], branches: list[str]) -> dict[str, list[str]]:
	"""Dynamically map each Company -> matching Branches (Employee usage + Company.abbr prefix)."""
	bset = set(branches)
	cmap: dict[str, set[str]] = {c: set() for c in companies}
	if not companies or not branches:
		return {c: [] for c in companies}

	# 1. Observed pairs from existing Employee records
	rows = frappe.db.sql(
		"SELECT DISTINCT company, branch FROM `tabEmployee` WHERE IFNULL(branch, '') != '' AND IFNULL(company, '') != ''",
		as_dict=True,
	)
	for r in rows:
		if r.company in cmap and r.branch in bset:
			cmap[r.company].add(r.branch)

	# 2. Match Branch names by Company abbr (e.g. AE -> AE, NCPL -> NCPL GOKAK, NALLP -> NALLP HVR)
	abbrs = {
		r.name: (r.abbr or "").strip().upper()
		for r in frappe.get_all("Company", filters={"name": ["in", companies]}, fields=["name", "abbr"])
	}
	for c in companies:
		abbr = abbrs.get(c, "")
		if not abbr:
			continue
		for b in branches:
			bu = b.strip().upper()
			if bu == abbr or bu.startswith(f"{abbr} ") or bu.startswith(f"{abbr}-"):
				cmap[c].add(b)

	return {c: sorted(v) for c, v in cmap.items()}


@frappe.whitelist()
def get_bootstrap_data() -> dict:
	perms = get_permission_flags()
	scope = get_user_scope()
	s = frappe.get_single("Employee Onboarding Settings")

	def _load():
		companies = _scoped_names("Company", scope["companies"])
		branches = _scoped_names("Branch", scope["branches"])
		allowed_comps = set(scope["companies"]) if scope["companies"] else None
		divisions_all = frappe.get_all(
			"Onboarding Division",
			fields=["name", "division_name", "division_code", "company", "id_series", "active"],
			order_by="division_name asc",
		)
		divisions = []
		for d in divisions_all:
			in_scope = True if not allowed_comps else bool(d.get("company") and d["company"] in allowed_comps)
			if not perms["is_hr"] and not in_scope:
				continue
			d["in_scope"] = in_scope
			divisions.append(d)
		company_branch_map = _build_company_branch_map(companies, branches)
		division_branch_map: dict[str, list[str]] = {}
		for d in divisions:
			dcode = (d.get("division_code") or "").strip().upper()
			dname = d["name"]
			comp = d.get("company") or ""
			comp_brs = company_branch_map.get(comp, [])
			if dcode in {"HONDA", "RENAULT"}:
				matched = [b for b in branches if dcode in b.upper()]
				division_branch_map[dname] = sorted(matched) if matched else comp_brs
				if comp and comp in company_branch_map and matched:
					company_branch_map[comp] = sorted(set(company_branch_map[comp]) | set(matched))
			elif dcode == "NMPL":
				matched = [b for b in branches if "NMPL" in b.upper()]
				division_branch_map[dname] = sorted(matched) if matched else comp_brs
				if comp and comp in company_branch_map and matched:
					company_branch_map[comp] = sorted(set(company_branch_map[comp]) | set(matched))
			elif dcode == "PREMIA":
				matched = [b for b in branches if "PREMIA" in b.upper()]
				division_branch_map[dname] = sorted(matched) if matched else comp_brs
				if comp and comp in company_branch_map and matched:
					company_branch_map[comp] = sorted(set(company_branch_map[comp]) | set(matched))
			elif dcode == "GOA":
				matched = [b for b in branches if "GOA" in b.upper() or b.upper().startswith("AM ")]
				division_branch_map[dname] = sorted(matched) if matched else comp_brs
				if comp and comp in company_branch_map and matched:
					company_branch_map[comp] = sorted(set(company_branch_map[comp]) | set(matched))
			else:
				division_branch_map[dname] = comp_brs
		dept_filters: dict = {"is_group": 0}
		if allowed_comps:
			dept_filters["company"] = ["in", sorted(allowed_comps)]
		dept_rows = frappe.get_all(
			"Department",
			filters=dept_filters,
			fields=["name", "company"],
			order_by="name asc",
			limit_page_length=500,
		)
		departments = [r["name"] for r in dept_rows]
		company_department_map: dict[str, list[str]] = {c: [] for c in companies}
		for r in dept_rows:
			if r.get("company") in company_department_map:
				company_department_map[r["company"]].append(r["name"])

		bset = set(branches)
		dset = set(departments)
		branch_department_map: dict[str, list[str]] = {}
		emp_bd = frappe.db.sql(
			"SELECT DISTINCT branch, department FROM `tabEmployee` WHERE IFNULL(branch,'')!='' AND IFNULL(department,'')!=''",
			as_dict=True,
		)
		for r in emp_bd:
			if r.branch in bset and r.department in dset:
				branch_department_map.setdefault(r.branch, [])
				if r.department not in branch_department_map[r.branch]:
					branch_department_map[r.branch].append(r.department)
		for k in branch_department_map:
			branch_department_map[k].sort()

		all_designations = frappe.get_all("Designation", pluck="name", order_by="name asc", limit_page_length=500)
		company_designation_map: dict[str, list[str]] = {}
		emp_cd = frappe.db.sql(
			"SELECT DISTINCT company, designation FROM `tabEmployee` WHERE IFNULL(company,'')!='' AND IFNULL(designation,'')!=''",
			as_dict=True,
		)
		for r in emp_cd:
			if r.company in company_branch_map:
				company_designation_map.setdefault(r.company, [])
				if r.designation not in company_designation_map[r.company]:
					company_designation_map[r.company].append(r.designation)
		for k in company_designation_map:
			company_designation_map[k].sort()

		return {
			"masters": {
				"companies": companies,
				"branches": branches,
				"company_branch_map": company_branch_map,
				"division_branch_map": division_branch_map,
				"company_department_map": company_department_map,
				"branch_department_map": branch_department_map,
				"company_designation_map": company_designation_map,
				"divisions": divisions,
				"departments": departments,
				"designations": all_designations,
				"employment_types": frappe.get_all("Employment Type", pluck="name", order_by="name asc"),
				"genders": frappe.get_all("Gender", pluck="name", order_by="name asc"),
				"hrms_templates": frappe.get_all("Employee Onboarding Template", pluck="name", order_by="name asc"),
			},
			"declarations": {
				"version": s.declaration_version or "v1.0-DRAFT",
				"enable_score": bool(s.enable_score),
				"en": s.declaration_text_en or "",
				"hi": s.declaration_text_hi or "",
				"kn": s.declaration_text_kn or "",
				"additional": s.additional_disclaimer_text or "",
			},
		}

	bundle = get_or_set(masters_key({"scope": scope, "is_hr": bool(perms["is_hr"])}), TTL_MASTERS, _load)
	threshold = s.experience_doc_threshold_years
	yt_url = (s.intro_video_youtube_url or "").strip()
	return {
		"user": frappe.session.user,
		"permissions": perms,
		"scope": scope,
		"drive_configured": is_drive_configured(),
		"drive_enabled": bool(s.drive_enabled),
		"storage_mode": s.storage_mode or "MY_DRIVE",
		"auto_allocate_id_on_save": bool(s.auto_allocate_id_on_save),
		"intro_video_youtube_url": yt_url,
		"intro_video_youtube_id": extract_youtube_video_id(yt_url),
		"experience_doc_threshold_years": float(threshold if threshold not in (None, "") else 1.0),
		"document_catalog": DOCUMENT_CATALOG,
		"masters": bundle["masters"],
		"declarations": bundle["declarations"],
	}


@frappe.whitelist()
def get_dashboard() -> dict:
	def _compute():
		where = get_request_permission_query_conditions()
		w_sql = f"WHERE {where}" if where else ""
		counts = {
			r.status: int(r.cnt)
			for r in frappe.db.sql(
				f"SELECT status, COUNT(*) as cnt FROM `tabEmployee Onboarding Request` {w_sql} GROUP BY status",
				as_dict=True,
			)
		}

		def _q(statuses: list[str], limit: int = 8):
			c = f"status IN ({', '.join(frappe.db.escape(x) for x in statuses)})"
			fw = f"({where}) AND {c}" if where else c
			return frappe.db.sql(
				f"SELECT name, employee_id, employee_name, company, division, branch, status, clarification_remarks, modified FROM `tabEmployee Onboarding Request` WHERE {fw} ORDER BY modified DESC LIMIT {limit}",
				as_dict=True,
			)

		company_summary = frappe.db.sql(
			f"SELECT company, COUNT(*) as total FROM `tabEmployee Onboarding Request` {w_sql} GROUP BY company ORDER BY total DESC",
			as_dict=True,
		)
		branch_summary = frappe.db.sql(
			f"""SELECT company, branch, COUNT(*) as total,
					   SUM(CASE WHEN status='{STATUS_CREATED}' THEN 1 ELSE 0 END) as created
				FROM `tabEmployee Onboarding Request` {w_sql}
				GROUP BY company, branch ORDER BY total DESC LIMIT 20""",
			as_dict=True,
		)
		from employee_onboarding_app.employee_onboarding.services.permission_service import is_hr

		recent_activity = (
			frappe.get_all(
				"Onboarding Approval Log",
				fields=["onboarding_request", "action", "previous_status", "new_status", "action_by", "action_timestamp", "remarks"],
				order_by="action_timestamp desc",
				limit_page_length=12,
			)
			if is_hr()
			else []
		)
		return {
			"cards": {
				"total": sum(counts.values()),
				"id_pending": counts.get(STATUS_ID_PENDING, 0),
				"draft_only": counts.get(STATUS_ID_ALLOCATED, 0) + counts.get(STATUS_DRAFT, 0),
				"draft": counts.get(STATUS_ID_PENDING, 0) + counts.get(STATUS_ID_ALLOCATED, 0) + counts.get(STATUS_DRAFT, 0),
				"pending_review": counts.get(STATUS_SUBMITTED, 0) + counts.get(STATUS_IN_VERIFICATION, 0),
				"pending_hr": counts.get(STATUS_SUBMITTED, 0) + counts.get(STATUS_IN_VERIFICATION, 0),
				"clarification": counts.get(STATUS_CLARIFICATION, 0),
				"verified": counts.get(STATUS_VERIFIED, 0),
				"created": counts.get(STATUS_CREATED, 0),
				"rejected": counts.get(STATUS_REJECTED, 0),
			},
			"pending_id_queue": _q([STATUS_ID_PENDING], 20),
			"pending_review_queue": _q([STATUS_SUBMITTED, STATUS_IN_VERIFICATION], 20),
			"ready_to_approve_queue": _q([STATUS_VERIFIED], 20),
			"clarification_queue": _q([STATUS_CLARIFICATION], 20),
			"my_drafts_queue": _q([STATUS_ID_PENDING, STATUS_ID_ALLOCATED, STATUS_DRAFT], 20),
			"with_hr_queue": _q([STATUS_SUBMITTED, STATUS_IN_VERIFICATION, STATUS_VERIFIED], 20),
			"review_queue": _q([STATUS_SUBMITTED, STATUS_IN_VERIFICATION, STATUS_VERIFIED], 20),
			"recent_created": _q([STATUS_CREATED], 8),
			"recent_requests": _q(
				[STATUS_ID_PENDING, STATUS_ID_ALLOCATED, STATUS_DRAFT, STATUS_SUBMITTED, STATUS_IN_VERIFICATION, STATUS_CLARIFICATION, STATUS_VERIFIED, STATUS_CREATED, STATUS_REJECTED],
				15,
			),
			"company_summary": company_summary,
			"branch_summary": branch_summary,
			"recent_activity": recent_activity,
		}

	return get_or_set(dashboard_key(frappe.session.user), TTL_DASHBOARD, _compute)


@frappe.whitelist()
def refresh_my_onboarding_cache() -> dict:
	"""Clear only the logged-in user's cached dashboard snapshot so Refresh fetches live DB data."""
	try:
		frappe.cache.delete_value(dashboard_key(frappe.session.user))
	except Exception:
		pass
	return {"ok": True}


@frappe.whitelist()
def list_requests(
	status: str = "", company: str = "", division: str = "", branch: str = "",
	department: str = "", search: str = "", page: int = 1, page_size: int = 20,
) -> dict:
	page = max(1, int(page or 1))
	page_size = min(100, max(5, int(page_size or 20)))
	offset = (page - 1) * page_size

	conds = []
	base = get_request_permission_query_conditions()
	if base:
		conds.append(f"({base})")
	for col, val in [("status", status), ("company", company), ("division", division), ("branch", branch), ("department", department)]:
		if val:
			conds.append(f"`{col}` = {frappe.db.escape(val)}")
	if search:
		q = frappe.db.escape(f"%{search.strip()}%")
		conds.append(f"(name LIKE {q} OR employee_name LIKE {q} OR IFNULL(employee_id,'') LIKE {q})")
	w_sql = f"WHERE {' AND '.join(conds)}" if conds else ""

	total = int(frappe.db.sql(f"SELECT COUNT(*) FROM `tabEmployee Onboarding Request` {w_sql}")[0][0])
	items = frappe.db.sql(
		f"""SELECT name, employee_id, employee_name, company, division, branch, department,
				   designation, date_of_joining, status, created_employee, owner, modified
			FROM `tabEmployee Onboarding Request` {w_sql}
			ORDER BY modified DESC LIMIT {page_size} OFFSET {offset}""",
		as_dict=True,
	)
	return {"items": items, "total": total, "page": page, "total_pages": max(1, (total + page_size - 1) // page_size)}


@frappe.whitelist()
def get_request_detail(name: str, for_edit: int = 0) -> dict:
	doc = frappe.get_doc("Employee Onboarding Request", name)
	assert_can_access_request(doc, ptype="read")
	perms = get_permission_flags()
	data = doc.as_dict()

	can_edit_now = (perms["can_edit_any"] and doc.status not in {STATUS_CREATED, STATUS_REJECTED}) or (
		doc.status in BRANCH_EDITABLE_STATUSES and perms["can_edit_draft"]
	)
	allow_raw = bool(int(for_edit or 0)) and can_edit_now
	data["masked_pan_number"] = mask_pan(doc.pan_number)
	data["masked_aadhaar_number"] = mask_aadhaar(doc.aadhaar_number)
	data["masked_bank_account_number"] = mask_bank_account(doc.bank_account_number)
	if not allow_raw:
		data["pan_number"] = data["masked_pan_number"]
		data["aadhaar_number"] = data["masked_aadhaar_number"]
		data["bank_account_number"] = data["masked_bank_account_number"]

	data["mandatory_documents"] = get_mandatory_document_types(doc)
	data["missing_mandatory_documents"] = [
		dt
		for dt in data["mandatory_documents"]
		if not any(
			r.document_type == dt and r.upload_status == "Uploaded" and r.google_drive_file_id
			for r in (doc.documents or [])
		)
	]
	data["submission_errors"] = validate_ready_for_submission(doc)
	data["approval_errors"] = validate_ready_for_approval(doc) if perms["is_hr"] else []
	data["statutory_warnings"] = (
		[
			_(
				"Employee age is {0} years (> 60). Verify PF / EPS and ESIC applicability before creating the Employee record (EPS pension ceases at age 58)."
			).format(doc.age)
		]
		if (doc.age or 0) > 60
		else []
	)
	data["approval_logs"] = (
		frappe.get_all(
			"Onboarding Approval Log",
			filters={"onboarding_request": doc.name},
			fields=["action", "previous_status", "new_status", "action_by", "action_timestamp", "remarks", "reason"],
			order_by="action_timestamp desc",
		)
		if perms["is_hr"]
		else []
	)
	return data


@frappe.whitelist()
def mark_intro_video_watched(request_name: str) -> dict:
	"""Persist that the mandatory company introduction video was watched completely."""
	req = frappe.get_doc("Employee Onboarding Request", request_name)
	assert_can_access_request(req, ptype="write")
	if req.intro_video_watched:
		return {
			"ok": True,
			"already_watched": True,
			"intro_video_watched": 1,
			"intro_video_watched_on": str(req.intro_video_watched_on or ""),
		}
	now = now_datetime()
	req.db_set(
		{
			"intro_video_watched": 1,
			"intro_video_watched_on": now,
			"intro_video_watched_by": frappe.session.user,
		},
		update_modified=True,
	)
	log_approval_event(
		action="Intro Video Watched",
		onboarding_request=req.name,
		previous_status=req.status,
		new_status=req.status,
		remarks="Completed full Nagshanti Kia / Anusharan Group introduction video.",
	)
	return {
		"ok": True,
		"already_watched": False,
		"intro_video_watched": 1,
		"intro_video_watched_on": str(now),
	}


@frappe.whitelist()
def reveal_sensitive_field(request_name: str, fieldname: str) -> dict:
	require_flag("can_reveal_sensitive", _("Only HR Manager or System Manager can reveal sensitive values."))
	if fieldname not in {"pan_number", "aadhaar_number", "bank_account_number"}:
		frappe.throw(_("Invalid sensitive field."))
	doc = frappe.get_doc("Employee Onboarding Request", request_name)
	assert_can_access_request(doc, ptype="read")
	log_approval_event(
		action="Reveal Sensitive Field",
		onboarding_request=doc.name,
		previous_status=doc.status,
		new_status=doc.status,
		remarks=f"Revealed {fieldname}",
	)
	return {"fieldname": fieldname, "value": doc.get(fieldname) or ""}


@frappe.whitelist()
def save_request(payload: str | dict) -> dict:
	data = json.loads(payload) if isinstance(payload, str) else dict(payload or {})
	name = (data.get("name") or "").strip()
	is_existing = bool(name)
	perms = get_permission_flags()
	if name:
		doc = frappe.get_doc("Employee Onboarding Request", name)
		assert_can_access_request(doc, ptype="write")
		if doc.status not in BRANCH_EDITABLE_STATUSES and not (perms["can_edit_any"] and doc.status not in {STATUS_CREATED, STATUS_REJECTED}):
			frappe.throw(_("Request cannot be edited in status '{0}'.").format(doc.status))
	else:
		require_flag("can_create")
		doc = frappe.new_doc("Employee Onboarding Request")
		doc.status = STATUS_ID_PENDING

	step1_locked = bool(doc.employee_id) or (is_existing and not perms["can_edit_any"])
	for k in EDITABLE_FIELDS:
		if k in data:
			if k in LOCKED_STEP1_FIELDS and step1_locked:
				# Step 1 identification fields are locked once Employee ID is allocated (or for CRE after confirming Step 1)
				continue
			v = data[k]
			if k == "pan_number" and isinstance(v, str) and "*" in v:
				continue
			if k in {"aadhaar_number", "bank_account_number"} and isinstance(v, str) and "X" in v.upper():
				continue
			doc.set(k, v)

	if doc.get("same_as_present_address") and doc.get("present_address"):
		doc.permanent_address = doc.present_address

	assert_company_branch_access(company=doc.company, branch=doc.branch)
	if not doc.is_new() and doc.status == STATUS_ID_ALLOCATED:
		doc.status = STATUS_DRAFT

	is_new = doc.is_new()
	doc.save(ignore_permissions=True)
	if is_new:
		log_approval_event(
			action="Create Request",
			onboarding_request=doc.name,
			new_status=doc.status,
			remarks=f"Created for {doc.employee_name} ({doc.company}/{doc.branch})",
		)
		if not doc.employee_id and not frappe.db.get_single_value("Employee Onboarding Settings", "auto_allocate_id_on_save"):
			notify_hr_team(
				doc,
				_("Employee ID Requested: {0}").format(doc.employee_name),
				_("Request {0} ({1} / {2}) is waiting for Employee ID allocation.").format(doc.name, doc.company, doc.branch),
			)

	auto_allocated = False
	allocation_warning = None
	folder_warning = None
	if not doc.employee_id and doc.status == STATUS_ID_PENDING:
		if frappe.db.get_single_value("Employee Onboarding Settings", "auto_allocate_id_on_save"):
			from employee_onboarding_app.employee_onboarding.api.employee_id import (
				allocate_employee_id_internal,
			)

			try:
				ar = allocate_employee_id_internal(doc.name, auto=True)
				doc.employee_id = ar.get("employee_id")
				doc.status = ar.get("status") or doc.status
				auto_allocated = not ar.get("already_allocated")
				folder_warning = ar.get("folder_warning")
			except Exception as exc:
				allocation_warning = str(exc)

	return {
		"name": doc.name,
		"status": doc.status,
		"employee_id": doc.employee_id,
		"age": doc.age,
		"last_step": int(doc.last_step or 1),
		"auto_allocated": auto_allocated,
		"allocation_warning": allocation_warning,
		"folder_warning": folder_warning,
	}


@frappe.whitelist()
def autosave_request(request_name: str, payload: str | dict, last_step: int | None = None) -> dict:
	"""
	Lightweight durable auto-save straight to MariaDB (permanent source of truth).
	Tolerates partially typed fields (e.g. half an IFSC/PAN/mobile) so progress is
	never lost on power cut or refresh. Full regex validation still runs on Save/Submit.
	"""
	from employee_onboarding_app.employee_onboarding.services.validation_service import (
		UPPERCASE_TEXT_FIELDS,
	)

	doc = frappe.get_doc("Employee Onboarding Request", request_name)
	assert_can_access_request(doc, ptype="write")
	perms = get_permission_flags()
	if doc.status not in BRANCH_EDITABLE_STATUSES and not (perms["can_edit_any"] and doc.status not in {STATUS_CREATED, STATUS_REJECTED}):
		return {"saved": False, "reason": "readonly"}

	data = json.loads(payload) if isinstance(payload, str) else dict(payload or {})
	updates: dict = {}
	step1_locked = bool(doc.employee_id) or not perms["can_edit_any"]
	for k in EDITABLE_FIELDS:
		if k not in data:
			continue
		if k in LOCKED_STEP1_FIELDS and step1_locked:
			continue
		if k == "last_step":
			continue
		v = data[k]
		if k == "pan_number" and isinstance(v, str) and "*" in v:
			continue
		if k in {"aadhaar_number", "bank_account_number"} and isinstance(v, str) and "X" in v.upper():
			continue
		if isinstance(v, str) and k in UPPERCASE_TEXT_FIELDS:
			v = v.upper()
		if k in {"date_of_birth", "date_of_joining"} and not v:
			v = None
		if k in {"salary_offered", "annual_ctc", "total_experience"}:
			if v in ("", None):
				v = 0
			else:
				try:
					v = float(v)
				except Exception:
					continue
		if doc.get(k) != v:
			updates[k] = v

	if data.get("same_as_present_address") and data.get("present_address"):
		pres = str(data.get("present_address")).upper()
		if doc.permanent_address != pres:
			updates["permanent_address"] = pres

	if last_step is not None:
		try:
			ls = max(1, min(9, int(last_step)))
			if int(doc.last_step or 1) != ls:
				updates["last_step"] = ls
		except Exception:
			pass

	if doc.status == STATUS_ID_ALLOCATED and updates:
		updates["status"] = STATUS_DRAFT

	if updates:
		frappe.db.set_value("Employee Onboarding Request", doc.name, updates, update_modified=True)
		if not frappe.flags.in_test:
			frappe.db.commit()

	return {"saved": True, "updated_fields": len(updates), "last_step": updates.get("last_step", int(doc.last_step or 1)), "saved_at": str(now_datetime())}


@frappe.whitelist()
def delete_request(request_name: str) -> dict:
	require_flag("can_delete")
	doc = frappe.get_doc("Employee Onboarding Request", request_name)
	assert_can_access_request(doc, ptype="delete")
	if doc.status == STATUS_CREATED and not is_admin():
		frappe.throw(_("Cannot delete a request whose Employee record has already been created."))

	for s_name in frappe.get_all("Employee ID Allocation Series", filters={"last_allocated_request": doc.name}, pluck="name"):
		frappe.db.set_value("Employee ID Allocation Series", s_name, "last_allocated_request", None, update_modified=False)
	for l_name in frappe.get_all("Employee ID Allocation Log", filters={"onboarding_request": doc.name}, pluck="name"):
		frappe.db.set_value("Employee ID Allocation Log", l_name, "onboarding_request", None, update_modified=False)

	frappe.delete_doc("Employee Onboarding Request", doc.name, ignore_permissions=True)
	invalidate_dashboards()
	log_approval_event(action="Delete Request", remarks=f"Deleted {request_name} ({doc.employee_name})")
	return {"deleted": True, "name": request_name}


@frappe.whitelist()
def submit_for_hr_verification(request_name: str) -> dict:
	require_flag("can_submit")
	doc = frappe.get_doc("Employee Onboarding Request", request_name)
	assert_can_access_request(doc, ptype="write")
	assert_transition(doc.status, STATUS_SUBMITTED)
	errors = validate_ready_for_submission(doc)
	if errors:
		frappe.throw("<br>".join(str(e) for e in errors), title=_("Incomplete Request"))
	prev = doc.status
	doc.db_set({"status": STATUS_SUBMITTED, "submitted_by": frappe.session.user, "submitted_on": now_datetime()}, update_modified=True)
	invalidate_dashboards()
	log_approval_event(action="Submit", onboarding_request=doc.name, previous_status=prev, new_status=STATUS_SUBMITTED)
	notify_hr_team(doc, _("Onboarding Submitted: {0}").format(doc.employee_name), _("Request {0} is ready for HR review.").format(doc.name))
	return {"name": doc.name, "status": STATUS_SUBMITTED}


@frappe.whitelist()
def start_verification(request_name: str) -> dict:
	require_flag("can_verify")
	doc = frappe.get_doc("Employee Onboarding Request", request_name)
	assert_can_access_request(doc, ptype="write")
	assert_transition(doc.status, STATUS_IN_VERIFICATION)
	prev = doc.status
	doc.db_set({"status": STATUS_IN_VERIFICATION, "hr_reviewer": frappe.session.user, "verification_started_on": now_datetime()}, update_modified=True)
	invalidate_dashboards()
	log_approval_event(action="Start Verification", onboarding_request=doc.name, previous_status=prev, new_status=STATUS_IN_VERIFICATION)
	return {"name": doc.name, "status": STATUS_IN_VERIFICATION}


@frappe.whitelist()
def verify_document_row(request_name: str, row_name: str, verification_status: str = "Verified", hr_remarks: str = "") -> dict:
	require_flag("can_verify")
	if verification_status not in {"Pending", "Verified", "Rejected"}:
		frappe.throw(_("Invalid verification status."))
	doc = frappe.get_doc("Employee Onboarding Request", request_name)
	assert_can_access_request(doc, ptype="write")
	row = next((r for r in doc.documents if r.name == row_name), None)
	if not row:
		frappe.throw(_("Document row not found."))
	row.verification_status = verification_status
	row.hr_remarks = (hr_remarks or "").strip()
	row.verified_by = frappe.session.user if verification_status != "Pending" else None
	row.verified_on = now_datetime() if verification_status != "Pending" else None
	if doc.status == STATUS_SUBMITTED:
		doc.status = STATUS_IN_VERIFICATION
		doc.hr_reviewer = frappe.session.user
		doc.verification_started_on = now_datetime()
	doc.flags.ignore_scope_check = True
	doc.save(ignore_permissions=True)
	log_approval_event(
		action=f"Document {verification_status}",
		onboarding_request=doc.name,
		previous_status=doc.status,
		new_status=doc.status,
		remarks=row.hr_remarks,
		related_document_reference=f"{row.document_type} (v{row.version})",
	)
	return {"row_name": row.name, "verification_status": row.verification_status, "status": doc.status}


@frappe.whitelist()
def save_all_verifications(request_name: str, items: str | list) -> dict:
	"""Bulk-save verification status & HR remarks for all documents in a single transaction."""
	require_flag("can_verify")
	entries = json.loads(items) if isinstance(items, str) else list(items or [])
	if not entries:
		frappe.throw(_("No document verification updates provided."))

	doc = frappe.get_doc("Employee Onboarding Request", request_name)
	assert_can_access_request(doc, ptype="write")
	row_map = {r.name: r for r in (doc.documents or [])}
	changed_logs: list[tuple[str, str, str]] = []
	now = now_datetime()

	for item in entries:
		row_name = (item.get("row_name") or "").strip()
		v_status = (item.get("verification_status") or "Pending").strip()
		remarks = (item.get("hr_remarks") or "").strip()
		if v_status not in {"Pending", "Verified", "Rejected"}:
			frappe.throw(_("Invalid verification status: {0}").format(v_status))
		row = row_map.get(row_name)
		if not row:
			continue
		if row.verification_status != v_status or (row.hr_remarks or "") != remarks:
			row.verification_status = v_status
			row.hr_remarks = remarks
			row.verified_by = frappe.session.user if v_status != "Pending" else None
			row.verified_on = now if v_status != "Pending" else None
			changed_logs.append((v_status, remarks, f"{row.document_type} (v{row.version})"))

	prev_status = doc.status
	if doc.status == STATUS_SUBMITTED and changed_logs:
		doc.status = STATUS_IN_VERIFICATION
		doc.hr_reviewer = frappe.session.user
		doc.verification_started_on = now

	if changed_logs or doc.status != prev_status:
		doc.flags.ignore_scope_check = True
		doc.save(ignore_permissions=True)
		invalidate_dashboards()
		for v_status, remarks, ref in changed_logs:
			log_approval_event(
				action=f"Document {v_status}",
				onboarding_request=doc.name,
				previous_status=prev_status,
				new_status=doc.status,
				remarks=remarks,
				related_document_reference=ref,
			)

	return {"updated": len(changed_logs), "status": doc.status}


@frappe.whitelist()
def mark_verified_ready_for_approval(request_name: str) -> dict:
	require_flag("can_verify")
	doc = frappe.get_doc("Employee Onboarding Request", request_name)
	assert_can_access_request(doc, ptype="write")
	assert_transition(doc.status, STATUS_VERIFIED)
	errors = validate_ready_for_approval(doc)
	if errors:
		frappe.throw("<br>".join(str(e) for e in errors), title=_("Verification Incomplete"))
	prev = doc.status
	doc.db_set({"status": STATUS_VERIFIED}, update_modified=True)
	invalidate_dashboards()
	log_approval_event(action="Complete Verification", onboarding_request=doc.name, previous_status=prev, new_status=STATUS_VERIFIED)
	return {"name": doc.name, "status": STATUS_VERIFIED}


@frappe.whitelist()
def return_for_correction(request_name: str, remarks: str) -> dict:
	require_flag("can_return")
	remarks = (remarks or "").strip()
	if not remarks:
		frappe.throw(_("Clarification remarks are required."))
	doc = frappe.get_doc("Employee Onboarding Request", request_name)
	assert_can_access_request(doc, ptype="write")
	assert_transition(doc.status, STATUS_CLARIFICATION)
	prev = doc.status
	doc.db_set({"status": STATUS_CLARIFICATION, "clarification_remarks": remarks}, update_modified=True)
	invalidate_dashboards()
	log_approval_event(action="Return for Correction", onboarding_request=doc.name, previous_status=prev, new_status=STATUS_CLARIFICATION, remarks=remarks)
	notify_request_owner(doc, _("Clarification Required: {0}").format(doc.name), remarks)
	return {"name": doc.name, "status": STATUS_CLARIFICATION}


@frappe.whitelist()
def reject_request(request_name: str, reason: str) -> dict:
	require_flag("can_reject")
	reason = (reason or "").strip()
	if not reason:
		frappe.throw(_("Rejection reason is required."))
	doc = frappe.get_doc("Employee Onboarding Request", request_name)
	assert_can_access_request(doc, ptype="write")
	assert_transition(doc.status, STATUS_REJECTED)
	prev = doc.status
	doc.db_set({"status": STATUS_REJECTED, "rejection_reason": reason}, update_modified=True)
	invalidate_dashboards()
	log_approval_event(action="Reject", onboarding_request=doc.name, previous_status=prev, new_status=STATUS_REJECTED, reason=reason)
	notify_request_owner(doc, _("Onboarding Rejected: {0}").format(doc.name), reason)
	return {"name": doc.name, "status": STATUS_REJECTED}


# --- All 6 PRD Section 15 Reports ---

@frappe.whitelist()
def list_documents_overview(
	document_type: str = "",
	upload_status: str = "",
	verification_status: str = "",
	search: str = "",
	page: int = 1,
	page_size: int = 30,
) -> dict:
	"""Permission-scoped cross-request Document Management view (PRD Sec 14.2)."""
	page = max(1, int(page or 1))
	page_size = min(100, max(10, int(page_size or 30)))
	offset = (page - 1) * page_size

	conds = ["d.upload_status != 'Replaced'"]
	base = get_request_permission_query_conditions()
	if base:
		# Alias parent table explicitly
		conds.append(f"({base.replace('`tabEmployee Onboarding Request`', 'r')})")
	if document_type:
		conds.append(f"d.document_type = {frappe.db.escape(document_type)}")
	if upload_status:
		conds.append(f"d.upload_status = {frappe.db.escape(upload_status)}")
	if verification_status:
		conds.append(f"d.verification_status = {frappe.db.escape(verification_status)}")
	if search:
		q = frappe.db.escape(f"%{search.strip()}%")
		conds.append(f"(r.employee_name LIKE {q} OR IFNULL(r.employee_id,'') LIKE {q} OR r.name LIKE {q} OR IFNULL(d.stored_file_name,'') LIKE {q})")

	w_sql = "WHERE " + " AND ".join(conds)
	total = int(
		frappe.db.sql(
			f"""SELECT COUNT(*)
				FROM `tabEmployee Document Reference` d
				INNER JOIN `tabEmployee Onboarding Request` r ON r.name = d.parent
				{w_sql}"""
		)[0][0]
	)
	items = frappe.db.sql(
		f"""SELECT d.name as row_name, d.parent as request_name, r.employee_id, r.employee_name,
				   r.company, r.branch, d.document_type, d.destination_subfolder, d.stored_file_name,
				   d.mime_type, d.file_size, d.google_drive_file_id, d.upload_status,
				   d.verification_status, d.version, d.uploaded_on, d.last_error
			FROM `tabEmployee Document Reference` d
			INNER JOIN `tabEmployee Onboarding Request` r ON r.name = d.parent
			{w_sql}
			ORDER BY d.modified DESC
			LIMIT {page_size} OFFSET {offset}""",
		as_dict=True,
	)
	return {"items": items, "total": total, "page": page, "total_pages": max(1, (total + page_size - 1) // page_size)}


@frappe.whitelist()
def remove_pending_document(request_name: str, row_name: str) -> dict:
	"""Allow removing a Pending or Failed upload row (never deletes uploaded Drive files)."""
	require_flag("can_upload")
	doc = frappe.get_doc("Employee Onboarding Request", request_name)
	assert_can_access_request(doc, ptype="write")
	row = next((r for r in doc.documents if r.name == row_name), None)
	if not row:
		frappe.throw(_("Document row not found."))
	if row.upload_status == "Uploaded" and row.google_drive_file_id:
		frappe.throw(_("Uploaded Google Drive documents cannot be deleted from ERPNext. Use Replace instead."))
	doc.remove(row)
	doc.flags.ignore_scope_check = True
	doc.save(ignore_permissions=True)
	return {"removed": True, "row_name": row_name}


@frappe.whitelist()
def list_approval_logs(request_name: str = "", action: str = "", search: str = "", limit: int = 150) -> list[dict]:
	require_flag("can_view_logs")
	conds = []
	if request_name:
		conds.append(f"`onboarding_request` = {frappe.db.escape(request_name.strip())}")
	if action:
		conds.append(f"`action` = {frappe.db.escape(action.strip())}")
	if search:
		q = frappe.db.escape(f"%{search.strip()}%")
		conds.append(f"(IFNULL(onboarding_request,'') LIKE {q} OR IFNULL(action,'') LIKE {q} OR IFNULL(action_by,'') LIKE {q} OR IFNULL(remarks,'') LIKE {q} OR IFNULL(reason,'') LIKE {q})")
	w_sql = f"WHERE {' AND '.join(conds)}" if conds else ""
	lim = min(500, max(10, int(limit or 150)))
	return frappe.db.sql(
		f"""SELECT name, onboarding_request, action, previous_status, new_status,
				   action_by, action_timestamp, remarks, reason, related_employee, related_document_reference
			FROM `tabOnboarding Approval Log` {w_sql}
			ORDER BY action_timestamp DESC LIMIT {lim}""",
		as_dict=True,
	)


@frappe.whitelist()
def run_report(report_name: str) -> dict:
	require_flag("can_view_reports")
	base = get_request_permission_query_conditions()
	w_sql = f"WHERE {base}" if base else ""

	if report_name == "onboarding_status":
		rows = frappe.db.sql(
			f"""SELECT employee_id, employee_name, company, branch, department, status,
					   creation as created_date, submitted_on, approved_on, created_employee
				FROM `tabEmployee Onboarding Request` {w_sql} ORDER BY modified DESC LIMIT 500""",
			as_dict=True,
		)
		return {"title": "Onboarding Status Report", "columns": ["employee_id", "employee_name", "company", "branch", "department", "status", "created_date", "submitted_on", "approved_on", "created_employee"], "rows": rows}

	if report_name == "pending_hr":
		cond = f"status IN ('{STATUS_SUBMITTED}', '{STATUS_IN_VERIFICATION}', '{STATUS_VERIFIED}')"
		fw = f"({base}) AND {cond}" if base else cond
		rows = frappe.db.sql(
			f"SELECT employee_id, employee_name, company, branch, status, submitted_on, hr_reviewer FROM `tabEmployee Onboarding Request` WHERE {fw} ORDER BY submitted_on ASC LIMIT 500",
			as_dict=True,
		)
		return {"title": "Pending HR Verification", "columns": ["employee_id", "employee_name", "company", "branch", "status", "submitted_on", "hr_reviewer"], "rows": rows}

	if report_name == "branch_wise":
		rows = frappe.db.sql(
			f"""SELECT company, branch,
					   COUNT(*) as total,
					   SUM(CASE WHEN status='{STATUS_CREATED}' THEN 1 ELSE 0 END) as created,
					   SUM(CASE WHEN status IN ('{STATUS_SUBMITTED}','{STATUS_IN_VERIFICATION}','{STATUS_VERIFIED}') THEN 1 ELSE 0 END) as pending_hr,
					   SUM(CASE WHEN status='{STATUS_CLARIFICATION}' THEN 1 ELSE 0 END) as clarification,
					   SUM(CASE WHEN status='{STATUS_REJECTED}' THEN 1 ELSE 0 END) as rejected
				FROM `tabEmployee Onboarding Request` {w_sql}
				GROUP BY company, branch ORDER BY company, branch""",
			as_dict=True,
		)
		return {"title": "Branch-wise Onboarding Report", "columns": ["company", "branch", "total", "created", "pending_hr", "clarification", "rejected"], "rows": rows}

	if report_name == "id_allocation":
		rows = frappe.get_all(
			"Employee ID Allocation Log",
			fields=["employee_id", "division", "allocated_by", "allocation_timestamp", "onboarding_request", "allocation_status"],
			order_by="allocation_timestamp desc",
			limit_page_length=500,
		)
		return {"title": "Employee ID Allocation Report", "columns": ["employee_id", "division", "allocated_by", "allocation_timestamp", "onboarding_request", "allocation_status"], "rows": rows}

	if report_name == "document_completion":
		reqs = frappe.db.sql(
			f"SELECT name, employee_id, employee_name, is_experienced, status FROM `tabEmployee Onboarding Request` {w_sql} ORDER BY modified DESC LIMIT 300",
			as_dict=True,
		)
		rows = []
		for r in reqs:
			docs = frappe.get_all(
				"Employee Document Reference",
				filters={"parent": r.name, "upload_status": ["!=", "Replaced"]},
				fields=["document_type", "upload_status", "verification_status"],
			)
			req_types = get_mandatory_document_types(r)
			uploaded = {d.document_type for d in docs if d.upload_status == "Uploaded"}
			verified = {d.document_type for d in docs if d.verification_status == "Verified"}
			failed = sum(1 for d in docs if d.upload_status == "Failed")
			missing = sorted(set(req_types) - uploaded)
			rows.append(
				{
					"employee_id": r.employee_id or r.name,
					"employee_name": r.employee_name,
					"required": len(req_types),
					"uploaded": len(uploaded),
					"verified": len(verified),
					"failed": failed,
					"missing": ", ".join(missing) or "None",
				}
			)
		return {"title": "Document Completion Report", "columns": ["employee_id", "employee_name", "required", "uploaded", "verified", "failed", "missing"], "rows": rows}

	if report_name == "integration_errors":
		require_flag("can_view_integration_logs")
		rows = frappe.get_all(
			"Onboarding Integration Log",
			filters={"status": "Failed"},
			fields=["operation", "onboarding_request", "error_category", "failure_time", "retry_status", "resolution_status"],
			order_by="failure_time desc",
			limit_page_length=500,
		)
		return {"title": "Integration Error Report", "columns": ["operation", "onboarding_request", "error_category", "failure_time", "retry_status", "resolution_status"], "rows": rows}

	frappe.throw(_("Unknown report: {0}").format(report_name))


@frappe.whitelist()
def get_admin_settings() -> dict:
	if not is_admin():
		frappe.throw(_("Only System Manager can access settings."), frappe.PermissionError)
	s = frappe.get_single("Employee Onboarding Settings")
	return {
		"drive_enabled": bool(s.drive_enabled),
		"storage_mode": s.storage_mode or "MY_DRIVE",
		"auth_mode": s.auth_mode or "OAuth 2.0",
		"oauth_client_id": s.oauth_client_id or "",
		"has_oauth_secret": bool(s.get_password("oauth_client_secret", raise_exception=False)),
		"has_oauth_refresh": bool(s.get_password("oauth_refresh_token", raise_exception=False)),
		"has_sa_json": bool(s.get_password("service_account_json", raise_exception=False)),
		"root_folder_name": s.root_folder_name or "Anusharan Employee Records",
		"root_folder_id": s.root_folder_id or "",
		"shared_drive_id": s.shared_drive_id or "",
		"last_connection_status": s.last_connection_status or "Not tested",
		"last_connection_checked_on": str(s.last_connection_checked_on) if s.last_connection_checked_on else "",
		"last_connection_error": s.last_connection_error or "",
		"financial_year_start_month": int(s.financial_year_start_month or 4),
		"max_file_size_mb": int(s.max_file_size_mb or 10),
		"allowed_extensions": s.allowed_extensions or "pdf,jpg,jpeg,png",
		"mandatory_document_types_json": s.mandatory_document_types_json or "",
		"experience_doc_threshold_years": float(s.experience_doc_threshold_years if s.experience_doc_threshold_years not in (None, "") else 1.0),
		"auto_allocate_id_on_save": bool(s.auto_allocate_id_on_save),
		"intro_video_youtube_url": (s.intro_video_youtube_url or "").strip(),
		"intro_video_youtube_id": extract_youtube_video_id(s.intro_video_youtube_url),
		"declaration_version": s.declaration_version or "v1.0-DRAFT",
		"enable_score": bool(s.enable_score),
		"declaration_text_en": s.declaration_text_en or "",
		"declaration_text_hi": s.declaration_text_hi or "",
		"declaration_text_kn": s.declaration_text_kn or "",
		"additional_disclaimer_text": s.additional_disclaimer_text or "",
		"enable_in_app_notifications": bool(s.enable_in_app_notifications),
		"enable_email_notifications": bool(s.enable_email_notifications),
		"default_hrms_onboarding_template": s.default_hrms_onboarding_template or "",
		"drive_configured": is_drive_configured(),
	}


@frappe.whitelist()
def save_admin_settings(payload: str | dict) -> dict:
	if not is_admin():
		frappe.throw(_("Only System Manager can update settings."), frappe.PermissionError)
	data = json.loads(payload) if isinstance(payload, str) else dict(payload or {})
	s = frappe.get_single("Employee Onboarding Settings")
	for f in (
		"drive_enabled", "storage_mode", "auth_mode", "oauth_client_id",
		"root_folder_name", "root_folder_id", "shared_drive_id",
		"financial_year_start_month", "max_file_size_mb", "allowed_extensions",
		"mandatory_document_types_json", "experience_doc_threshold_years", "auto_allocate_id_on_save",
		"intro_video_youtube_url",
		"declaration_version", "enable_score", "declaration_text_en",
		"declaration_text_hi", "declaration_text_kn", "additional_disclaimer_text",
		"enable_in_app_notifications", "enable_email_notifications",
		"default_hrms_onboarding_template",
	):
		if f in data:
			s.set(f, data[f])
	for pw in ("oauth_client_secret", "oauth_refresh_token", "service_account_json"):
		if data.get(pw) and str(data[pw]).strip():
			s.set(pw, str(data[pw]).strip())
	if "intro_video_youtube_url" in data:
		raw_yt = (data.get("intro_video_youtube_url") or "").strip()
		if raw_yt and not extract_youtube_video_id(raw_yt):
			frappe.throw(_("Invalid YouTube video URL. Please paste a valid YouTube link (e.g. https://youtu.be/meTpzQStuYI)."))
		s.intro_video_youtube_url = raw_yt
	s.flags.ignore_permissions = True
	s.save()
	invalidate_all()
	return get_admin_settings()


@frappe.whitelist()
def update_intro_video_url(youtube_url: str = "") -> dict:
	"""Allow HR Manager or System Manager to change the mandatory onboarding YouTube video link anytime."""
	perms = get_permission_flags()
	if not (perms.get("is_hr_manager") or perms.get("can_manage_settings")):
		frappe.throw(_("Only HR Manager or System Manager can change the onboarding intro video."), frappe.PermissionError)
	raw = (youtube_url or "").strip()
	vid_id = extract_youtube_video_id(raw)
	if raw and not vid_id:
		frappe.throw(_("Invalid YouTube video URL. Please paste a valid YouTube link (e.g. https://youtu.be/meTpzQStuYI)."))
	s = frappe.get_single("Employee Onboarding Settings")
	s.intro_video_youtube_url = raw
	s.flags.ignore_permissions = True
	s.save()
	invalidate_all()
	return {"ok": True, "intro_video_youtube_url": raw, "intro_video_youtube_id": vid_id}


@frappe.whitelist()
def clear_onboarding_cache() -> dict:
	if not is_admin():
		frappe.throw(_("Only System Manager can clear cache."), frappe.PermissionError)
	return invalidate_all()
