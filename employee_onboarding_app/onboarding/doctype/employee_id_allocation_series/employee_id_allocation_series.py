# Copyright (c) 2026, Adithya and contributors
# For license information, please see license.txt

from __future__ import annotations

import frappe
from frappe import _
from frappe.model.document import Document


class EmployeeIDAllocationSeries(Document):
	def validate(self):
		self.series_prefix = str(self.series_prefix or "").strip()
		if not self.series_prefix.isdigit():
			frappe.throw(_("Series Prefix must contain digits only."))

		pad = int(self.sequence_padding or 4)
		if pad < 1 or pad > 8:
			frappe.throw(_("Sequence Padding must be between 1 and 8 digits."))
		self.sequence_padding = pad

		next_num = int(self.next_employee_number or 0)
		if next_num < 1:
			frappe.throw(_("Next Employee Number must be at least 1."))

		max_num = (10**pad) - 1
		if next_num > max_num:
			frappe.throw(
				_("Next Employee Number ({0}) exceeds maximum ({1}) for {2}-digit sequence padding.").format(
					next_num, max_num, pad
				)
			)

		if self.active and not self.company:
			div_company = frappe.db.get_value("Onboarding Division", self.division, "company")
			if not div_company:
				frappe.throw(
					_("Assign a parent Company to division '{0}' before activating this series.").format(
						self.division
					)
				)
			self.company = div_company

	def format_employee_id(self, sequence: int) -> str:
		pad = int(self.sequence_padding or 4)
		max_num = (10**pad) - 1
		if sequence < 1 or sequence > max_num:
			frappe.throw(
				_("Series '{0}' sequence ({1}) exceeds {2}-digit limit (max {3}).").format(
					self.series_prefix, sequence, pad, max_num
				)
			)
		return f"{self.series_prefix}{sequence:0{pad}d}"
