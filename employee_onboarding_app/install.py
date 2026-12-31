# Copyright (c) 2026, Adithya and contributors
# For license information, please see license.txt

from __future__ import annotations

import json
import os

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

ROLES_TO_CREATE = ["Branch Manager", "CRE"]

# Strictly 5-digit Employee IDs across ALL 10 series:
# 1-digit prefix -> padding 4 (10001..90001)
# 2-digit prefix -> padding 3 (14001 Agadi Global, 26001 Ashra Safety)
# Prefix 4 ("NMPL and Premia") is shared continuously across BOTH NMPL and Anusharan Premia.
SERIES_SEEDS = [
	{"division_name": "AE", "division_code": "AE", "company": "Anusharan Enterprises", "prefix": "1", "padding": 4, "active": 1},
	{"division_name": "AVLLP", "division_code": "AVLLP", "company": "Anusharan Venture", "prefix": "2", "padding": 4, "active": 1},
	{"division_name": "Honda", "division_code": "HONDA", "company": "Nagshanti Enterprise Pvt Ltd", "prefix": "3", "padding": 4, "active": 1},
	{"division_name": "NMPL and Premia", "division_code": "NMPL_SHARED", "company": "Nagshanti Motors Pvt Ltd", "prefix": "4", "padding": 4, "active": 1},
	{"division_name": "NCPL", "division_code": "NCPL", "company": "Nagashanti Cars Private Limited", "prefix": "5", "padding": 4, "active": 1},
	{"division_name": "Renault", "division_code": "RENAULT", "company": "Nagshanti Enterprise Pvt Ltd", "prefix": "6", "padding": 4, "active": 1},
	{"division_name": "NALLP", "division_code": "NALLP", "company": "Nagashanti Autocars LLP", "prefix": "8", "padding": 4, "active": 1},
	{"division_name": "Goa", "division_code": "GOA", "company": "Anusharan Motors", "prefix": "9", "padding": 4, "active": 1},
	{"division_name": "Agadi Global", "division_code": "AGADI", "company": "Agadi Global Pvt Ltd", "prefix": "14", "padding": 3, "active": 1},
	{"division_name": "Ashra Safety", "division_code": "ASHRA", "company": "Ashra Safety India Pvt Ltd", "prefix": "26", "padding": 3, "active": 1},
]

# Additional divisions sharing an existing Employee ID Allocation Series
SHARED_DIVISION_SEEDS = [
	{"division_name": "NMPL", "division_code": "NMPL", "company": "Nagshanti Motors Pvt Ltd", "id_series": "NMPL and Premia", "active": 1},
	{"division_name": "Anusharan Premia", "division_code": "PREMIA", "company": "Anusharan Premia (Karnataka)", "id_series": "NMPL and Premia", "active": 1},
]

EXCEL_COMPANIES = [
	{"company_name": "Nagshanti Enterprise Pvt Ltd", "abbr": "NEPL"},
	{"company_name": "Nagshanti Motors Pvt Ltd", "abbr": "NMPL"},
	{"company_name": "Anusharan Premia (Karnataka)", "abbr": "PREMIA"},
	{"company_name": "Anusharan Motors", "abbr": "AM"},
	{"company_name": "Agadi Global Pvt Ltd", "abbr": "AGADI"},
	{"company_name": "Ashra Safety India Pvt Ltd", "abbr": "ASHRA"},
]

EXCEL_BRANCHES = [
	# NEPL - Renault (60001)
	"RENAULT SHOWROOM, BELAGAVI",
	"RENAULT SHOWROOM, HUBLI",
	"RENAULT SHOWROOM, SIRSI",
	"RENAULT SHOWROOM, HAVERI",
	"RENAULT SHOWROOM, GADAG",
	"RENAULT WORKSHOP, BELAGAVI",
	"RENAULT WORKSHOP, HUBLI",
	# NEPL - Honda (30001)
	"HONDA SHOWROOM, HUBLI",
	"HONDA WORKSHOP, HUBLI",
	"HONDA INDIPUMP, HUBLI",
	# NALLP - KIA (80001)
	"NALLP KIA SHOWROOM, HUBLI KIA 402",
	"NALLP KIA SHOWROOM, HAVERI KIA",
	"NALLP KIA SHOWROOM, HUBLI KIA 103(GOKUL ROAD)",
	"NALLP KIA SHOWROOM, HUBLI KIA 502(KUSUGAL ROAD)",
	"NALLP KIA WORKSHOP, SIRSI KIA 402",
	"NALLP KIA SHOWROOM, SIRSI KIA 402",
	"NALLP KIA WORKSHOP, HUBLI",
	# NCPL - Hyundai (50001)
	"NCPL HYUNDAI SHOWROOM, BELAGAVI",
	"NCPL HYUNDAI WORKSHOP, BELAGAVI",
	"NCPL HYUNDAI SHOWROOM, CHIKKODI",
	"NCPL HYUNDAI WORKSHOP, CHIKKODI",
	"NCPL HYUNDAI WORKSHOP, ATHANI",
	"NCPL HYUNDAI SHOWROOM, ATHANI",
	"NCPL HYUNDAI WORKSHOP, GOKAK",
	"NCPL HYUNDAI SHOWROOM, GOKAK",
	"NCPL HYUNDAI SHOWROOM/WORKSHOP, BAILHONGAL",
	"NCPL HYUNDAI SHOWROOM/WORKSHOP, SAVADATTI",
	"NCPL HYUNDAI SHOWROOM/WORKSHOP, RAMADURG",
	# NMPL (shared 40001)
	"NMPL UNIT 1 SHOWROOM, BELAGAVI",
	"NMPL UNIT 1 WORKSHOP, BELAGAVI",
	"NMPL UNIT 2 SHOWROOM, BELAGAVI",
	"NMPL UNIT 2 WORKSHOP, BELAGAVI",
	# Anusharan Premia (shared 40001)
	"PREMIA SHOWROOM",
	"PREMIA WORKSHOP",
	# AM Goa (90001)
	"AM SHOWROOM, GOA",
	"AM WORKSHOP, GOA",
]

