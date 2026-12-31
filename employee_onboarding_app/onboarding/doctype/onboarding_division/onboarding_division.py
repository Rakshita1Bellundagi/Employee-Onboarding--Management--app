# Copyright (c) 2026, Adithya and contributors
# For license information, please see license.txt

from __future__ import annotations

import frappe
from frappe import _
from frappe.model.document import Document


class OnboardingDivision(Document):
	def validate(self):
		self.division_code = (self.division_code or "").strip().upper()
		if self.active and not self.company:
			frappe.throw(
				_("Please assign a parent Company before activating division '{0}'.").format(
					self.division_name
				)
			)
