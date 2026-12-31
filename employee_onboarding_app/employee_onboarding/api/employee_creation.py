# Copyright (c) 2026, Adithya and contributors
# For license information, please see license.txt

from __future__ import annotations

import frappe
from frappe import _
from frappe.utils import now_datetime

from employee_onboarding_app.employee_onboarding.services.audit_service import log_approval_event
from employee_onboarding_app.employee_onboarding.services.cache_service import invalidate_dashboards
from employee_onboarding_app.employee_onboarding.services.notification_service import notify_request_owner
from employee_onboarding_app.employee_onboarding.services.permission_service import (
	assert_can_access_request,
	require_flag,
)
from employee_onboarding_app.employee_onboarding.services.validation_service import (
	validate_ready_for_approval,
)
from employee_onboarding_app.employee_onboarding.workflows.onboarding import (
	STATUS_CREATED,
	STATUS_VERIFIED,
	assert_transition,
)


def _split_name(full_name: str) -> tuple[str, str | None, str | None]:
	parts = [p for p in (full_name or "").strip().split() if p]
	if not parts:
		return "Employee", None, None
	if len(parts) == 1:
		return parts[0], None, None
	if len(parts) == 2:
		return parts[0], None, parts[1]
	return parts[0], " ".join(parts[1:-1]), parts[-1]


