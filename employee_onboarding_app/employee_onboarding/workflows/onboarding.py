# Copyright (c) 2026, Adithya and contributors
# For license information, please see license.txt

from __future__ import annotations

import frappe
from frappe import _

STATUS_ID_PENDING = "Employee ID Pending"
STATUS_ID_ALLOCATED = "Employee ID Allocated"
STATUS_DRAFT = "Draft – Details Pending"
STATUS_SUBMITTED = "Submitted for HR Verification"
STATUS_IN_VERIFICATION = "HR Verification in Progress"
STATUS_CLARIFICATION = "Clarification Required"
STATUS_VERIFIED = "Verified – Ready for Approval"
STATUS_CREATED = "Employee Created"
STATUS_REJECTED = "Rejected"

BRANCH_EDITABLE_STATUSES = {
	STATUS_ID_PENDING,
	STATUS_ID_ALLOCATED,
	STATUS_DRAFT,
	STATUS_CLARIFICATION,
}
UPLOADABLE_STATUSES = {
	STATUS_ID_ALLOCATED,
	STATUS_DRAFT,
	STATUS_CLARIFICATION,
}
TERMINAL_STATUSES = {STATUS_CREATED, STATUS_REJECTED}

ALLOWED_TRANSITIONS = {
	STATUS_ID_PENDING: {STATUS_ID_ALLOCATED, STATUS_REJECTED},
	STATUS_ID_ALLOCATED: {STATUS_DRAFT, STATUS_SUBMITTED, STATUS_REJECTED},
	STATUS_DRAFT: {STATUS_SUBMITTED, STATUS_REJECTED},
	STATUS_SUBMITTED: {STATUS_IN_VERIFICATION, STATUS_CLARIFICATION, STATUS_REJECTED},
	STATUS_IN_VERIFICATION: {STATUS_VERIFIED, STATUS_CLARIFICATION, STATUS_REJECTED},
	STATUS_CLARIFICATION: {STATUS_SUBMITTED, STATUS_DRAFT, STATUS_REJECTED},
	STATUS_VERIFIED: {STATUS_CREATED, STATUS_CLARIFICATION, STATUS_REJECTED},
	STATUS_CREATED: set(),
	STATUS_REJECTED: set(),
}


def assert_transition(current_status: str, target_status: str) -> None:
	if target_status not in ALLOWED_TRANSITIONS.get(current_status, set()):
		frappe.throw(
			_("Invalid workflow transition from '{0}' to '{1}'.").format(current_status, target_status)
		)
