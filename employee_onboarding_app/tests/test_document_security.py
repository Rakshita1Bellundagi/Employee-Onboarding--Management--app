# Copyright (c) 2026, Adithya and contributors
# For license information, please see license.txt

from __future__ import annotations

import frappe
from frappe.tests import IntegrationTestCase

from employee_onboarding_app.employee_onboarding.api.documents import _get_doc_row
from employee_onboarding_app.employee_onboarding.services.validation_service import (
	validate_upload_file,
)


class TestDocumentSecurity(IntegrationTestCase):
	def tearDown(self):
		frappe.set_user("Administrator")
		frappe.db.rollback()
		super().tearDown()

	def test_valid_pdf_and_png_magic_bytes_pass(self):
		ext, mime = validate_upload_file("aadhaar.pdf", "application/pdf", b"%PDF-1.4\nbody")
		self.assertEqual((ext, mime), ("pdf", "application/pdf"))

		ext2, mime2 = validate_upload_file("photo.png", "image/png", b"\x89PNG\r\n\x1a\ncontent")
		self.assertEqual((ext2, mime2), ("png", "image/png"))

	def test_document_size_ranges_enforced(self):
		def make_pdf(size_bytes: int) -> bytes:
			head = b"%PDF-1.4\n"
			return head + (b"0" * (size_bytes - len(head)))

		# PAN, Aadhaar, Bank Passbook, Photograph: smaller allowed, max 200 KB
		for dt in ("PAN", "Aadhaar", "Bank Passbook", "Photograph"):
			validate_upload_file(f"{dt}.pdf", "application/pdf", make_pdf(39 * 1024), document_type=dt)
			validate_upload_file(f"{dt}.pdf", "application/pdf", make_pdf(50 * 1024), document_type=dt)
			validate_upload_file(f"{dt}.pdf", "application/pdf", make_pdf(200 * 1024), document_type=dt)
			with self.assertRaises(frappe.ValidationError, msg=f"{dt} above 200 KB must fail"):
				validate_upload_file(f"{dt}.pdf", "application/pdf", make_pdf(201 * 1024), document_type=dt)

		# All remaining documents: smaller allowed, max 100 KB
		for dt in ("Class X Certificate", "Signed Resume", "Previous Employer Documents", "Cancelled Cheque"):
			validate_upload_file(f"{dt}.pdf", "application/pdf", make_pdf(20 * 1024), document_type=dt)
			validate_upload_file(f"{dt}.pdf", "application/pdf", make_pdf(100 * 1024), document_type=dt)
			with self.assertRaises(frappe.ValidationError, msg=f"{dt} above 100 KB must fail"):
				validate_upload_file(f"{dt}.pdf", "application/pdf", make_pdf(101 * 1024), document_type=dt)

	def test_spoofed_and_double_extension_files_rejected(self):
		# EXE content disguised as PDF
		with self.assertRaises(frappe.ValidationError):
			validate_upload_file("resume.pdf", "application/pdf", b"MZ\x90\x00fake-exe")
		# Double extension attack
		with self.assertRaises(frappe.ValidationError):
			validate_upload_file("scan.php.pdf", "application/pdf", b"%PDF-1.4\nbody")
		# Disallowed extension
		with self.assertRaises(frappe.ValidationError):
			validate_upload_file("script.exe", "application/octet-stream", b"MZ")
		# Empty file
		with self.assertRaises(frappe.ValidationError):
			validate_upload_file("empty.pdf", "application/pdf", b"")

	def test_idor_document_access_blocked_across_branches(self):
		frappe.set_user("Administrator")
		req = frappe.get_doc(
			{
				"doctype": "Employee Onboarding Request",
				"employee_name": "IDOR Doc Guard",
				"company": "Anusharan Enterprises",
				"division": "AE",
				"branch": "AE",
				"designation": "IT intern",
				"employment_type": "Full-time",
				"date_of_joining": "2026-12-29",
			}
		)
		row = req.append(
			"documents",
			{
				"document_type": "PAN",
				"stored_file_name": "pan.pdf",
				"google_drive_file_id": "drive-secret-123",
				"upload_status": "Uploaded",
				"version": 1,
			},
		)
		req.flags.ignore_scope_check = True
		req.insert(ignore_permissions=True)

		if frappe.db.exists("User", "cre.gokak@anusharan.local"):
			frappe.set_user("cre.gokak@anusharan.local")
			with self.assertRaises(frappe.PermissionError):
				_get_doc_row(req.name, row.name)

		# Wrong row_name on same request must throw DoesNotExistError
		frappe.set_user("Administrator")
		with self.assertRaises(frappe.DoesNotExistError):
			_get_doc_row(req.name, "nonexistent-row-id")
