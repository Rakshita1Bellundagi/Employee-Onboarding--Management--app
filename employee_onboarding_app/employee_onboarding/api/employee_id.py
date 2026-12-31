# Copyright (c) 2026, Adithya and contributors
# For license information, please see license.txt

from __future__ import annotations

import frappe
from frappe import _
from frappe.utils import now_datetime

from employee_onboarding_app.employee_onboarding.integrations.google_drive.folders import (
	ensure_employee_folders,
)
from employee_onboarding_app.employee_onboarding.integrations.google_drive.oauth import (
	classify_drive_error,
	is_drive_configured,
)
from employee_onboarding_app.employee_onboarding.services.audit_service import (
	log_approval_event,
	log_id_allocation,
	log_integration_event,
)
from employee_onboarding_app.employee_onboarding.services.cache_service import invalidate_dashboards
from employee_onboarding_app.employee_onboarding.services.notification_service import notify_request_owner
from employee_onboarding_app.employee_onboarding.services.permission_service import (
	assert_can_access_request,
	require_flag,
)
from employee_onboarding_app.employee_onboarding.workflows.onboarding import (
	STATUS_ID_ALLOCATED,
	STATUS_ID_PENDING,
	assert_transition,
)


def _prefix_id_state(prefix: str, seq_len: int) -> tuple[set[str], int]:
	"""
	Inspect ALL relevant DB tables for existing numeric Employee IDs matching this
	division's prefix and padding length.
	Returns (taken_ids_set, max_existing_sequence_number).
	Example: if DB contains '12047' for prefix '1' (seq_len=4), returns max_seq=2047
	so the next allocated ID is guaranteed to be '12048', then '12049', '12050'.
	"""
	total_len = len(prefix) + seq_len
	like_pat = f"{prefix}%"
	taken: set[str] = set()
	max_seq = 0
	for tbl, col in (
		("tabEmployee", "name"),
		("tabEmployee", "employee_number"),
		("tabEmployee Onboarding Request", "employee_id"),
		("tabEmployee ID Allocation Log", "employee_id"),
	):
		rows = frappe.db.sql(
			f"SELECT `{col}` FROM `{tbl}` WHERE `{col}` LIKE %s AND CHAR_LENGTH(`{col}`) = %s",
			(like_pat, total_len),
		)
		for (v,) in rows:
			s = str(v or "").strip()
			if not s or not s.isdigit() or not s.startswith(prefix):
				continue
			taken.add(s)
			seq_part = s[len(prefix):]
			if seq_part.isdigit():
				n = int(seq_part)
				if n > max_seq:
					max_seq = n
	return taken, max_seq


@frappe.whitelist()
def list_id_series() -> list[dict]:
	require_flag("can_allocate_id")
	rows = frappe.get_all(
		"Employee ID Allocation Series",
		fields=[
			"name",
			"division",
			"company",
			"series_prefix",
			"sequence_padding",
			"next_employee_number",
			"active",
			"last_allocated_number",
			"last_allocated_employee_id",
			"allocation_count",
			"last_allocation_date",
			"last_allocated_request",
		],
	)
	rows.sort(key=lambda r: int(r["series_prefix"]) if str(r.get("series_prefix") or "").isdigit() else 999999)
	div_rows = frappe.get_all(
		"Onboarding Division",
		fields=["name", "division_name", "company", "id_series", "active"],
	)
	shared_map: dict[str, list[str]] = {}
	for d in div_rows:
		if d.get("active") and d.get("id_series"):
			shared_map.setdefault(d["id_series"], []).append(d.get("division_name") or d["name"])
	for r in rows:
		prefix = str(r.get("series_prefix") or "")
		pad = int(r.get("sequence_padding") or 4)
		_taken, max_existing = _prefix_id_state(prefix, pad)
		eff_next = max(1, int(r.get("next_employee_number") or 1), max_existing + 1)
		r["db_max_sequence"] = max_existing
		r["effective_next_number"] = eff_next
		r["next_employee_id"] = f"{prefix}{str(eff_next).zfill(pad)}"
		r["linked_divisions"] = sorted(shared_map.get(r["name"], [r["division"]]))
	return rows


@frappe.whitelist()
def list_allocation_logs(division: str = "", limit: int = 100) -> list[dict]:
	require_flag("can_view_logs")
	filters = {"division": division} if division else {}
	return frappe.get_all(
		"Employee ID Allocation Log",
		filters=filters,
		fields=[
			"name",
			"employee_id",
			"division",
			"onboarding_request",
			"allocated_by",
			"allocation_timestamp",
			"allocation_status",
			"reason",
		],
		order_by="allocation_timestamp desc",
		limit_page_length=min(500, max(10, int(limit or 100))),
	)


