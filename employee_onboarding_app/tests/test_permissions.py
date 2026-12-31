# Copyright (c) 2026, Adithya and contributors
# For license information, please see license.txt

from __future__ import annotations

import frappe
from frappe.tests import IntegrationTestCase

from employee_onboarding_app.employee_onboarding.api.onboarding import (
	get_admin_settings,
	reveal_sensitive_field,
	run_report,
)
from employee_onboarding_app.employee_onboarding.services.permission_service import (
	get_permission_flags,
	has_request_permission,
	mask_aadhaar,
	mask_bank_account,
	mask_pan,
)


class TestPermissionsAndMasking(IntegrationTestCase):
	def tearDown(self):
		frappe.set_user("Administrator")
		frappe.db.rollback()
		super().tearDown()

	def test_pii_masking(self):
		self.assertEqual(mask_pan("ABCDE1234F"), "AB******4F")
		self.assertEqual(mask_aadhaar("234567890123"), "XXXX-XXXX-0123")
		self.assertEqual(mask_bank_account("123456789012"), "XXXXXXXX9012")
		self.assertEqual(mask_pan(""), "")

	def test_role_flag_matrix(self):
		if frappe.db.exists("User", "cre.ae@anusharan.local"):
			f = get_permission_flags("cre.ae@anusharan.local")
			self.assertTrue(f["can_create"])
			self.assertFalse(f["can_allocate_id"])
			self.assertFalse(f["can_approve"])
			self.assertFalse(f["can_reveal_sensitive"])
			self.assertFalse(f["can_view_reports"])

		if frappe.db.exists("User", "hr.user@anusharan.local"):
			f = get_permission_flags("hr.user@anusharan.local")
			self.assertTrue(f["can_verify"])
			self.assertTrue(f["can_return"])
			self.assertFalse(f["can_approve"])
			self.assertFalse(f["can_reveal_sensitive"])
			self.assertFalse(f["can_view_integration_logs"])

		if frappe.db.exists("User", "hr.manager@anusharan.local"):
			f = get_permission_flags("hr.manager@anusharan.local")
			self.assertTrue(f["can_allocate_id"])
			self.assertTrue(f["can_approve"])
			self.assertTrue(f["can_reveal_sensitive"])
			self.assertTrue(f["can_view_integration_logs"])
			self.assertFalse(f["can_manage_settings"])

	def test_branch_isolation_and_restricted_apis(self):
		frappe.set_user("Administrator")
		ae_req = frappe.get_doc(
			{
				"doctype": "Employee Onboarding Request",
				"employee_name": "AE Private Test",
				"company": "Anusharan Enterprises",
				"division": "AE",
				"branch": "AE",
				"designation": "IT intern",
				"employment_type": "Full-time",
				"date_of_joining": "2026-12-29",
				"pan_number": "ZZZPR9875Q",
			}
		)
		ae_req.flags.ignore_scope_check = True
		ae_req.insert(ignore_permissions=True)

		if frappe.db.exists("User", "cre.gokak@anusharan.local"):
			self.assertFalse(has_request_permission(ae_req, ptype="read", user="cre.gokak@anusharan.local"))
			frappe.set_user("cre.gokak@anusharan.local")
			with self.assertRaises(frappe.PermissionError):
				get_admin_settings()
			with self.assertRaises(frappe.PermissionError):
				run_report("onboarding_status")
			with self.assertRaises(frappe.PermissionError):
				reveal_sensitive_field(ae_req.name, "pan_number")

		if frappe.db.exists("User", "hr.user@anusharan.local"):
			frappe.set_user("hr.user@anusharan.local")
			with self.assertRaises(frappe.PermissionError):
				run_report("integration_errors")
			with self.assertRaises(frappe.PermissionError):
				reveal_sensitive_field(ae_req.name, "pan_number")
