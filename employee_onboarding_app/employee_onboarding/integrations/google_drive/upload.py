# Copyright (c) 2026, Adithya and contributors
# For license information, please see license.txt

from __future__ import annotations

import io
import os

from googleapiclient.http import MediaIoBaseUpload

from employee_onboarding_app.employee_onboarding.integrations.google_drive.client import get_drive_service
from employee_onboarding_app.employee_onboarding.integrations.google_drive.folders import ensure_employee_folders
from employee_onboarding_app.employee_onboarding.services.validation_service import (
	DOCUMENT_SUBFOLDER_MAP,
	sanitize_drive_segment,
)


def upload_bytes_to_drive(
	request_doc,
	document_type: str,
	original_filename: str,
	mime_type: str,
	content_bytes: bytes,
	version: int = 1,
) -> dict:
	"""Stream bytes directly to destination Drive subfolder (zero local Frappe File storage)."""
	folder_info = ensure_employee_folders(request_doc)
	subfolder = DOCUMENT_SUBFOLDER_MAP.get(document_type, "Other Documents")
	target_folder_id = folder_info["subfolders"][subfolder]

	ext = os.path.splitext(original_filename or "")[1].lower()
	stored_name = (
		f"{sanitize_drive_segment(request_doc.employee_id)}_{sanitize_drive_segment(document_type)}_v{version}{ext}"
	)

	service = get_drive_service()
	buf = io.BytesIO(content_bytes)
	try:
		media = MediaIoBaseUpload(buf, mimetype=mime_type, resumable=len(content_bytes) > 2 * 1024 * 1024)
		created = (
			service.files()
			.create(
				body={"name": stored_name, "parents": [target_folder_id]},
				media_body=media,
				fields="id, name, mimeType, size, parents, createdTime",
				supportsAllDrives=True,
			)
			.execute()
		)
	finally:
		buf.close()

	return {
		"file_id": created["id"],
		"folder_id": target_folder_id,
		"subfolder": subfolder,
		"stored_file_name": created.get("name") or stored_name,
		"mime_type": created.get("mimeType") or mime_type,
		"file_size": int(created.get("size") or len(content_bytes)),
		"created_time": created.get("createdTime"),
	}
