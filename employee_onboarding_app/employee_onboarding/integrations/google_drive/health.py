# Copyright (c) 2026, Adithya and contributors
# For license information, please see license.txt

from __future__ import annotations

import frappe
from frappe import _
from frappe.utils import now_datetime

from employee_onboarding_app.employee_onboarding.integrations.google_drive.client import (
	get_drive_service,
	get_storage_context,
)
from employee_onboarding_app.employee_onboarding.integrations.google_drive.oauth import classify_drive_error
from employee_onboarding_app.employee_onboarding.services.audit_service import log_integration_event


def check_drive_health() -> dict:
	"""Admin-only health check: verifies OAuth/SA token, API v3, and Root Folder access."""
	ctx = get_storage_context()
	if not ctx["root_folder_id"]:
		frappe.throw(_("Root Folder ID is not configured."))

	now = now_datetime()
	try:
		service = get_drive_service()
		meta = (
			service.files()
			.get(
				fileId=ctx["root_folder_id"],
				fields="id, name, mimeType, driveId",
				supportsAllDrives=True,
			)
			.execute()
		)
		frappe.db.set_single_value("Employee Onboarding Settings", "last_connection_status", "Connected")
		frappe.db.set_single_value("Employee Onboarding Settings", "last_connection_checked_on", now)
		frappe.db.set_single_value("Employee Onboarding Settings", "last_connection_error", "")
		log_integration_event(
			operation="Drive Health Check",
			status="Success",
			details=f"Connected [{ctx['storage_mode']}] to '{meta.get('name')}' ({meta.get('id')}).",
		)
		return {
			"ok": True,
			"storage_mode": ctx["storage_mode"],
			"folder_id": meta.get("id"),
			"folder_name": meta.get("name"),
			"drive_id": meta.get("driveId") or ctx["shared_drive_id"],
			"checked_on": str(now),
		}
	except Exception as exc:
		cat = classify_drive_error(exc)
		frappe.db.set_single_value("Employee Onboarding Settings", "last_connection_status", f"Failed ({cat})")
		frappe.db.set_single_value("Employee Onboarding Settings", "last_connection_checked_on", now)
		frappe.db.set_single_value("Employee Onboarding Settings", "last_connection_error", str(exc)[:500])
		log_integration_event(
			operation="Drive Health Check",
			status="Failed",
			error_category=cat,
			details="Connection test failed.",
			error_message=str(exc),
		)
		frappe.throw(_("Google Drive health check failed ({0}): {1}").format(cat, str(exc)))
