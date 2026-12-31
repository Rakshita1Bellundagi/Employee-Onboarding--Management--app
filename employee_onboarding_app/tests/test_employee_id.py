# Copyright (c) 2026, Adithya and contributors
# For license information, please see license.txt

from __future__ import annotations

from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase

from employee_onboarding_app.employee_onboarding.api.employee_id import (
	allocate_employee_id,
	list_id_series,
)
from employee_onboarding_app.employee_onboarding.workflows.onboarding import (
	STATUS_ID_ALLOCATED,
	STATUS_ID_PENDING,
)


def _make_draft(division: str = "AE", company: str = "Anusharan Enterprises", branch: str = "AE"):
	doc = frappe.get_doc(
		{
			"doctype": "Employee Onboarding Request",
			"employee_name": "Test ID Candidate",
			"division": division,
			"company": company,
			"branch": branch,
			"designation": "IT intern",
			"employment_type": "Full-time",
			"date_of_joining": "2026-12-29",
			"status": STATUS_ID_PENDING,
		}
	)
	doc.flags.ignore_scope_check = True
	doc.insert(ignore_permissions=True)
	return doc


class TestEmployeeIDAllocation(IntegrationTestCase):
	def setUp(self):
		super().setUp()
		frappe.set_user("Administrator")

	def tearDown(self):
		frappe.set_user("Administrator")
		frappe.db.rollback()
		super().tearDown()

	def test_all_ten_series_are_five_digits(self):
		rows = {r["division"]: r for r in list_id_series()}
		self.assertEqual(len(rows), 10)
		for div, row in rows.items():
			expected_pad = 3 if len(str(row["series_prefix"])) == 2 else 4
			self.assertEqual(int(row["sequence_padding"]), expected_pad, f"{div} padding mismatch")
			self.assertEqual(len(row["next_employee_id"]), 5, f"{div} next_employee_id should be 5 digits")

		agadi = frappe.get_doc("Employee ID Allocation Series", "Agadi Global")
		ashra = frappe.get_doc("Employee ID Allocation Series", "Ashra Safety")
		ae = frappe.get_doc("Employee ID Allocation Series", "AE")
		self.assertEqual(ae.format_employee_id(1), "10001")
		self.assertEqual(agadi.format_employee_id(1), "14001")
		self.assertEqual(ashra.format_employee_id(1), "26001")

	@patch("employee_onboarding_app.employee_onboarding.api.employee_id.is_drive_configured", return_value=False)
	def test_allocation_is_sequential_and_idempotent(self, _mock_drive):
		r1 = _make_draft()
		r2 = _make_draft()
		res1 = allocate_employee_id(r1.name)
		res1_retry = allocate_employee_id(r1.name)
		res2 = allocate_employee_id(r2.name)

		self.assertFalse(res1["already_allocated"])
		self.assertTrue(res1_retry["already_allocated"])
		self.assertEqual(res1["employee_id"], res1_retry["employee_id"])
		self.assertNotEqual(res1["employee_id"], res2["employee_id"])
		self.assertEqual(int(res2["employee_id"]), int(res1["employee_id"]) + 1)
		self.assertEqual(res1["status"], STATUS_ID_ALLOCATED)

		self.assertTrue(
			frappe.db.exists("Employee ID Allocation Log", {"employee_id": res1["employee_id"]})
		)

	@patch("employee_onboarding_app.employee_onboarding.api.employee_id.is_drive_configured", return_value=False)
	def test_collision_with_existing_employee_is_skipped(self, _mock_drive):
		series = frappe.get_doc("Employee ID Allocation Series", "AE")
		start_seq = int(series.next_employee_number or 1)
		colliding_id = series.format_employee_id(start_seq)

		# Simulate an existing Employee Onboarding Request already holding colliding_id
		blocker = _make_draft()
		blocker.db_set("employee_id", colliding_id, update_modified=False)

		target = _make_draft()
		res = allocate_employee_id(target.name)
		self.assertNotEqual(res["employee_id"], colliding_id)
		self.assertEqual(res["employee_id"], series.format_employee_id(start_seq + 1))

	@patch("employee_onboarding_app.employee_onboarding.api.employee_id.is_drive_configured", return_value=False)
	def test_high_water_mark_allocates_after_highest_existing_db_id(self, _mock_drive):
		# Simulate DB already having ID 12047 for prefix '1' (AE)
		existing = _make_draft()
		existing.db_set("employee_id", "12047", update_modified=False)

		r1 = _make_draft()
		r2 = _make_draft()
		r3 = _make_draft()
		self.assertEqual(allocate_employee_id(r1.name)["employee_id"], "12048")
		self.assertEqual(allocate_employee_id(r2.name)["employee_id"], "12049")
		self.assertEqual(allocate_employee_id(r3.name)["employee_id"], "12050")

		ae_row = next(r for r in list_id_series() if r["division"] == "AE")
		self.assertEqual(ae_row["next_employee_id"], "12051")

	@patch("employee_onboarding_app.employee_onboarding.api.employee_id.is_drive_configured", return_value=False)
	def test_shared_nmpl_and_premia_continuous_sequence(self, _mock_drive):
		r_nmpl = _make_draft(
			division="NMPL",
			company="Nagshanti Motors Pvt Ltd",
			branch="NMPL UNIT 1 SHOWROOM, BELAGAVI",
		)
		r_premia = _make_draft(
			division="Anusharan Premia",
			company="Anusharan Premia (Karnataka)",
			branch="PREMIA SHOWROOM",
		)
		id1 = allocate_employee_id(r_nmpl.name)["employee_id"]
		id2 = allocate_employee_id(r_premia.name)["employee_id"]
		self.assertEqual(int(id2), int(id1) + 1)
		self.assertTrue(id1.startswith("4") and id2.startswith("4"))

		# Simulate existing NMPL employee 40093 -> next Premia employee must get 40094
		r_existing = _make_draft(
			division="NMPL",
			company="Nagshanti Motors Pvt Ltd",
			branch="NMPL UNIT 2 WORKSHOP, BELAGAVI",
		)
		r_existing.db_set("employee_id", "40093", update_modified=False)
		r_premia_ws = _make_draft(
			division="Anusharan Premia",
			company="Anusharan Premia (Karnataka)",
			branch="PREMIA WORKSHOP",
		)
		self.assertEqual(allocate_employee_id(r_premia_ws.name)["employee_id"], "40094")

	@patch("employee_onboarding_app.employee_onboarding.api.employee_id.is_drive_configured", return_value=False)
	def test_inactive_series_blocks_allocation(self, _mock_drive):
		frappe.db.set_value("Employee ID Allocation Series", "Honda", "active", 0, update_modified=False)
		req = _make_draft(division="Honda", company="Nagshanti Enterprise Pvt Ltd", branch="HONDA SHOWROOM, HUBLI")
		with self.assertRaises(frappe.ValidationError):
			allocate_employee_id(req.name)

	def test_cre_cannot_allocate_employee_id(self):
		req = _make_draft()
		if frappe.db.exists("User", "cre.ae@anusharan.local"):
			frappe.set_user("cre.ae@anusharan.local")
			with self.assertRaises(frappe.PermissionError):
				allocate_employee_id(req.name)
