# Copyright (c) 2026, Adithya and contributors
# For license information, please see license.txt

from __future__ import annotations

from unittest.mock import MagicMock, patch

import frappe
from frappe.tests import IntegrationTestCase

from employee_onboarding_app.employee_onboarding.integrations.google_drive.folders import (
	ensure_employee_folders,
	get_financial_year,
	get_or_create_folder,
	move_file_to_archived,
)
from employee_onboarding_app.employee_onboarding.integrations.google_drive.oauth import (
	classify_drive_error,
)
from employee_onboarding_app.employee_onboarding.services.audit_service import _scrub
from employee_onboarding_app.employee_onboarding.services.cache_service import delete_pattern
from employee_onboarding_app.employee_onboarding.services.validation_service import (
	SUBFOLDER_NAMES,
	sanitize_drive_segment,
)


def _mock_drive_service():
	store: dict[tuple[str, str], dict] = {}
	seq = {"n": 0}

	svc = MagicMock()

	def _list(**kwargs):
		q = kwargs.get("q", "")
		# Extract name and parent from query string
		name = q.split("name = '")[1].split("'")[0]
		parent = q.split("and '")[1].split("' in parents")[0]
		item = store.get((parent, name))
		call = MagicMock()
		call.execute.return_value = {"files": [item] if item else []}
		return call

	def _create(**kwargs):
		body = kwargs["body"]
		parent = body["parents"][0]
		name = body["name"]
		seq["n"] += 1
		item = {"id": f"drv-{seq['n']}", "name": name, "webViewLink": f"https://drive.test/drv-{seq['n']}"}
		store[(parent, name)] = item
		call = MagicMock()
		call.execute.return_value = item
		return call

	svc.files.return_value.list.side_effect = _list
	svc.files.return_value.create.side_effect = _create
	return svc, store


