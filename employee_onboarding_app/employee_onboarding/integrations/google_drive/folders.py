# Copyright (c) 2026, Adithya and contributors
# For license information, please see license.txt

from __future__ import annotations

import frappe
from frappe import _
from frappe.utils import getdate, today

from employee_onboarding_app.employee_onboarding.integrations.google_drive.client import (
	get_drive_service,
	get_storage_context,
)
from employee_onboarding_app.employee_onboarding.services.audit_service import log_integration_event
from employee_onboarding_app.employee_onboarding.services.cache_service import (
	TTL_DRIVE_FOLDER,
	drive_folder_key,
	get_json,
	set_json,
)
from employee_onboarding_app.employee_onboarding.services.validation_service import (
	SUBFOLDER_NAMES,
	sanitize_drive_segment,
)

FOLDER_MIME = "application/vnd.google-apps.folder"


def get_financial_year(ref_date=None, start_month: int = 4) -> str:
	"""Determine configurable Financial Year (default Apr–Mar) from Date of Joining."""
	d = getdate(ref_date or today())
	start_month = max(1, min(12, int(start_month or 4)))
	if start_month == 1:
		return f"{d.year}-{d.year}"
	if d.month >= start_month:
		return f"{d.year}-{d.year + 1}"
	return f"{d.year - 1}-{d.year}"


def _esc_q(val: str) -> str:
	return (val or "").replace("\\", "\\\\").replace("'", "\\'")


def get_or_create_folder(
	parent_folder_id: str,
	folder_name: str,
	service=None,
	ctx: dict | None = None,
	parent_is_new: bool = False,
) -> dict:
	"""Idempotently find or create a Drive folder under parent_folder_id (Redis-cached)."""
	safe_name = sanitize_drive_segment(folder_name)
	ckey = drive_folder_key(parent_folder_id, safe_name)
	if not parent_is_new:
		cached = get_json(ckey)
		if cached and cached.get("id"):
			return cached

	ctx = ctx or get_storage_context()
	service = service or get_drive_service()

	if not parent_is_new:
		q = (
			f"name = '{_esc_q(safe_name)}' "
			f"and mimeType = '{FOLDER_MIME}' "
			f"and '{_esc_q(parent_folder_id)}' in parents "
			f"and trashed = false"
		)
		params = {
			"q": q,
			"fields": "files(id, name, webViewLink)",
			"pageSize": 5,
			"supportsAllDrives": True,
			"includeItemsFromAllDrives": True,
		}
		if ctx["is_shared_drive"] and ctx["shared_drive_id"]:
			params["corpora"] = "drive"
			params["driveId"] = ctx["shared_drive_id"]

		existing = service.files().list(**params).execute().get("files", [])
		if existing:
			set_json(ckey, existing[0], TTL_DRIVE_FOLDER)
			return existing[0]

	created = (
		service.files()
		.create(
			body={"name": safe_name, "mimeType": FOLDER_MIME, "parents": [parent_folder_id]},
			fields="id, name, webViewLink",
			supportsAllDrives=True,
		)
		.execute()
	)
	set_json(ckey, created, TTL_DRIVE_FOLDER)
	return created


