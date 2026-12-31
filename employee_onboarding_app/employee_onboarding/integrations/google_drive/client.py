# Copyright (c) 2026, Adithya and contributors
# For license information, please see license.txt

from __future__ import annotations

from employee_onboarding_app.employee_onboarding.integrations.google_drive.oauth import (
	build_credentials,
	get_settings,
)


def get_storage_context() -> dict:
	s = get_settings()
	mode = s.storage_mode or "MY_DRIVE"
	return {
		"storage_mode": mode,
		"is_shared_drive": mode == "SHARED_DRIVE",
		"shared_drive_id": (s.shared_drive_id or "").strip() or None,
		"root_folder_id": (s.root_folder_id or "").strip(),
		"root_folder_name": s.root_folder_name or "Anusharan Employee Records",
		"fy_start_month": int(s.financial_year_start_month or 4),
	}


def get_drive_service():
	from googleapiclient.discovery import build

	creds = build_credentials()
	return build("drive", "v3", credentials=creds, cache_discovery=False)