class TestGoogleDriveIntegration(IntegrationTestCase):
	def setUp(self):
		super().setUp()
		frappe.set_user("Administrator")
		delete_pattern("drive_folder:*")

	def tearDown(self):
		delete_pattern("drive_folder:*")
		frappe.db.rollback()
		super().tearDown()

	def test_financial_year_boundaries(self):
		self.assertEqual(get_financial_year("2026-03-31", start_month=4), "2025-2026")
		self.assertEqual(get_financial_year("2026-04-01", start_month=4), "2026-2027")
		self.assertEqual(get_financial_year("2026-12-29", start_month=4), "2026-2027")
		self.assertEqual(get_financial_year("2026-06-15", start_month=1), "2026-2026")

	def test_sanitize_drive_segment(self):
		self.assertEqual(sanitize_drive_segment('  Rahul/Kumar:*?"<>|  '), "Rahul Kumar")
		self.assertEqual(sanitize_drive_segment("   "), "Unnamed")

	def test_get_or_create_folder_reuses_existing(self):
		svc, _store = _mock_drive_service()
		ctx = {"storage_mode": "MY_DRIVE", "is_shared_drive": False, "shared_drive_id": ""}
		first = get_or_create_folder("root-1", "2026-2027", service=svc, ctx=ctx)
		second = get_or_create_folder("root-1", "2026-2027", service=svc, ctx=ctx)
		self.assertEqual(first["id"], second["id"])
		self.assertEqual(svc.files.return_value.create.call_count, 1)

	def test_move_file_to_archived_creates_subfolder_and_moves(self):
		svc, _store = _mock_drive_service()
		ctx = {"storage_mode": "MY_DRIVE", "is_shared_drive": False, "shared_drive_id": ""}
		svc.files.return_value.update.return_value.execute.return_value = {"id": "old-file-1", "parents": ["drv-1"]}
		res = move_file_to_archived("old-file-1", "parent-personal", service=svc, ctx=ctx)
		self.assertEqual(res["file_id"], "old-file-1")
		self.assertTrue(res["archived_folder_id"].startswith("drv-"))
		svc.files.return_value.update.assert_called_once_with(
			fileId="old-file-1",
			addParents=res["archived_folder_id"],
			removeParents="parent-personal",
			fields="id, name, parents",
			supportsAllDrives=True,
		)

	def test_ensure_employee_folders_omits_blank_department(self):
		svc, _store = _mock_drive_service()
		ctx = {
			"storage_mode": "MY_DRIVE",
			"is_shared_drive": False,
			"shared_drive_id": "",
			"root_folder_id": "root-xyz",
			"root_folder_name": "Anusharan Employee Records",
			"fy_start_month": 4,
		}
		req = frappe.get_doc(
			{
				"doctype": "Employee Onboarding Request",
				"employee_name": "No Dept Tester",
				"employee_id": "10099",
				"division": "AE",
				"company": "Anusharan Enterprises",
				"branch": "AE",
				"department": "",
				"designation": "IT intern",
				"employment_type": "Full-time",
				"date_of_joining": "2026-12-29",
			}
		)
		req.flags.ignore_scope_check = True
		req.insert(ignore_permissions=True)

		with (
			patch("employee_onboarding_app.employee_onboarding.integrations.google_drive.folders.get_storage_context", return_value=ctx),
			patch("employee_onboarding_app.employee_onboarding.integrations.google_drive.folders.get_drive_service", return_value=svc),
		):
			out = ensure_employee_folders(req)

		levels = [r.folder_level for r in req.drive_folders]
		self.assertNotIn("Department", levels)
		self.assertIn("Employee", levels)
		for sub in SUBFOLDER_NAMES:
			self.assertIn(sub, out["subfolders"])
		# 1 Root + 1 FY + 1 Company + 1 Branch + 1 Employee + 6 subfolders = 11
		self.assertEqual(len(req.drive_folders), 11)

	def test_ensure_employee_folders_includes_department_when_set(self):
		svc, _store = _mock_drive_service()
		ctx = {
			"storage_mode": "SHARED_DRIVE",
			"is_shared_drive": True,
			"shared_drive_id": "sd-123",
			"root_folder_id": "root-sd",
			"root_folder_name": "Anusharan Employee Records",
			"fy_start_month": 4,
		}
		dept = frappe.get_all("Department", limit=1, pluck="name")[0]
		req = frappe.get_doc(
			{
				"doctype": "Employee Onboarding Request",
				"employee_name": "Dept Tester",
				"employee_id": "10100",
				"division": "AE",
				"company": "Anusharan Enterprises",
				"branch": "AE",
				"department": dept,
				"designation": "IT intern",
				"employment_type": "Full-time",
				"date_of_joining": "2026-12-29",
			}
		)
		req.flags.ignore_scope_check = True
		req.insert(ignore_permissions=True)

		with (
			patch("employee_onboarding_app.employee_onboarding.integrations.google_drive.folders.get_storage_context", return_value=ctx),
			patch("employee_onboarding_app.employee_onboarding.integrations.google_drive.folders.get_drive_service", return_value=svc),
		):
			ensure_employee_folders(req)

		levels = [r.folder_level for r in req.drive_folders]
		self.assertIn("Department", levels)
		self.assertEqual(len(req.drive_folders), 12)
		self.assertEqual(req.drive_storage_mode, "SHARED_DRIVE")

	def test_error_classification_and_secret_scrubbing(self):
		self.assertEqual(classify_drive_error(Exception("invalid_grant: token revoked")), "OAuth / Auth")
		self.assertEqual(classify_drive_error(Exception("403 insufficient permissions")), "Scope / Permission")
		self.assertEqual(classify_drive_error(Exception("429 quota exceeded")), "Quota / Rate Limit")
		self.assertEqual(classify_drive_error(Exception("404 not found")), "Folder Error")
		self.assertEqual(_scrub("leaked refresh_token=abc123"), "[redacted sensitive details]")
		self.assertEqual(_scrub("Bearer ya29.secret"), "[redacted sensitive details]")
