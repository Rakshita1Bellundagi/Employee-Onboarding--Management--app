# Copyright (c) 2026, Adithya and contributors
# For license information, please see license.txt

from __future__ import annotations

import secrets

import frappe
from frappe import _
from frappe.utils import now_datetime
from werkzeug.wrappers import Response

from employee_onboarding_app.employee_onboarding.integrations.google_drive.download import (
	download_file_bytes,
	fetch_file_metadata,
)
from employee_onboarding_app.employee_onboarding.integrations.google_drive.health import check_drive_health
from employee_onboarding_app.employee_onboarding.integrations.google_drive.oauth import (
	classify_drive_error,
	is_drive_configured,
)
from employee_onboarding_app.employee_onboarding.integrations.google_drive.upload import (
	upload_bytes_to_drive,
)
from employee_onboarding_app.employee_onboarding.services.audit_service import log_integration_event
from employee_onboarding_app.employee_onboarding.services.permission_service import (
	assert_can_access_request,
	get_permission_flags,
	is_admin,
	mask_aadhaar,
	mask_bank_account,
	mask_pan,
	require_flag,
)
from employee_onboarding_app.employee_onboarding.services.validation_service import (
	DOCUMENT_SUBFOLDER_MAP,
	validate_upload_file,
)
from employee_onboarding_app.employee_onboarding.workflows.onboarding import UPLOADABLE_STATUSES


@frappe.whitelist()
def test_drive_connection() -> dict:
	if not is_admin():
		frappe.throw(_("Only System Manager can run Google Drive health checks."), frappe.PermissionError)
	return check_drive_health()


@frappe.whitelist(methods=["POST"])
def upload_document():
	"""Direct upload: Browser -> ERPNext (validate + idempotency) -> Google Drive API v3 (zero local File rows)."""
	require_flag("can_upload")
	request_name = (frappe.form_dict.get("request_name") or "").strip()
	document_type = (frappe.form_dict.get("document_type") or "").strip()
	justification = (frappe.form_dict.get("justification") or "").strip()
	op_id = (frappe.form_dict.get("upload_operation_id") or "").strip() or f"op-{secrets.token_hex(8)}"
	is_mandatory = 1 if str(frappe.form_dict.get("is_mandatory") or "0") in {"1", "true", "True"} else 0

	if not request_name or not document_type:
		frappe.throw(_("request_name and document_type are required."))
	if document_type not in DOCUMENT_SUBFOLDER_MAP:
		frappe.throw(_("Unsupported document type: {0}").format(document_type))

	req = frappe.get_doc("Employee Onboarding Request", request_name)
	assert_can_access_request(req, ptype="write")
	if req.status not in UPLOADABLE_STATUSES:
		frappe.throw(_("Documents cannot be uploaded in status '{0}'.").format(req.status))
	if not req.employee_id:
		frappe.throw(_("Employee ID must be allocated before uploading documents."))

	# Idempotency guard: if this upload_operation_id already succeeded, return existing metadata safely
	for r in req.documents or []:
		if r.upload_operation_id == op_id and r.upload_status == "Uploaded" and r.google_drive_file_id:
			return {
				"ok": True,
				"duplicate_retry": True,
				"row_name": r.name,
				"google_drive_file_id": r.google_drive_file_id,
				"stored_file_name": r.stored_file_name,
				"upload_status": r.upload_status,
			}

	file_obj = frappe.request.files.get("file") if frappe.request else None
	if not file_obj:
		frappe.throw(_("No file was received."))
	raw_bytes = file_obj.read()
	original_filename = file_obj.filename or f"{document_type}.pdf"
	content_type = getattr(file_obj, "content_type", None) or getattr(file_obj, "mimetype", None)

	_ext, canonical_mime = validate_upload_file(
		original_filename, content_type, raw_bytes, document_type=document_type
	)

	if not is_drive_configured():
		_record_failed(req, document_type, is_mandatory, justification, op_id, "Google Drive not configured.")
		frappe.throw(_("Google Drive is not configured in Employee Onboarding Settings."))

	prior_versions = [int(r.version or 1) for r in (req.documents or []) if r.document_type == document_type]
	next_version = (max(prior_versions) + 1) if prior_versions else 1

	try:
		res = upload_bytes_to_drive(
			req,
			document_type=document_type,
			original_filename=original_filename,
			mime_type=canonical_mime,
			content_bytes=raw_bytes,
			version=next_version,
		)
	except Exception as exc:
		err = str(exc)
		cat = classify_drive_error(exc)
		_record_failed(req, document_type, is_mandatory, justification, op_id, err)
		log_integration_event(
			operation=f"Upload {document_type}",
			onboarding_request=req.name,
			status="Failed",
			error_category=cat,
			details=f"op_id={op_id}, size={len(raw_bytes)}",
			error_message=err,
			retry_status="Pending Retry",
		)
		frappe.throw(_("Google Drive upload failed ({0}): {1}").format(cat, err))
	finally:
		del raw_bytes

	req.reload()
	replaced_ref = ""
	to_archive: list[tuple[str, str]] = []
	for r in req.documents or []:
		if r.document_type == document_type and r.upload_status in {"Uploaded", "Failed", "Pending"}:
			if r.google_drive_file_id:
				if r.upload_status == "Uploaded":
					to_archive.append((r.google_drive_file_id, r.google_drive_folder_id or res["folder_id"]))
				r.upload_status = "Replaced"
				replaced_ref = r.google_drive_file_id
			else:
				req.remove(r)

	row = req.append(
		"documents",
		{
			"document_type": document_type,
			"destination_subfolder": res["subfolder"],
			"original_file_name": original_filename,
			"stored_file_name": res["stored_file_name"],
			"mime_type": res["mime_type"],
			"file_size": res["file_size"],
			"google_drive_file_id": res["file_id"],
			"google_drive_folder_id": res["folder_id"],
			"upload_status": "Uploaded",
			"uploaded_by": frappe.session.user,
			"uploaded_on": now_datetime(),
			"verification_status": "Pending",
			"version": next_version,
			"replacement_reference": replaced_ref,
			"upload_operation_id": op_id,
			"justification": justification,
			"is_mandatory": is_mandatory,
			"retry_count": 0,
			"last_error": "",
		},
	)
	if req.status == "Employee ID Allocated":
		req.status = "Draft – Details Pending"
	req.flags.ignore_scope_check = True
	req.save(ignore_permissions=True)

	# Archive superseded Drive file(s) into Archived/ subfolder without blocking upload response
	for old_file_id, old_parent_id in to_archive:
		if frappe.flags.in_test:
			from employee_onboarding_app.employee_onboarding.integrations.google_drive.folders import (
				archive_replaced_file_job,
			)

			archive_replaced_file_job(old_file_id, old_parent_id, req.name, document_type)
		else:
			frappe.enqueue(
				"employee_onboarding_app.employee_onboarding.integrations.google_drive.folders.archive_replaced_file_job",
				queue="short",
				timeout=120,
				file_id=old_file_id,
				current_parent_folder_id=old_parent_id,
				request_name=req.name,
				document_type=document_type,
				enqueue_after_commit=True,
			)

	log_integration_event(
		operation=f"{'Replace' if replaced_ref else 'Upload'} {document_type}",
		onboarding_request=req.name,
		status="Success",
		details=f"op_id={op_id}, file_id={res['file_id']}, v={next_version}",
	)
	return {
		"ok": True,
		"row_name": row.name,
		"document_type": row.document_type,
		"google_drive_file_id": row.google_drive_file_id,
		"stored_file_name": row.stored_file_name,
		"file_size": row.file_size,
		"version": row.version,
		"upload_status": row.upload_status,
	}


