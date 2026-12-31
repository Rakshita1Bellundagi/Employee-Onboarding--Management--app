# Copyright (c) 2026, Adithya and contributors
# For license information, please see license.txt

from __future__ import annotations

import io

from googleapiclient.http import MediaIoBaseDownload

from employee_onboarding_app.employee_onboarding.integrations.google_drive.client import get_drive_service
from employee_onboarding_app.employee_onboarding.services.cache_service import (
	TTL_DRIVE_META,
	drive_meta_key,
	get_json,
	set_json,
)


def fetch_file_metadata(file_id: str, force_refresh: bool = False) -> dict:
	ckey = drive_meta_key(file_id)
	if not force_refresh:
		cached = get_json(ckey)
		if cached is not None:
			return cached

	service = get_drive_service()
	meta = (
		service.files()
		.get(
			fileId=file_id,
			fields="id, name, mimeType, size, modifiedTime, trashed",
			supportsAllDrives=True,
		)
		.execute()
	)
	set_json(ckey, meta, TTL_DRIVE_META)
	return meta


def download_file_bytes(file_id: str) -> tuple[bytes, dict]:
	service = get_drive_service()
	meta = (
		service.files()
		.get(
			fileId=file_id,
			fields="id, name, mimeType, size, trashed",
			supportsAllDrives=True,
		)
		.execute()
	)
	req = service.files().get_media(fileId=file_id, supportsAllDrives=True)
	buf = io.BytesIO()
	try:
		dl = MediaIoBaseDownload(buf, req)
		done = False
		while not done:
			_, done = dl.next_chunk()
		return buf.getvalue(), meta
	finally:
		buf.close()