@frappe.whitelist()
def create_id_series(
	division_name: str,
	division_code: str,
	series_prefix: str,
	company: str | None = None,
	next_employee_number: int = 1,
	sequence_padding: int | None = None,
	active: int = 0,
) -> dict:
	require_flag("can_allocate_id")
	division_name = (division_name or "").strip()
	division_code = (division_code or "").strip().upper()
	series_prefix = str(series_prefix or "").strip()
	company_clean = (company or "").strip() or None

	if not division_name or not division_code or not series_prefix:
		frappe.throw(_("Division Name, Division Code, and Series Prefix are required."))
	if not series_prefix.isdigit():
		frappe.throw(_("Series Prefix must contain digits only."))
	if frappe.db.exists("Onboarding Division", division_name):
		frappe.throw(_("Division '{0}' already exists.").format(division_name))
	if frappe.db.exists("Employee ID Allocation Series", {"series_prefix": series_prefix}):
		frappe.throw(_("Series Prefix '{0}' is already in use.").format(series_prefix))
	if company_clean and not frappe.db.exists("Company", company_clean):
		frappe.throw(_("Company '{0}' does not exist.").format(company_clean))
	if int(active or 0) and not company_clean:
		frappe.throw(_("Assign a parent Company before activating this series."))

	div = frappe.get_doc(
		{
			"doctype": "Onboarding Division",
			"division_name": division_name,
			"division_code": division_code,
			"company": company_clean,
			"active": 1 if int(active or 0) else 0,
		}
	)
	div.flags.ignore_permissions = True
	div.insert(ignore_permissions=True)

	pad_val = int(sequence_padding) if sequence_padding not in (None, "") else max(1, 5 - len(series_prefix))
	s = frappe.get_doc(
		{
			"doctype": "Employee ID Allocation Series",
			"division": division_name,
			"company": company_clean,
			"series_prefix": series_prefix,
			"sequence_padding": pad_val,
			"next_employee_number": max(1, int(next_employee_number or 1)),
			"active": 1 if int(active or 0) else 0,
		}
	)
	s.flags.ignore_permissions = True
	s.insert(ignore_permissions=True)
	return s.as_dict()


@frappe.whitelist()
def update_id_series(
	series_name: str,
	company: str | None = None,
	next_employee_number: int | None = None,
	active: int = 0,
) -> dict:
	require_flag("can_allocate_id")
	series = frappe.get_doc("Employee ID Allocation Series", series_name)
	div = frappe.get_doc("Onboarding Division", series.division)
	if company is not None:
		c_clean = (company or "").strip() or None
		if c_clean and not frappe.db.exists("Company", c_clean):
			frappe.throw(_("Company '{0}' does not exist.").format(c_clean))
		div.company = c_clean
	if int(active or 0) and not div.company:
		frappe.throw(_("Assign a parent Company to '{0}' before activating.").format(series.division))
	div.active = 1 if int(active or 0) else 0
	div.flags.ignore_permissions = True
	div.save(ignore_permissions=True)

	series.company = div.company
	if next_employee_number is not None and str(next_employee_number).strip() != "":
		series.next_employee_number = int(next_employee_number)
	series.active = div.active
	series.flags.ignore_permissions = True
	series.save(ignore_permissions=True)
	return series.as_dict()


@frappe.whitelist()
def delete_id_series(series_name: str) -> dict:
	require_flag("can_allocate_id")
	series = frappe.get_doc("Employee ID Allocation Series", series_name)
	used = frappe.db.count("Employee Onboarding Request", {"division": series.division}) or frappe.db.count(
		"Employee ID Allocation Log", {"division": series.division}
	)
	if used:
		frappe.throw(
			_("Cannot delete series '{0}' because it has {1} historical record(s). Deactivate it instead.").format(
				series_name, used
			)
		)
	div_name = series.division
	frappe.delete_doc("Employee ID Allocation Series", series.name, ignore_permissions=True)
	if frappe.db.exists("Onboarding Division", div_name):
		frappe.delete_doc("Onboarding Division", div_name, ignore_permissions=True)
	return {"deleted": True, "name": series_name}


