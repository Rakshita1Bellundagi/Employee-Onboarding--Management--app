# Copyright (c) 2026, Adithya and contributors
# For license information, please see license.txt

from __future__ import annotations

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import now_datetime


class EmployeeOnboardingRequest(Document):
	def validate(self):
		if self.same_as_present_address and self.present_address:
			self.permanent_address = self.present_address

		# Validate division / company consistency
		if self.division:
			div_company = frappe.db.get_value("Onboarding Division", self.division, "company")
			if div_company:
				if not self.company:
					self.company = div_company
				elif self.company != div_company:
					frappe.throw(
						_("Division '{0}' belongs to Company '{1}', not '{2}'.").format(
							self.division, div_company, self.company
						)
					)

		# Server-side Company / Branch scoping
		if not self.flags.get("ignore_scope_check"):
			from employee_onboarding_app.employee_onboarding.services.permission_service import (
				assert_company_branch_access,
			)

			assert_company_branch_access(company=self.company, branch=self.branch)

		# Prevent altering allocated employee_id
		if not self.is_new() and not self.flags.get("allow_id_allocation"):
			prev = self.get_doc_before_save()
			if prev and prev.employee_id and prev.employee_id != self.employee_id:
				frappe.throw(_("Allocated Employee ID cannot be altered."), frappe.PermissionError)

		from employee_onboarding_app.employee_onboarding.services.validation_service import (
			validate_request_formats,
		)

		validate_request_formats(self)
		self._validate_no_duplicates()

		# Snapshot declarations on acknowledgement
		if (
			self.disclaimer_acknowledged
			and self.internal_transfer_consent
			and self.terms_accepted
			and not self.acknowledged_on
		):
			self._snapshot_declarations()
			self.acknowledged_by = frappe.session.user
			self.acknowledged_on = now_datetime()

	def _validate_no_duplicates(self):
		if self.employee_id:
			eid = str(self.employee_id).strip()
			self.employee_id = eid
			other_req = frappe.db.get_value(
				"Employee Onboarding Request",
				{"employee_id": eid, "name": ["!=", self.name or ""]},
				"name",
			)
			if other_req:
				frappe.throw(
					_("Duplicate Employee ID '{0}' is already linked to request '{1}'.").format(eid, other_req)
				)
			existing_emp = frappe.db.get_value("Employee", eid, "name") or frappe.db.get_value(
				"Employee", {"employee_number": eid}, "name"
			)
			if existing_emp and existing_emp != self.created_employee:
				frappe.throw(
					_("Duplicate Employee ID '{0}' already exists in Employee master ('{1}').").format(
						eid, existing_emp
					)
				)

		if self.pan_number:
			dup_req = frappe.db.get_value(
				"Employee Onboarding Request",
				{"pan_number": self.pan_number, "name": ["!=", self.name or ""], "status": ["!=", "Rejected"]},
				["name", "employee_name"],
				as_dict=True,
			)
			if dup_req:
				frappe.throw(
					_("Duplicate PAN Number: already registered on request '{0}' ({1}).").format(
						dup_req.name, dup_req.employee_name
					)
				)
			dup_emp = frappe.db.get_value(
				"Employee",
				{"pan_number": self.pan_number, "name": ["!=", self.created_employee or ""]},
				["name", "employee_name"],
				as_dict=True,
			)
			if dup_emp:
				frappe.throw(
					_("Duplicate PAN Number: already exists on Employee '{0}' ({1}).").format(
						dup_emp.name, dup_emp.employee_name
					)
				)

		if self.aadhaar_number:
			dup_req = frappe.db.get_value(
				"Employee Onboarding Request",
				{"aadhaar_number": self.aadhaar_number, "name": ["!=", self.name or ""], "status": ["!=", "Rejected"]},
				["name", "employee_name"],
				as_dict=True,
			)
			if dup_req:
				frappe.throw(
					_("Duplicate Aadhaar Number: already registered on request '{0}' ({1}).").format(
						dup_req.name, dup_req.employee_name
					)
				)
			if frappe.get_meta("Employee").has_field("custom_aadhaar_number"):
				dup_emp = frappe.db.get_value(
					"Employee",
					{"custom_aadhaar_number": self.aadhaar_number, "name": ["!=", self.created_employee or ""]},
					["name", "employee_name"],
					as_dict=True,
				)
				if dup_emp:
					frappe.throw(
						_("Duplicate Aadhaar Number: already exists on Employee '{0}' ({1}).").format(
							dup_emp.name, dup_emp.employee_name
						)
					)

	def _snapshot_declarations(self):
		if not frappe.db.exists("DocType", "Employee Onboarding Settings"):
			return
		s = frappe.get_single("Employee Onboarding Settings")
		self.declaration_version = s.declaration_version or "v1.0-DRAFT"
		self.terms_version = s.declaration_version or "v1.0-DRAFT"
		if not self.declaration_text_en:
			self.declaration_text_en = s.declaration_text_en
		if not self.declaration_text_hi:
			self.declaration_text_hi = s.declaration_text_hi
		if not self.declaration_text_kn:
			self.declaration_text_kn = s.declaration_text_kn
