# Copyright (c) 2026, Adithya and contributors
# For license information, please see license.txt

from __future__ import annotations

import frappe
from frappe import _

BRANCH_ROLES = {"Branch Manager", "CRE"}
HR_USER_ROLES = {"HR User"}
HR_MANAGER_ROLES = {"HR Manager"}
ADMIN_ROLES = {"System Manager"}
ALL_ONBOARDING_ROLES = BRANCH_ROLES | HR_USER_ROLES | HR_MANAGER_ROLES | ADMIN_ROLES
HR_ROLES = HR_USER_ROLES | HR_MANAGER_ROLES | ADMIN_ROLES


def _user_roles(user: str | None = None) -> set[str]:
	user = user or frappe.session.user
	if user == "Administrator":
		return set(ALL_ONBOARDING_ROLES)
	return set(frappe.get_roles(user))


def is_admin(user: str | None = None) -> bool:
	user = user or frappe.session.user
	return user == "Administrator" or bool(ADMIN_ROLES & _user_roles(user))


def is_hr_manager(user: str | None = None) -> bool:
	user = user or frappe.session.user
	return user == "Administrator" or bool((HR_MANAGER_ROLES | ADMIN_ROLES) & _user_roles(user))


def is_hr(user: str | None = None) -> bool:
	user = user or frappe.session.user
	return user == "Administrator" or bool(HR_ROLES & _user_roles(user))


def is_branch_only(user: str | None = None) -> bool:
	user = user or frappe.session.user
	roles = _user_roles(user)
	return bool(BRANCH_ROLES & roles) and not bool(HR_ROLES & roles) and user != "Administrator"


def has_any_access(user: str | None = None) -> bool:
	user = user or frappe.session.user
	return user == "Administrator" or bool(ALL_ONBOARDING_ROLES & _user_roles(user))


def get_permission_flags(user: str | None = None) -> dict[str, bool]:
	user = user or frappe.session.user
	roles = _user_roles(user)
	adm = user == "Administrator" or bool(ADMIN_ROLES & roles)
	hr_mgr = adm or bool(HR_MANAGER_ROLES & roles)
	hr_usr = hr_mgr or bool(HR_USER_ROLES & roles)
	branch = bool(BRANCH_ROLES & roles)

	return {
		"can_create": branch or hr_mgr or adm,
		"can_edit_draft": branch or hr_mgr or adm,
		"can_edit_any": hr_mgr or adm,
		"can_delete": hr_mgr or adm,
		"can_upload": branch or hr_mgr or adm,
		"can_submit": branch or hr_mgr or adm,
		"can_allocate_id": hr_mgr,
		"can_verify": hr_usr,
		"can_return": hr_usr,
		"can_approve": hr_mgr,
		"can_reject": hr_mgr,
		"can_reveal_sensitive": hr_mgr,
		"can_view_reports": hr_usr,
		"can_view_logs": hr_usr,
		"can_view_integration_logs": adm or hr_mgr,
		"can_manage_settings": adm,
		"is_hr": hr_usr,
		"is_hr_manager": hr_mgr,
		"is_branch_only": is_branch_only(user),
	}


def require_flag(flag: str, message: str | None = None, user: str | None = None) -> None:
	if not get_permission_flags(user).get(flag):
		frappe.throw(
			message or _("You do not have permission to perform this action ({0}).").format(flag),
			frappe.PermissionError,
		)


def get_user_scope(user: str | None = None) -> dict[str, list[str] | None]:
	"""Read Company & Branch User Permissions (native Frappe access control)."""
	user = user or frappe.session.user
	if user == "Administrator" or is_admin(user):
		return {"companies": None, "branches": None}

	perms = frappe.get_all(
		"User Permission",
		filters={"user": user, "allow": ["in", ["Company", "Branch"]]},
		fields=["allow", "for_value"],
	)
	companies = sorted({p.for_value for p in perms if p.allow == "Company" and p.for_value})
	branches = sorted({p.for_value for p in perms if p.allow == "Branch" and p.for_value})
	return {"companies": companies or None, "branches": branches or None}


