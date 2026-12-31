# Copyright (c) 2026, Adithya and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document


class OnboardingIntegrationLog(Document):
	def on_trash(self):
		frappe.throw(_("Onboarding Integration Log entries are immutable and cannot be deleted."))
