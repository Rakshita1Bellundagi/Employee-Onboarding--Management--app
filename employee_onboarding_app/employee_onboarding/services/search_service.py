# Copyright (c) 2026, Adithya and contributors
# For license information, please see license.txt

from __future__ import annotations

from employee_onboarding_app.employee_onboarding.services.permission_service import (
	get_permission_flags,
	has_any_access,
)


def awesomebar_results(search_text: str) -> list[dict]:
	if not has_any_access():
		return []
	q = (search_text or "").strip().lower()
	if not q:
		return []
	perms = get_permission_flags()
	items = [
		("Employee Onboarding Dashboard", "KPIs and pending queues", "/desk/eo-dashboard", True, 90),
		("New Onboarding", "Start a new onboarding request", "/desk/eo-request-form", perms["can_create"], 85),
		("All Onboarding Requests", "Search and filter requests", "/desk/eo-requests", True, 80),
		("Employee ID Allocation", "Manage ID series and allocation logs", "/desk/eo-id-allocation", perms["can_allocate_id"], 78),
		("HR Verification", "Single-screen review and approval queue", "/desk/eo-requests?view=hr", perms["is_hr"], 76),
		("Onboarding Reports", "6 PRD operational & audit reports", "/desk/eo-reports", perms["can_view_reports"], 72),
		("Onboarding Settings", "Drive OAuth/Shared Drive, FY, declarations", "/desk/eo-settings", perms["can_manage_settings"], 68),
	]
	return [
		{"label": lbl, "description": desc, "route": route, "index": idx}
		for lbl, desc, route, allowed, idx in items
		if allowed and (q in lbl.lower() or q in desc.lower() or "onboard" in q)
	]