def _record_failed(req, doc_type: str, is_mandatory: int, justification: str, op_id: str, err: str) -> None:
	req.reload()
	existing = next((r for r in req.documents if r.document_type == doc_type and r.upload_status in {"Pending", "Failed"}), None)
	if existing:
		existing.upload_status = "Failed"
		existing.retry_count = int(existing.retry_count or 0) + 1
		existing.last_error = err[:500]
		existing.upload_operation_id = op_id
	else:
		req.append(
			"documents",
			{
				"document_type": doc_type,
				"destination_subfolder": DOCUMENT_SUBFOLDER_MAP.get(doc_type, "Other Documents"),
				"upload_status": "Failed",
				"is_mandatory": is_mandatory,
				"justification": justification,
				"upload_operation_id": op_id,
				"retry_count": 1,
				"last_error": err[:500],
			},
		)
	req.flags.ignore_scope_check = True
	req.save(ignore_permissions=True)
	frappe.db.commit()


def _get_doc_row(request_name: str, row_name: str):
	req = frappe.get_doc("Employee Onboarding Request", request_name)
	assert_can_access_request(req, ptype="read")
	row = next((r for r in req.documents if r.name == row_name), None)
	if not row or not row.google_drive_file_id:
		frappe.throw(_("Document reference not found."), frappe.DoesNotExistError)
	return req, row


@frappe.whitelist()
def refresh_document_metadata(request_name: str, force: int = 1) -> list[dict]:
	req = frappe.get_doc("Employee Onboarding Request", request_name)
	assert_can_access_request(req, ptype="read")
	if not is_drive_configured():
		return []
	force_refresh = bool(int(force or 0))
	out = []
	for row in req.documents or []:
		if not row.google_drive_file_id or row.upload_status == "Replaced":
			continue
		try:
			meta = fetch_file_metadata(row.google_drive_file_id, force_refresh=force_refresh)
			out.append(
				{
					"row_name": row.name,
					"document_type": row.document_type,
					"status": "ok",
					"name": meta.get("name"),
					"size": int(meta.get("size") or 0),
					"modified_time": meta.get("modifiedTime"),
					"trashed": bool(meta.get("trashed")),
				}
			)
		except Exception as exc:
			out.append({"row_name": row.name, "document_type": row.document_type, "status": "error", "error": str(exc)})
	return out