def ensure_employee_folders(request_doc) -> dict:
	"""
	Create & persist PRD Section 9 folder hierarchy:
	  Root / <FY> / <Company> / <Branch> / [<Department>] / <EmployeeID - Name> / <6 Subfolders>
	Department folder is created ONLY when department is set.
	"""
	if not request_doc.employee_id:
		frappe.throw(_("Employee ID must be allocated before creating Google Drive folders."))

	ctx = get_storage_context()
	if not ctx["root_folder_id"]:
		frappe.throw(_("Google Drive Root Folder ID is not configured in Employee Onboarding Settings."))

	# Reuse persisted active folder IDs when already created
	existing_map = {
		r.folder_level: r.drive_folder_id
		for r in (request_doc.drive_folders or [])
		if r.is_active and r.drive_folder_id
	}
	if "Employee" in existing_map and all(s in existing_map for s in SUBFOLDER_NAMES):
		return {
			"storage_mode": ctx["storage_mode"],
			"financial_year": request_doc.drive_financial_year,
			"folder_id": existing_map["Employee"],
			"folder_url": request_doc.drive_folder_url,
			"subfolders": {s: existing_map[s] for s in SUBFOLDER_NAMES},
		}

	service = get_drive_service()
	fy = request_doc.drive_financial_year or get_financial_year(request_doc.date_of_joining, ctx["fy_start_month"])
	emp_folder_name = f"{request_doc.employee_id} - {sanitize_drive_segment(request_doc.employee_name)}"

	refs: list[dict] = [
		{
			"folder_level": "Root",
			"folder_name": ctx["root_folder_name"],
			"drive_folder_id": ctx["root_folder_id"],
			"parent_drive_folder_id": "",
			"storage_mode": ctx["storage_mode"],
			"is_active": 1,
		}
	]

	fy_f = get_or_create_folder(ctx["root_folder_id"], fy, service, ctx)
	refs.append(
		{
			"folder_level": "Financial Year",
			"folder_name": fy,
			"drive_folder_id": fy_f["id"],
			"parent_drive_folder_id": ctx["root_folder_id"],
			"storage_mode": ctx["storage_mode"],
			"is_active": 1,
		}
	)

	comp_f = get_or_create_folder(fy_f["id"], request_doc.company, service, ctx)
	refs.append(
		{
			"folder_level": "Company",
			"folder_name": request_doc.company,
			"drive_folder_id": comp_f["id"],
			"parent_drive_folder_id": fy_f["id"],
			"storage_mode": ctx["storage_mode"],
			"is_active": 1,
		}
	)

	branch_f = get_or_create_folder(comp_f["id"], request_doc.branch, service, ctx)
	refs.append(
		{
			"folder_level": "Branch",
			"folder_name": request_doc.branch,
			"drive_folder_id": branch_f["id"],
			"parent_drive_folder_id": comp_f["id"],
			"storage_mode": ctx["storage_mode"],
			"is_active": 1,
		}
	)

	parent_for_emp = branch_f["id"]
	dept_name = (request_doc.department or "").strip()
	if dept_name:
		dept_f = get_or_create_folder(branch_f["id"], dept_name, service, ctx)
		parent_for_emp = dept_f["id"]
		refs.append(
			{
				"folder_level": "Department",
				"folder_name": dept_name,
				"drive_folder_id": dept_f["id"],
				"parent_drive_folder_id": branch_f["id"],
				"storage_mode": ctx["storage_mode"],
				"is_active": 1,
			}
		)

	emp_f = get_or_create_folder(parent_for_emp, emp_folder_name, service, ctx)
	refs.append(
		{
			"folder_level": "Employee",
			"folder_name": emp_folder_name,
			"drive_folder_id": emp_f["id"],
			"parent_drive_folder_id": parent_for_emp,
			"storage_mode": ctx["storage_mode"],
			"is_active": 1,
		}
	)

	subfolders: dict[str, str] = {}
	for sub in SUBFOLDER_NAMES:
		sub_f = get_or_create_folder(emp_f["id"], sub, service, ctx)
		subfolders[sub] = sub_f["id"]
		refs.append(
			{
				"folder_level": sub,
				"folder_name": sub,
				"drive_folder_id": sub_f["id"],
				"parent_drive_folder_id": emp_f["id"],
				"storage_mode": ctx["storage_mode"],
				"is_active": 1,
			}
		)

	folder_url = emp_f.get("webViewLink") or f"https://drive.google.com/drive/folders/{emp_f['id']}"
	request_doc.drive_storage_mode = ctx["storage_mode"]
	request_doc.drive_financial_year = fy
	request_doc.drive_folder_id = emp_f["id"]
	request_doc.drive_folder_url = folder_url
	request_doc.set("drive_folders", refs)
	request_doc.flags.ignore_scope_check = True
	request_doc.save(ignore_permissions=True)

	log_integration_event(
		operation="Ensure Employee Folders",
		onboarding_request=request_doc.name,
		status="Success",
		details=f"[{ctx['storage_mode']}] {fy}/{request_doc.company}/{request_doc.branch}{'/' + dept_name if dept_name else ''}/{emp_folder_name}",
	)
	return {
		"storage_mode": ctx["storage_mode"],
		"financial_year": fy,
		"folder_id": emp_f["id"],
		"folder_url": folder_url,
		"subfolders": subfolders,
	}


def ensure_employee_folders_job(request_name: str) -> None:
	"""Background worker task to provision Google Drive folders without blocking ID allocation."""
	from employee_onboarding_app.employee_onboarding.integrations.google_drive.oauth import (
		classify_drive_error,
		is_drive_configured,
	)

	if not request_name or not is_drive_configured():
		return
	try:
		req = frappe.get_doc("Employee Onboarding Request", request_name)
		if not req.employee_id:
			return
		ensure_employee_folders(req)
		frappe.db.commit()
	except Exception as exc:
		err = str(exc)
		log_integration_event(
			operation="Ensure Employee Folders",
			onboarding_request=request_name,
			status="Failed",
			error_category=classify_drive_error(exc),
			details="Background folder creation failed; will retry on upload.",
			error_message=err,
			retry_status="Pending Retry",
		)
		frappe.db.commit()


def move_file_to_archived(
	file_id: str,
	current_parent_folder_id: str,
	service=None,
	ctx: dict | None = None,
) -> dict:
	"""Move a superseded document version into an 'Archived/' subfolder inside its parent folder."""
	ctx = ctx or get_storage_context()
	service = service or get_drive_service()
	archived = get_or_create_folder(current_parent_folder_id, "Archived", service, ctx)
	updated = (
		service.files()
		.update(
			fileId=file_id,
			addParents=archived["id"],
			removeParents=current_parent_folder_id,
			fields="id, name, parents",
			supportsAllDrives=True,
		)
		.execute()
	)
	return {"file_id": updated.get("id") or file_id, "archived_folder_id": archived["id"]}


def archive_replaced_file_job(
	file_id: str,
	current_parent_folder_id: str,
	request_name: str = "",
	document_type: str = "",
) -> None:
	"""Background worker task to archive superseded Drive document versions into Archived/."""
	from employee_onboarding_app.employee_onboarding.integrations.google_drive.oauth import (
		classify_drive_error,
		is_drive_configured,
	)

	if not file_id or not current_parent_folder_id or not is_drive_configured():
		return
	try:
		res = move_file_to_archived(file_id, current_parent_folder_id)
		log_integration_event(
			operation=f"Archive {document_type or 'Document'}",
			onboarding_request=request_name,
			status="Success",
			details=f"Moved old file {file_id} -> Archived/ ({res['archived_folder_id']})",
		)
		frappe.db.commit()
	except Exception as exc:
		log_integration_event(
			operation=f"Archive {document_type or 'Document'}",
			onboarding_request=request_name,
			status="Failed",
			error_category=classify_drive_error(exc),
			details=f"file_id={file_id}",
			error_message=str(exc),
			retry_status="Manual Review",
		)
		frappe.db.commit()