EMPLOYEE_CUSTOM_FIELDS = {
	"Employee": [
		{"fieldname": "custom_onboarding_section", "label": "Onboarding & Statutory Details", "fieldtype": "Section Break", "insert_after": "pan_number", "collapsible": 1},
		{"fieldname": "custom_division", "label": "Division", "fieldtype": "Link", "options": "Onboarding Division", "insert_after": "custom_onboarding_section"},
		{"fieldname": "custom_father_name", "label": "Father's Name", "fieldtype": "Data", "insert_after": "custom_division"},
		{"fieldname": "custom_mother_name", "label": "Mother's Name", "fieldtype": "Data", "insert_after": "custom_father_name"},
		{"fieldname": "custom_spouse_name", "label": "Spouse's Name", "fieldtype": "Data", "insert_after": "custom_mother_name"},
		{"fieldname": "custom_pin_code", "label": "PIN Code", "fieldtype": "Data", "insert_after": "custom_spouse_name"},
		{"fieldname": "custom_pf_applicable", "label": "PF Applicable", "fieldtype": "Check", "insert_after": "custom_pin_code"},
		{"fieldname": "custom_esic_applicable", "label": "ESIC Applicable", "fieldtype": "Check", "insert_after": "custom_pf_applicable"},
		{"fieldname": "custom_onboarding_cb", "fieldtype": "Column Break", "insert_after": "custom_esic_applicable"},
		{"fieldname": "custom_aadhaar_number", "label": "Aadhaar Number", "fieldtype": "Data", "insert_after": "custom_onboarding_cb", "permlevel": 1},
		{"fieldname": "custom_uan_number", "label": "UAN Number", "fieldtype": "Data", "insert_after": "custom_aadhaar_number"},
		{"fieldname": "custom_esic_number", "label": "ESIC Number", "fieldtype": "Data", "insert_after": "custom_uan_number"},
		{"fieldname": "custom_onboarding_request", "label": "Onboarding Request", "fieldtype": "Link", "options": "Employee Onboarding Request", "insert_after": "custom_esic_number", "read_only": 1},
		{"fieldname": "custom_drive_folder_id", "label": "Google Drive Folder ID", "fieldtype": "Data", "insert_after": "custom_onboarding_request", "read_only": 1},
		{"fieldname": "custom_drive_folder_url", "label": "Google Drive Folder URL", "fieldtype": "Data", "insert_after": "custom_drive_folder_id", "read_only": 1},
	]
}

def after_install():
	ensure_setup()


def after_migrate():
	ensure_setup()