def allocate_employee_id_internal(request_name: str, auto: bool = False) -> dict:
	"""Atomic, row-locked Employee ID allocator (4-digit seq across all 10 series: 10001..90001, 14001, 26001)."""
	req_rows = frappe.db.sql(
		"SELECT name FROM `tabEmployee Onboarding Request` WHERE name = %s FOR UPDATE",
		(request_name,),
		as_dict=True,
	)
	if not req_rows:
		frappe.throw(_("Onboarding request '{0}' not found.").format(request_name), frappe.DoesNotExistError)

	req = frappe.get_doc("Employee Onboarding Request", request_name)
	if not auto:
		assert_can_access_request(req, ptype="write")

	if req.employee_id:
		return {"already_allocated": True, "employee_id": req.employee_id, "status": req.status}

	if req.status != STATUS_ID_PENDING:
		assert_transition(req.status, STATUS_ID_ALLOCATED)

	mapped_series = frappe.db.get_value("Onboarding Division", req.division, "id_series")
	if mapped_series:
		series_rows = frappe.db.sql(
			"SELECT name FROM `tabEmployee ID Allocation Series` WHERE name = %s FOR UPDATE",
			(mapped_series,),
			as_dict=True,
		)
	else:
		series_rows = frappe.db.sql(
			"SELECT name FROM `tabEmployee ID Allocation Series` WHERE division = %s FOR UPDATE",
			(req.division,),
			as_dict=True,
		)
	if not series_rows:
		frappe.throw(_("No ID series configured for division '{0}'.").format(req.division))

	series = frappe.get_doc("Employee ID Allocation Series", series_rows[0].name)
	if not series.active:
		frappe.throw(_("ID series '{0}' is inactive. Assign a Company and activate it first.").format(req.division))

	pad = int(series.sequence_padding or 4)
	max_seq = (10**pad) - 1
	taken, max_existing_seq = _prefix_id_state(str(series.series_prefix), pad)

	# Always start strictly AFTER the highest existing ID in the database for this division
	# e.g. if DB has 12047 (seq=2047), next allocated ID is 12048, then 12049, 12050
	seq = max(1, int(series.next_employee_number or 1), max_existing_seq + 1)
	allocated_id = None
	while seq <= max_seq:
		candidate = series.format_employee_id(seq)
		if candidate not in taken:
			allocated_id = candidate
			break
		seq += 1

	if not allocated_id:
		frappe.throw(_("Series '{0}' has exhausted its sequence range.").format(series.name))

	now = now_datetime()
	series.db_set(
		{
			"next_employee_number": seq + 1,
			"last_allocated_number": seq,
			"last_allocated_employee_id": allocated_id,
			"allocation_count": int(series.allocation_count or 0) + 1,
			"last_allocation_date": now,
			"last_allocated_request": req.name,
		},
		update_modified=True,
	)

	prev_status = req.status
	req.db_set(
		{
			"employee_id": allocated_id,
			"id_series": series.name,
			"id_allocated_by": frappe.session.user,
			"id_allocated_on": now,
			"status": STATUS_ID_ALLOCATED,
		},
		update_modified=True,
	)
	invalidate_dashboards()

	log_id_allocation(
		employee_id=allocated_id,
		division=req.division,
		series=series.name,
		onboarding_request=req.name,
		status="Allocated",
		reason="Auto-allocated on Save" if auto else "Allocated by HR Manager",
	)
	log_approval_event(
		action="Allocate ID",
		onboarding_request=req.name,
		previous_status=prev_status,
		new_status=STATUS_ID_ALLOCATED,
		remarks=f"Allocated Employee ID {allocated_id}",
	)

	folder_warning = None
	folder_status = "skipped"
	if is_drive_configured():
		if frappe.flags.in_test:
			try:
				req.reload()
				ensure_employee_folders(req)
				folder_status = "ready"
			except Exception as exc:
				folder_warning = str(exc)
				folder_status = "failed"
				log_integration_event(
					operation="Ensure Employee Folders",
					onboarding_request=req.name,
					status="Failed",
					error_category=classify_drive_error(exc),
					details="Folder creation deferred to upload retry.",
					error_message=folder_warning,
					retry_status="Pending Retry",
				)
		else:
			# Queue Google Drive folder tree creation asynchronously so ID allocation responds immediately
			frappe.enqueue(
				"employee_onboarding_app.employee_onboarding.integrations.google_drive.folders.ensure_employee_folders_job",
				queue="short",
				timeout=120,
				request_name=req.name,
				enqueue_after_commit=True,
			)
			folder_status = "queued"

	if not auto:
		notify_request_owner(
			req,
			subject=_("Employee ID {0} Allocated — {1}").format(allocated_id, req.employee_name),
			message=_("HR allocated Employee ID {0} for request {1}. You may now complete details and upload documents.").format(
				allocated_id, req.name
			),
		)

	return {
		"already_allocated": False,
		"employee_id": allocated_id,
		"series": series.name,
		"status": STATUS_ID_ALLOCATED,
		"folder_warning": folder_warning,
		"folder_status": folder_status,
	}


@frappe.whitelist()
def allocate_employee_id(request_name: str) -> dict:
	require_flag("can_allocate_id", _("Only HR Manager can allocate Employee IDs."))
	return allocate_employee_id_internal(request_name, auto=False)
