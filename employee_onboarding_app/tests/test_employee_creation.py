# Copyright (c) 2026, Adithya and contributors
# For license information, please see license.txt

from __future__ import annotations

import frappe
from frappe.tests import IntegrationTestCase

from employee_onboarding_app.employee_onboarding.api.employee_creation import (
	create_employee_from_onboarding,
)
from employee_onboarding_app.employee_onboarding.services.validation_service import (
	get_mandatory_document_types,
)
from employee_onboarding_app.employee_onboarding.workflows.onboarding import (
	STATUS_CREATED,
	STATUS_DRAFT,
	STATUS_VERIFIED,
)


def _make_verified_request(emp_id: str = "10888"):
	req = frappe.get_doc(
		{
			"doctype": "Employee Onboarding Request",
			"employee_id": emp_id,
			"employee_name": "Unit Test Employee",
			"company": "Anusharan Enterprises",
			"division": "AE",
			"branch": "AE",
			"designation": "IT intern",
			"employment_type": "Full-time",
			"date_of_joining": "2026-12-29",
			"date_of_birth": "1996-05-10",
			"gender": "Male",
			"marital_status": "Single",
			"mobile_number": "9876543210",
			"email_id": "unit.test.emp@example.com",
			"present_address": "Belagavi, Karnataka",
			"pin_code": "590001",
			"pan_number": "ZZZPT9876Q",
			"aadhaar_number": "784512369842",
			"bank_name": "State Bank of India",
			"bank_ifsc": "SBIN0001234",
			"bank_account_number": "998877665544",
			"salary_offered": 25000,
			"disclaimer_acknowledged": 1,
			"internal_transfer_consent": 1,
			"terms_accepted": 1,
			"status": STATUS_VERIFIED,
		}
	)
	for dtype in get_mandatory_document_types(req):
		req.append(
			"documents",
			{
				"document_type": dtype,
				"stored_file_name": f"{dtype.lower().replace(' ', '_')}.pdf",
				"google_drive_file_id": f"mock-id-{dtype}",
				"upload_status": "Uploaded",
				"verification_status": "Verified",
				"version": 1,
			},
		)
	req.flags.ignore_scope_check = True
	req.insert(ignore_permissions=True)
	return req


class TestEmployeeCreation(IntegrationTestCase):
	def setUp(self):
		super().setUp()
		frappe.set_user("Administrator")

	def tearDown(self):
		frappe.set_user("Administrator")
		if frappe.db.exists("Employee", "10888"):
			frappe.delete_doc("Employee", "10888", ignore_permissions=True, force=True)
		frappe.db.rollback()
		super().tearDown()

	def test_creates_employee_with_allocated_id_and_is_idempotent(self):
		req = _make_verified_request("10888")
		first = create_employee_from_onboarding(req.name)
		second = create_employee_from_onboarding(req.name)

		self.assertFalse(first["already_created"])
		self.assertTrue(second["already_created"])
		self.assertEqual(first["employee"], "10888")
		self.assertEqual(second["employee"], "10888")
		self.assertEqual(first["status"], STATUS_CREATED)

		emp = frappe.get_doc("Employee", "10888")
		self.assertEqual(emp.employee_number, "10888")
		self.assertEqual(emp.company, "Anusharan Enterprises")
		self.assertEqual(emp.custom_onboarding_request, req.name)
		self.assertEqual(float(emp.ctc), 300000.0)

	def test_blocks_creation_when_not_verified(self):
		req = _make_verified_request("10889")
		req.db_set("status", STATUS_DRAFT, update_modified=False)
		with self.assertRaises(frappe.ValidationError):
			create_employee_from_onboarding(req.name)

	def test_cre_cannot_approve_or_create_employee(self):
		req = _make_verified_request("10890")
		if frappe.db.exists("User", "cre.ae@anusharan.local"):
			frappe.set_user("cre.ae@anusharan.local")
			with self.assertRaises(frappe.PermissionError):
				create_employee_from_onboarding(req.name)