def assert_company_branch_access(
	company: str | None = None,
	branch: str | None = None,
	user: str | None = None,
) -> None:
	user = user or frappe.session.user
	if is_admin(user):
		return
	scope = get_user_scope(user)
	if scope["companies"] and company and company not in scope["companies"]:
		frappe.throw(_("You do not have access to company {0}.").format(company), frappe.PermissionError)
	if scope["branches"] and branch and branch not in scope["branches"]:
		frappe.throw(_("You do not have access to branch {0}.").format(branch), frappe.PermissionError)


def get_request_permission_query_conditions(user: str | None = None) -> str:
	user = user or frappe.session.user
	if not has_any_access(user):
		return "1=0"
	if is_admin(user):
		return ""
	scope = get_user_scope(user)
	conds: list[str] = []
	if scope["companies"]:
		vals = ", ".join(frappe.db.escape(c) for c in scope["companies"])
		conds.append(f"`tabEmployee Onboarding Request`.`company` in ({vals})")
	if scope["branches"]:
		vals = ", ".join(frappe.db.escape(b) for b in scope["branches"])
		conds.append(f"`tabEmployee Onboarding Request`.`branch` in ({vals})")
	elif is_branch_only(user):
		conds.append(f"`tabEmployee Onboarding Request`.`owner` = {frappe.db.escape(user)}")
	return " and ".join(conds)


def has_request_permission(doc, ptype: str = "read", user: str | None = None) -> bool:
	user = user or frappe.session.user
	if not has_any_access(user):
		return False
	if is_admin(user):
		return True
	if isinstance(doc, str):
		if ptype == "create":
			return get_permission_flags(user)["can_create"]
		doc = frappe.get_doc("Employee Onboarding Request", doc)

	if ptype == "delete":
		if not is_hr_manager(user):
			return False
		if doc.status == "Employee Created":
			return False

	scope = get_user_scope(user)
	if scope["companies"] and doc.company and doc.company not in scope["companies"]:
		return False
	if scope["branches"] and doc.branch and doc.branch not in scope["branches"]:
		return False

	if is_branch_only(user):
		if not scope["branches"] and doc.owner != user:
			return False
		if ptype == "write" and doc.status not in {
			"Employee ID Pending",
			"Employee ID Allocated",
			"Draft – Details Pending",
			"Clarification Required",
		}:
			return False
	return True


def assert_can_access_request(request_doc, ptype: str = "read", user: str | None = None) -> None:
	if not has_request_permission(request_doc, ptype=ptype, user=user):
		frappe.throw(
			_("You do not have permission to access onboarding request {0}.").format(request_doc.name),
			frappe.PermissionError,
		)


def get_hr_log_query_conditions(user: str | None = None) -> str:
	return "" if is_hr(user) else "1=0"


def has_hr_log_permission(doc, ptype: str = "read", user: str | None = None) -> bool:
	if ptype in {"write", "delete"}:
		return False
	return is_hr(user)


def get_integration_log_query_conditions(user: str | None = None) -> str:
	return "" if is_hr_manager(user) else "1=0"


def has_integration_log_permission(doc, ptype: str = "read", user: str | None = None) -> bool:
	if ptype == "delete":
		return False
	if ptype == "write":
		return is_admin(user)
	return is_hr_manager(user)


# --- PII Masking Helpers ---

def mask_pan(val: str | None) -> str:
	s = (val or "").strip().upper()
	if not s:
		return ""
	return "*" * len(s) if len(s) <= 5 else f"{s[:2]}{'*' * (len(s) - 4)}{s[-2:]}"


def mask_aadhaar(val: str | None) -> str:
	d = "".join(ch for ch in (val or "") if ch.isdigit())
	if not d:
		return ""
	return "X" * len(d) if len(d) <= 4 else f"XXXX-XXXX-{d[-4:]}"


def mask_bank_account(val: str | None) -> str:
	s = "".join(ch for ch in (val or "") if ch.isalnum())
	if not s:
		return ""
	return "X" * len(s) if len(s) <= 4 else f"{'X' * (len(s) - 4)}{s[-4:]}"
