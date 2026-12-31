# Copyright (c) 2026, Adithya and contributors
# For license information, please see license.txt

from __future__ import annotations

import re

import frappe
from frappe.utils import now_datetime

_SECRET_RE = re.compile(
	r"(private_key|client_secret|refresh_token|access_token|authorization|bearer\s+\S+)",
	re.IGNORECASE,
)


def _scrub(text: str | None, limit: int = 1000) -> str:
	if not text:
		return ""
	s = str(text)
	if _SECRET_RE.search(s):
		return "[redacted sensitive details]"
	return s[:limit]


def log_id_allocation(
	employee_id: str,
	division: str,
	series: str,
	onboarding_request: str | None = None,
	status: str = "Allocated",
	reason: str = "",
) -> None:
	try:
		doc = frappe.get_doc(
			{
				"doctype": "Employee ID Allocation Log",
				"employee_id": employee_id,
				"division": division,
				"series": series,
				"onboarding_request": onboarding_request,
				"allocated_by": frappe.session.user,
				"allocation_timestamp": now_datetime(),
				"allocation_status": status,
				"reason": _scrub(reason),
			}
		)
		doc.flags.ignore_permissions = True
		doc.insert(ignore_permissions=True)
	except Exception:
		frappe.log_error(frappe.get_traceback(), "Employee ID Allocation Log Failed")


def log_approval_event(
	action: str,
	onboarding_request: str | None = None,
	previous_status: str = "",
	new_status: str = "",
	remarks: str = "",
	reason: str = "",
	related_employee: str | None = None,
	related_document_reference: str | None = None,
) -> None:
	try:
		doc = frappe.get_doc(
			{
				"doctype": "Onboarding Approval Log",
				"onboarding_request": onboarding_request,
				"action": action,
				"previous_status": previous_status,
				"new_status": new_status,
				"action_by": frappe.session.user,
				"action_timestamp": now_datetime(),
				"remarks": _scrub(remarks),
				"reason": _scrub(reason),
				"related_employee": related_employee,
				"related_document_reference": related_document_reference,
			}
		)
		doc.flags.ignore_permissions = True
		doc.insert(ignore_permissions=True)
	except Exception:
		frappe.log_error(frappe.get_traceback(), "Onboarding Approval Log Failed")


def log_integration_event(
	operation: str,
	onboarding_request: str | None = None,
	status: str = "Success",
	error_category: str = "",
	details: str = "",
	error_message: str = "",
	retry_status: str = "N/A",
) -> None:
	try:
		doc = frappe.get_doc(
			{
				"doctype": "Onboarding Integration Log",
				"operation": operation,
				"onboarding_request": onboarding_request,
				"status": status,
				"error_category": error_category,
				"failure_time": now_datetime(),
				"actor": frappe.session.user,
				"retry_status": retry_status,
				"resolution_status": "Resolved" if status == "Success" else "Open",
				"details": _scrub(details),
				"error_message": _scrub(error_message),
			}
		)
		doc.flags.ignore_permissions = True
		doc.insert(ignore_permissions=True)
	except Exception:
		frappe.log_error(frappe.get_traceback(), "Onboarding Integration Log Failed")
