# Copyright (c) 2026, Adithya and contributors
# For license information, please see license.txt

from __future__ import annotations

import frappe


def _is_email_configured() -> bool:
	return bool(frappe.db.exists("Email Account", {"enable_outgoing": 1, "default_outgoing": 1}))


def _role_users(roles: list[str]) -> list[str]:
	users = set(
		frappe.get_all("Has Role", filters={"role": ["in", roles], "parenttype": "User"}, pluck="parent")
	)
	if not users:
		return []
	enabled = frappe.get_all(
		"User", filters={"name": ["in", list(users)], "enabled": 1, "name": ["not in", ["Guest"]]}, pluck="name"
	)
	return [u for u in enabled if u != frappe.session.user]


def notify_users(recipients: list[str], subject: str, message: str, reference_name: str | None = None) -> None:
	if not recipients:
		return
	try:
		s = frappe.get_single("Employee Onboarding Settings")
		targets = sorted({r for r in recipients if r and r != "Guest" and r != frappe.session.user})
		if s.enable_in_app_notifications:
			for u in targets:
				n = frappe.get_doc(
					{
						"doctype": "Notification Log",
						"subject": subject,
						"email_content": message,
						"for_user": u,
						"type": "Alert",
						"document_type": "Employee Onboarding Request",
						"document_name": reference_name,
					}
				)
				n.flags.ignore_permissions = True
				n.insert(ignore_permissions=True)
		if s.enable_email_notifications and _is_email_configured():
			frappe.sendmail(
				recipients=targets,
				subject=subject,
				message=message,
				reference_doctype="Employee Onboarding Request",
				reference_name=reference_name,
				delayed=True,
			)
	except Exception:
		frappe.log_error(frappe.get_traceback(), "Onboarding Notification Failed")


def notify_hr_team(request_doc, subject: str, message: str) -> None:
	notify_users(_role_users(["HR User", "HR Manager"]), subject, message, request_doc.name)


def notify_request_owner(request_doc, subject: str, message: str) -> None:
	if request_doc.owner:
		notify_users([request_doc.owner], subject, message, request_doc.name)
