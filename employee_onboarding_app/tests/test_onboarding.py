# Copyright (c) 2026, Adithya and contributors
# For license information, please see license.txt

from __future__ import annotations

import frappe
from frappe.tests import IntegrationTestCase

from employee_onboarding_app.employee_onboarding.services.validation_service import (
	validate_ready_for_submission,
	validate_request_formats,
)
from employee_onboarding_app.employee_onboarding.workflows.onboarding import (
	STATUS_CLARIFICATION,
	STATUS_CREATED,
	STATUS_DRAFT,
	STATUS_ID_ALLOCATED,
	STATUS_ID_PENDING,
	STATUS_REJECTED,
	STATUS_SUBMITTED,
	assert_transition,
)


class TestOnboardingValidationAndWorkflow(IntegrationTestCase):
	def tearDown(self):
		frappe.db.rollback()
		super().tearDown()

	def test_valid_formats_pass_and_age_computed(self):
		doc = frappe._dict(
			date_of_birth="1995-06-15",
			email_id="candidate@example.com",
			mobile_number="+91 9876543210",
			alternative_contact_number="9123456789",
			pin_code="590001",
			pan_number="abcpk1234f",
			aadhaar_number="3562 9481 7250",
			bank_name="State Bank of India",
			bank_ifsc="sbin0001234",
			bank_account_number="123456789012",
			uan_number="123456789012",
			esic_number="12345678901234567",
			total_experience=2.5,
		)
		validate_request_formats(doc)
		self.assertEqual(doc.mobile_number, "9876543210")
		self.assertEqual(doc.pan_number, "ABCPK1234F")
		self.assertEqual(doc.aadhaar_number, "356294817250")
		self.assertEqual(doc.bank_ifsc, "SBIN0001234")
		self.assertGreaterEqual(doc.age, 30)

	def test_invalid_formats_rejected(self):
		cases = [
			{"date_of_birth": "2099-01-01"},
			{"date_of_birth": "2012-06-15"},  # under 18 years old
			{"email_id": "not-an-email"},
			{"mobile_number": "12345"},
			{"pin_code": "000123"},
			{"pan_number": "BADPAN"},
			{"pan_number": "ABCDE1234F"},  # sample PAN & 4th char != P
			{"pan_number": "ABCCK1234F"},  # 4th char 'C' (Company), not 'P' (Individual)
			{"aadhaar_number": "123456789012"},  # starts with 1
			{"aadhaar_number": "659548656589"},  # invalid Verhoeff checksum
			{"aadhaar_number": "222222222222"},  # repeated dummy digits
			{"bank_ifsc": "SBIN0001234"},  # IFSC without Bank Name
			{"bank_name": "KVGB", "bank_ifsc": "SBIN0001234"},  # mismatched prefix
			{"bank_name": "State Bank of India", "bank_ifsc": "SBIN1234567"},  # 5th char != 0
		]
		for bad in cases:
			doc = frappe._dict(
				date_of_birth=None, email_id=None, mobile_number=None, alternative_contact_number=None,
				pin_code=None, pan_number=None, aadhaar_number=None, bank_ifsc=None,
				bank_account_number=None, uan_number=None, esic_number=None, total_experience=0,
			)
			doc.update(bad)
			with self.assertRaises(frappe.ValidationError, msg=f"Should reject {bad}"):
				validate_request_formats(doc)

	def test_incomplete_request_cannot_submit(self):
		doc = frappe._dict(
			employee_id=None,
			employee_name="Incomplete User",
			company="Anusharan Enterprises",
			division="AE",
			branch="AE",
			documents=[],
		)
		errors = validate_ready_for_submission(doc)
		self.assertTrue(any("Employee ID" in str(e) for e in errors))
		self.assertTrue(any("disclaimer" in str(e).lower() for e in errors))

	def test_workflow_transition_guards(self):
		# Valid path
		assert_transition(STATUS_ID_PENDING, STATUS_ID_ALLOCATED)
		assert_transition(STATUS_ID_ALLOCATED, STATUS_DRAFT)
		assert_transition(STATUS_DRAFT, STATUS_SUBMITTED)
		assert_transition(STATUS_CLARIFICATION, STATUS_SUBMITTED)
		# Invalid bypasses
		with self.assertRaises(frappe.ValidationError):
			assert_transition(STATUS_ID_PENDING, STATUS_CREATED)
		with self.assertRaises(frappe.ValidationError):
			assert_transition(STATUS_DRAFT, STATUS_CREATED)
		with self.assertRaises(frappe.ValidationError):
			assert_transition(STATUS_REJECTED, STATUS_SUBMITTED)
		with self.assertRaises(frappe.ValidationError):
			assert_transition(STATUS_CREATED, STATUS_DRAFT)