def ensure_setup():
	for r in ROLES_TO_CREATE:
		if not frappe.db.exists("Role", r):
			role = frappe.get_doc({"doctype": "Role", "role_name": r, "desk_access": 1})
			role.flags.ignore_permissions = True
			role.insert(ignore_permissions=True)

	if frappe.db.exists("DocType", "Onboarding Division") and frappe.db.exists("DocType", "Employee Onboarding Request"):
		create_custom_fields(EMPLOYEE_CUSTOM_FIELDS, update=True)

	if frappe.db.exists("DocType", "Company"):
		for c in EXCEL_COMPANIES:
			if not frappe.db.exists("Company", c["company_name"]):
				comp = frappe.get_doc({
					"doctype": "Company",
					"company_name": c["company_name"],
					"abbr": c["abbr"],
					"country": "India",
					"default_currency": "INR",
				})
				comp.flags.ignore_permissions = True
				comp.insert(ignore_permissions=True)

	if frappe.db.exists("DocType", "Branch"):
		for bname in EXCEL_BRANCHES:
			if not frappe.db.exists("Branch", bname):
				br = frappe.get_doc({"doctype": "Branch", "branch": bname})
				br.flags.ignore_permissions = True
				br.insert(ignore_permissions=True)

	if frappe.db.exists("DocType", "Onboarding Division") and frappe.db.exists("DocType", "Employee ID Allocation Series"):
		for seed in SERIES_SEEDS:
			company = seed["company"] if (seed["company"] and frappe.db.exists("Company", seed["company"])) else None
			active = seed["active"] if company else 0
			div_active = 0 if seed["division_name"] == "NMPL and Premia" else active
			if not frappe.db.exists("Onboarding Division", seed["division_name"]):
				div = frappe.get_doc({"doctype": "Onboarding Division", "division_name": seed["division_name"], "division_code": seed["division_code"], "company": company, "active": div_active})
				div.flags.ignore_permissions = True
				div.insert(ignore_permissions=True)
			else:
				updates = {}
				cur_div = frappe.db.get_value("Onboarding Division", seed["division_name"], ["company", "active"], as_dict=True)
				if not cur_div.company and company:
					updates["company"] = company
				if seed["division_name"] == "NMPL and Premia":
					if cur_div.active:
						updates["active"] = 0
				elif not cur_div.active and div_active and company:
					updates["active"] = 1
				if updates:
					frappe.db.set_value("Onboarding Division", seed["division_name"], updates, update_modified=False)

			if not frappe.db.exists("Employee ID Allocation Series", seed["division_name"]):
				ser = frappe.get_doc({"doctype": "Employee ID Allocation Series", "division": seed["division_name"], "company": company, "series_prefix": seed["prefix"], "sequence_padding": seed["padding"], "next_employee_number": 1, "active": active})
				ser.flags.ignore_permissions = True
				ser.insert(ignore_permissions=True)
			else:
				cur_ser = frappe.db.get_value("Employee ID Allocation Series", seed["division_name"], ["company", "active", "sequence_padding"], as_dict=True)
				ser_updates = {}
				if not cur_ser.company and company:
					ser_updates["company"] = company
				if not cur_ser.active and active and company:
					ser_updates["active"] = 1
				if int(cur_ser.sequence_padding or 0) != seed["padding"] and not frappe.db.count("Employee ID Allocation Log", {"division": seed["division_name"]}):
					ser_updates["sequence_padding"] = seed["padding"]
				if ser_updates:
					frappe.db.set_value("Employee ID Allocation Series", seed["division_name"], ser_updates, update_modified=False)

		for sdiv in SHARED_DIVISION_SEEDS:
			company = sdiv["company"] if frappe.db.exists("Company", sdiv["company"]) else None
			if not frappe.db.exists("Onboarding Division", sdiv["division_name"]):
				d = frappe.get_doc({
					"doctype": "Onboarding Division",
					"division_name": sdiv["division_name"],
					"division_code": sdiv["division_code"],
					"company": company,
					"id_series": sdiv["id_series"],
					"active": 1 if company else 0,
				})
				d.flags.ignore_permissions = True
				d.insert(ignore_permissions=True)
			else:
				frappe.db.set_value(
					"Onboarding Division",
					sdiv["division_name"],
					{"company": company, "id_series": sdiv["id_series"], "active": 1 if company else 0},
					update_modified=False,
				)

	if frappe.db.exists("DocType", "Employee Onboarding Settings"):
		s = frappe.get_single("Employee Onboarding Settings")
		changed = False
		if not s.root_folder_name:
			s.root_folder_name = "Anusharan Employee Records"
			changed = True
		if not s.storage_mode:
			s.storage_mode = "MY_DRIVE"
			changed = True
		if not s.financial_year_start_month:
			s.financial_year_start_month = 4
			changed = True
		if not s.max_file_size_mb:
			s.max_file_size_mb = 10
			changed = True
		if not s.allowed_extensions:
			s.allowed_extensions = "pdf,jpg,jpeg,png"
			changed = True
		if s.experience_doc_threshold_years in (None, "") or float(s.experience_doc_threshold_years or 0) == 0.0:
			s.experience_doc_threshold_years = 1.0
			changed = True
		if not s.declaration_version:
			s.declaration_version = "v1.0-DRAFT"
			changed = True
		if not s.get("intro_video_youtube_url"):
			s.intro_video_youtube_url = "https://youtu.be/meTpzQStuYI?si=tCuuePlM8uRvfZm0"
			changed = True

		# Optional: restore OAuth credentials from a private JSON file configured via site_config.json
		oauth_preserve_path = frappe.conf.get("eo_oauth_preserve_path")
		if not s.oauth_client_id and oauth_preserve_path and os.path.exists(oauth_preserve_path):
			try:
				with open(oauth_preserve_path, encoding="utf-8") as fh:
					saved = json.load(fh)
				if saved.get("oauth_client_id") and saved.get("root_folder_id"):
					s.drive_enabled = 1
					s.storage_mode = "MY_DRIVE"
					s.auth_mode = "OAuth 2.0"
					s.root_folder_id = saved["root_folder_id"]
					s.root_folder_name = saved.get("root_folder_name") or "Anusharan Employee Records"
					s.oauth_client_id = saved["oauth_client_id"]
					if saved.get("oauth_client_secret"):
						s.oauth_client_secret = saved["oauth_client_secret"]
					if saved.get("oauth_refresh_token"):
						s.oauth_refresh_token = saved["oauth_refresh_token"]
					changed = True
			except Exception:
				frappe.log_error(frappe.get_traceback(), "OAuth Credential Restore Failed")

		if changed:
			s.flags.ignore_permissions = True
			s.save()

	frappe.db.commit()