@frappe.whitelist()
def create_employee_from_onboarding(request_name: str) -> dict:
	"""
	One-click, row-locked, idempotent Employee master creation (PRD Sec 13).
	Also triggers standard HRMS `Employee Onboarding` if a template is configured.
	"""
	require_flag("can_approve", _("Only HR Manager can approve and create Employee records."))

	locked = frappe.db.sql(
		"SELECT name FROM `tabEmployee Onboarding Request` WHERE name = %s FOR UPDATE",
		(request_name,),
		as_dict=True,
	)
	if not locked:
		frappe.throw(_("Onboarding request '{0}' not found.").format(request_name), frappe.DoesNotExistError)

	req = frappe.get_doc("Employee Onboarding Request", request_name)
	assert_can_access_request(req, ptype="write")

	# Strict idempotency
	if req.status == STATUS_CREATED and req.created_employee and frappe.db.exists("Employee", req.created_employee):
		return {
			"already_created": True,
			"employee": req.created_employee,
			"employee_id": req.employee_id,
			"status": STATUS_CREATED,
			"hrms_onboarding": req.created_hrms_onboarding,
		}

	if req.status != STATUS_VERIFIED:
		assert_transition(req.status, STATUS_CREATED)

	errors = validate_ready_for_approval(req)
	if errors:
		frappe.throw("<br>".join(str(e) for e in errors), title=_("Approval Checks Incomplete"))

	existing_emp = frappe.db.exists("Employee", req.employee_id) or frappe.db.exists(
		"Employee", {"employee_number": req.employee_id}
	)
	if existing_emp:
		existing_name = existing_emp if isinstance(existing_emp, str) else req.employee_id
		if frappe.db.get_value("Employee", existing_name, "custom_onboarding_request") == req.name:
			req.db_set({"created_employee": existing_name, "status": STATUS_CREATED}, update_modified=True)
			invalidate_dashboards()
			return {"already_created": True, "employee": existing_name, "employee_id": req.employee_id, "status": STATUS_CREATED}
		frappe.throw(_("Employee ID '{0}' is already assigned to Employee '{1}'.").format(req.employee_id, existing_name))

	first_name, middle_name, last_name = _split_name(req.employee_name)
	emp_data = {
		"doctype": "Employee",
		"first_name": first_name,
		"middle_name": middle_name,
		"last_name": last_name,
		"employee_name": req.employee_name,
		"employee_number": req.employee_id,
		"company": req.company,
		"branch": req.branch,
		"department": req.department,
		"designation": req.designation,
		"employment_type": req.employment_type,
		"date_of_joining": req.date_of_joining,
		"date_of_birth": req.date_of_birth,
		"gender": req.gender,
		"blood_group": req.blood_group,
		"marital_status": req.marital_status,
		"cell_number": req.mobile_number,
		"emergency_phone_number": req.alternative_contact_number,
		"personal_email": req.email_id,
		"current_address": req.present_address,
		"permanent_address": req.permanent_address or req.present_address,
		"status": "Active",
		"ctc": req.annual_ctc or (float(req.salary_offered or 0) * 12 if req.salary_offered else 0),
		"salary_currency": frappe.db.get_value("Company", req.company, "default_currency") or "INR",
		"salary_mode": "Bank",
		"bank_name": req.bank_name,
		"bank_ac_no": req.bank_account_number,
		"ifsc_code": req.bank_ifsc,
		"pan_number": req.pan_number,
		"custom_division": req.division,
		"custom_father_name": req.father_name,
		"custom_mother_name": req.get("mother_name"),
		"custom_spouse_name": "" if req.marital_status == "Single" else req.spouse_name,
		"custom_pin_code": req.pin_code,
		"custom_pf_applicable": req.pf_applicable,
		"custom_esic_applicable": req.esic_applicable,
		"custom_aadhaar_number": req.aadhaar_number,
		"custom_uan_number": req.uan_number,
		"custom_esic_number": req.esic_number,
		"custom_onboarding_request": req.name,
		"custom_drive_folder_id": req.drive_folder_id,
		"custom_drive_folder_url": req.drive_folder_url,
	}

	emp_meta = frappe.get_meta("Employee")
	filtered = {"doctype": "Employee"}
	for k, v in emp_data.items():
		if k != "doctype" and emp_meta.has_field(k) and v is not None and v != "":
			filtered[k] = v

	emp = frappe.get_doc(filtered)
	emp.flags.from_onboarding_request = True
	emp.flags.ignore_permissions = True
	emp.insert(ignore_permissions=True)

	# Optionally trigger standard readymade HRMS `Employee Onboarding` checklist if template selected
	hrms_onb_name = None
	template = req.hrms_onboarding_template or frappe.db.get_single_value(
		"Employee Onboarding Settings", "default_hrms_onboarding_template"
	)
	if template and frappe.db.exists("Employee Onboarding Template", template):
		try:
			hrms_onb = frappe.get_doc(
				{
					"doctype": "Employee Onboarding",
					"employee": emp.name,
					"employee_name": emp.employee_name,
					"company": emp.company,
					"department": emp.department,
					"designation": emp.designation,
					"date_of_joining": emp.date_of_joining,
					"employee_onboarding_template": template,
				}
			)
			hrms_onb.flags.ignore_permissions = True
			hrms_onb.insert(ignore_permissions=True)
			hrms_onb_name = hrms_onb.name
		except Exception:
			frappe.log_error(frappe.get_traceback(), "Optional HRMS Employee Onboarding Creation Failed")

	# Mark ID Allocation Log entry as Used
	if frappe.db.exists("Employee ID Allocation Log", {"employee_id": req.employee_id}):
		frappe.db.set_value(
			"Employee ID Allocation Log",
			{"employee_id": req.employee_id},
			"allocation_status",
			"Used",
		)

	now = now_datetime()
	prev_status = req.status
	req.db_set(
		{
			"created_employee": emp.name,
			"created_hrms_onboarding": hrms_onb_name,
			"approved_by": frappe.session.user,
			"approved_on": now,
			"creation_result": f"Created Employee {emp.name} on {now}." + (f" HRMS Onboarding: {hrms_onb_name}" if hrms_onb_name else ""),
			"status": STATUS_CREATED,
		},
		update_modified=True,
	)
	invalidate_dashboards()

	log_approval_event(
		action="Approve & Create Employee",
		onboarding_request=req.name,
		previous_status=prev_status,
		new_status=STATUS_CREATED,
		remarks=f"Created Employee {emp.name}",
		related_employee=emp.name,
	)

	notify_request_owner(
		req,
		subject=_("Employee {0} Created — {1}").format(emp.name, req.employee_name),
		message=_("Request {0} has been approved. Employee {1} is now active.").format(req.name, emp.name),
	)
	return {
		"already_created": False,
		"employee": emp.name,
		"employee_id": req.employee_id,
		"status": STATUS_CREATED,
		"hrms_onboarding": hrms_onb_name,
	}
