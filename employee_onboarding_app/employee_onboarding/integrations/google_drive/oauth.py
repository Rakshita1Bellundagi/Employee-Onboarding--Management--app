# Copyright (c) 2026, Adithya and contributors
# For license information, please see license.txt

from __future__ import annotations

import json
import os

import frappe
from frappe import _

DRIVE_SCOPES = ["https://www.googleapis.com/auth/drive"]


def get_settings():
	return frappe.get_single("Employee Onboarding Settings")


def is_drive_configured() -> bool:
	try:
		s = get_settings()
		if not s.drive_enabled or not (s.root_folder_id or "").strip():
			return False
		if s.auth_mode == "Service Account":
			return bool(
				(frappe.conf.get("eo_drive_service_account_path") and os.path.exists(frappe.conf.get("eo_drive_service_account_path")))
				or frappe.conf.get("eo_drive_service_account_json")
				or s.get_password("service_account_json", raise_exception=False)
			)
		return bool(
			(s.oauth_client_id or "").strip()
			and s.get_password("oauth_client_secret", raise_exception=False)
			and s.get_password("oauth_refresh_token", raise_exception=False)
		)
	except Exception:
		return False


def build_credentials():
	"""Build server-side Google credentials without exposing secrets."""
	from google.oauth2 import credentials as oauth_credentials
	from google.oauth2 import service_account

	s = get_settings()
	if not s.drive_enabled:
		frappe.throw(_("Google Drive storage is disabled in Employee Onboarding Settings."))

	if s.auth_mode == "Service Account":
		sa_path = frappe.conf.get("eo_drive_service_account_path")
		if sa_path and os.path.exists(sa_path):
			with open(sa_path, encoding="utf-8") as fh:
				info = json.load(fh)
		elif frappe.conf.get("eo_drive_service_account_json"):
			raw = frappe.conf.get("eo_drive_service_account_json")
			info = json.loads(raw) if isinstance(raw, str) else dict(raw)
		else:
			pw = s.get_password("service_account_json", raise_exception=False)
			if not pw:
				frappe.throw(_("Service Account JSON is not configured."))
			info = json.loads(pw)
		return service_account.Credentials.from_service_account_info(info, scopes=DRIVE_SCOPES)

	client_id = (s.oauth_client_id or "").strip()
	client_secret = s.get_password("oauth_client_secret", raise_exception=False)
	refresh_token = s.get_password("oauth_refresh_token", raise_exception=False)
	if not (client_id and client_secret and refresh_token):
		frappe.throw(_("Google OAuth 2.0 credentials are incomplete in Employee Onboarding Settings."))

	return oauth_credentials.Credentials(
		token=None,
		refresh_token=refresh_token,
		token_uri="https://oauth2.googleapis.com/token",
		client_id=client_id,
		client_secret=client_secret,
		scopes=DRIVE_SCOPES,
	)


def classify_drive_error(exc: Exception) -> str:
	msg = str(exc).lower()
	if any(k in msg for k in ("invalid_grant", "invalid_client", "unauthorized", "revoked", "expired")):
		return "OAuth / Auth"
	if any(k in msg for k in ("insufficient", "forbidden", "scope", "403")):
		return "Scope / Permission"
	if any(k in msg for k in ("quota", "rate", "429")):
		return "Quota / Rate Limit"
	if any(k in msg for k in ("timeout", "connection", "network")):
		return "Network / Timeout"
	if "not found" in msg or "404" in msg:
		return "Folder Error"
	return "Upload Error"