def _stream(request_name: str, row_name: str, as_attachment: bool):
	req, row = _get_doc_row(request_name, row_name)
	try:
		data, meta = download_file_bytes(row.google_drive_file_id)
	except Exception as exc:
		log_integration_event(
			operation="Document Retrieval",
			onboarding_request=req.name,
			status="Failed",
			error_category=classify_drive_error(exc),
			details=f"doc={row.document_type}",
			error_message=str(exc),
		)
		frappe.throw(_("Unable to retrieve document from Google Drive: {0}").format(str(exc)))

	log_integration_event(
		operation="Document Downloaded" if as_attachment else "Document Previewed",
		onboarding_request=req.name,
		status="Success",
		details=f"{row.document_type} (v{row.version})",
	)
	mime = meta.get("mimeType") or row.mime_type or "application/octet-stream"
	fname = (meta.get("name") or row.stored_file_name or "document").replace('"', "")
	return Response(
		data,
		mimetype=mime,
		headers={
			"Content-Disposition": f'{"attachment" if as_attachment else "inline"}; filename="{fname}"',
			"X-Content-Type-Options": "nosniff",
			"Cache-Control": "private, no-store, max-age=0",
		},
	)


@frappe.whitelist()
def get_document_preview_context(request_name: str, row_name: str) -> dict:
	"""Return essential entered request fields relevant to the document being previewed."""
	req, row = _get_doc_row(request_name, row_name)
	perms = get_permission_flags()
	can_reveal = bool(perms.get("can_reveal_sensitive"))
	dt = row.document_type

	fields: list[dict] = [
		{"label": "Employee Name", "value": req.employee_name or "—"},
		{"label": "Employee ID", "value": req.employee_id or "Pending", "mono": True},
	]
	if dt == "Aadhaar":
		fields += [
			{
				"label": "Aadhaar Number",
				"value": mask_aadhaar(req.aadhaar_number) or "Not entered",
				"mono": True,
				"reveal_field": "aadhaar_number" if (can_reveal and req.aadhaar_number) else "",
			},
			{"label": "Date of Birth", "value": str(req.date_of_birth or "—")},
			{"label": "Present Address", "value": f"{req.present_address or '—'}{f' ({req.pin_code})' if req.pin_code else ''}"},
		]
	elif dt == "PAN":
		fields += [
			{
				"label": "PAN Number",
				"value": mask_pan(req.pan_number) or "Not entered",
				"mono": True,
				"reveal_field": "pan_number" if (can_reveal and req.pan_number) else "",
			},
			{"label": "Date of Birth", "value": str(req.date_of_birth or "—")},
			{"label": "Father's Name", "value": req.father_name or "—"},
		]
	elif dt == "Family Aadhaar":
		fields += [{"label": "Justification", "value": row.justification or "—"}]
	elif dt in {"Bank Passbook", "Cancelled Cheque"}:
		fields += [
			{"label": "Bank Name", "value": req.bank_name or "Not entered"},
			{"label": "IFSC", "value": req.bank_ifsc or "Not entered", "mono": True},
			{
				"label": "Account Number",
				"value": mask_bank_account(req.bank_account_number) or "Not entered",
				"mono": True,
				"reveal_field": "bank_account_number" if (can_reveal and req.bank_account_number) else "",
			},
		]
	elif dt in {"Previous Salary Slips", "Previous Employer Documents"}:
		fields += [
			{"label": "Previous Employer", "value": req.previous_employer or "Not entered"},
			{"label": "Total Experience", "value": f"{req.total_experience or 0} yrs"},
			{"label": "Salary Offered", "value": f"₹ {req.salary_offered}" if req.salary_offered else "—"},
			{"label": "Annual CTC", "value": f"₹ {req.annual_ctc}" if req.annual_ctc else "—"},
		]
	elif dt in {
		"Class X Certificate",
		"Class XII Certificate",
		"Graduation Certificate",
		"Other Qualification Certificate",
		"Technical Certificate",
	}:
		fields += [
			{"label": "Date of Birth", "value": str(req.date_of_birth or "—")},
			{"label": "Qualification", "value": req.qualification or "—"},
			{"label": "Additional Qualification", "value": req.additional_qualification or "—"},
		]
	else:
		fields += [
			{"label": "Designation", "value": req.designation or "—"},
			{"label": "Mobile", "value": req.mobile_number or "—", "mono": True},
			{"label": "Email", "value": req.email_id or "—"},
		]

	return {
		"request_name": req.name,
		"row_name": row.name,
		"document_type": dt,
		"verification_status": row.verification_status,
		"hr_remarks": row.hr_remarks or "",
		"fields": fields,
	}


@frappe.whitelist()
def preview_document(request_name: str, row_name: str):
	return _stream(request_name, row_name, as_attachment=False)


@frappe.whitelist()
def download_document(request_name: str, row_name: str):
	return _stream(request_name, row_name, as_attachment=True)
