# Copyright (c) 2026, Adithya and contributors
# For license information, please see license.txt

from __future__ import annotations


class OnboardingEmployeeMixin:
	"""
	Frappe v16 extend_doctype_class mixin for Employee.
	Assigns allocated ID (e.g., 10001, 140001, 260001) as Employee.name for
	onboarded hires while preserving all legacy HR-EMP-* records and manual creates.
	"""

	def autoname(self):
		if self.flags.get("from_onboarding_request") and self.employee_number:
			allocated_id = str(self.employee_number).strip()
			self.name = allocated_id
			self.employee = allocated_id
			return
		super().autoname()
