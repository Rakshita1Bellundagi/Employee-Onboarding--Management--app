# Copyright (c) 2026, Adithya and contributors
# For license information, please see license.txt

from __future__ import annotations

import json
import os
import re
from datetime import date

import frappe
from frappe import _
from frappe.utils import getdate, today, validate_email_address

PAN_RE = re.compile(r"^[A-Z]{5}[0-9]{4}[A-Z]$")
IFSC_RE = re.compile(r"^[A-Z]{4}0[A-Z0-9]{6}$")
AADHAAR_RE = re.compile(r"^[2-9][0-9]{11}$")
PIN_RE = re.compile(r"^[1-9][0-9]{5}$")
MOBILE_RE = re.compile(r"^[6-9][0-9]{9}$")
UAN_RE = re.compile(r"^[0-9]{12}$")
ESIC_RE = re.compile(r"^[0-9]{17}$")
BANK_ACC_RE = re.compile(r"^[0-9]{9,18}$")

# Sample / placeholder PANs that must never be accepted as real employee IDs
BLOCKED_SAMPLE_PANS = {"ABCDE1234F", "AAAAA1111A", "AAAAA0000A", "XXXXX1234X", "ABCPE1234F"}

# Verhoeff checksum tables used by UIDAI for real 12-digit Aadhaar numbers
_VERHOEFF_D = (
	(0, 1, 2, 3, 4, 5, 6, 7, 8, 9),
	(1, 2, 3, 4, 0, 6, 7, 8, 9, 5),
	(2, 3, 4, 0, 1, 7, 8, 9, 5, 6),
	(3, 4, 0, 1, 2, 8, 9, 5, 6, 7),
	(4, 0, 1, 2, 3, 9, 5, 6, 7, 8),
	(5, 9, 8, 7, 6, 0, 4, 3, 2, 1),
	(6, 5, 9, 8, 7, 1, 0, 4, 3, 2),
	(7, 6, 5, 9, 8, 2, 1, 0, 4, 3),
	(8, 7, 6, 5, 9, 3, 2, 1, 0, 4),
	(9, 8, 7, 6, 5, 4, 3, 2, 1, 0),
)
_VERHOEFF_P = (
	(0, 1, 2, 3, 4, 5, 6, 7, 8, 9),
	(1, 5, 7, 6, 2, 8, 3, 0, 9, 4),
	(5, 8, 0, 3, 7, 9, 6, 1, 4, 2),
	(8, 9, 1, 6, 0, 4, 3, 5, 2, 7),
	(9, 4, 5, 3, 1, 2, 6, 8, 7, 0),
	(4, 2, 8, 6, 5, 7, 3, 9, 0, 1),
	(2, 7, 9, 3, 8, 0, 6, 4, 1, 5),
	(7, 0, 4, 6, 9, 1, 3, 2, 5, 8),
)


def verhoeff_validate(num: str) -> bool:
	"""Validate a numeric string against the official UIDAI Verhoeff checksum."""
	if not num or not num.isdigit():
		return False
	c = 0
	for i, ch in enumerate(reversed(num)):
		c = _VERHOEFF_D[c][_VERHOEFF_P[i % 8][int(ch)]]
	return c == 0


def is_dummy_aadhaar(num: str) -> bool:
	if len(set(num)) == 1:
		return True
	asc = "01234567890123456789"
	desc = "98765432109876543210"
	return num in asc or num in desc

SUBFOLDER_NAMES = [
	"Personal Documents",
	"Educational Certificates",
	"Bank Documents",
	"Previous Employment",
	"Photograph",
	"Other Documents",
]

# Maximum file size limits (KB) per document category — 1 KB = 1024 bytes (smaller files allowed)
LARGE_DOC_TYPES = {"PAN", "Aadhaar", "Bank Passbook", "Photograph"}
DOC_SIZE_RANGE_LARGE_KB = (0, 200)
DOC_SIZE_RANGE_OTHER_KB = (0, 100)


def get_document_size_range_kb(document_type: str | None) -> tuple[int, int]:
	if (document_type or "").strip() in LARGE_DOC_TYPES:
		return DOC_SIZE_RANGE_LARGE_KB
	return DOC_SIZE_RANGE_OTHER_KB


# Exact 16 PRD Section 10.3 document categories & destination subfolders
DOCUMENT_CATALOG = [
	{"document_type": "Aadhaar", "destination_subfolder": "Personal Documents", "default_mandatory": "always", "min_kb": 0, "max_kb": 200},
	{"document_type": "PAN", "destination_subfolder": "Personal Documents", "default_mandatory": "always", "min_kb": 0, "max_kb": 200},
	{"document_type": "Family Aadhaar", "destination_subfolder": "Personal Documents", "default_mandatory": "optional", "min_kb": 0, "max_kb": 100},
	{"document_type": "Photograph", "destination_subfolder": "Photograph", "default_mandatory": "always", "min_kb": 0, "max_kb": 200},
	{"document_type": "Class X Certificate", "destination_subfolder": "Educational Certificates", "default_mandatory": "always", "min_kb": 0, "max_kb": 100},
	{"document_type": "Class XII Certificate", "destination_subfolder": "Educational Certificates", "default_mandatory": "optional", "min_kb": 0, "max_kb": 100},
	{"document_type": "Graduation Certificate", "destination_subfolder": "Educational Certificates", "default_mandatory": "optional", "min_kb": 0, "max_kb": 100},
	{"document_type": "Other Qualification Certificate", "destination_subfolder": "Educational Certificates", "default_mandatory": "optional", "min_kb": 0, "max_kb": 100},
	{"document_type": "Technical Certificate", "destination_subfolder": "Educational Certificates", "default_mandatory": "optional", "min_kb": 0, "max_kb": 100},
	{"document_type": "Driving Licence", "destination_subfolder": "Educational Certificates", "default_mandatory": "optional", "min_kb": 0, "max_kb": 100},
	{"document_type": "Bank Passbook", "destination_subfolder": "Bank Documents", "default_mandatory": "always", "min_kb": 0, "max_kb": 200},
	{"document_type": "Cancelled Cheque", "destination_subfolder": "Bank Documents", "default_mandatory": "optional", "min_kb": 0, "max_kb": 100},
	{"document_type": "Previous Salary Slips", "destination_subfolder": "Previous Employment", "default_mandatory": "optional", "min_kb": 0, "max_kb": 100},
	{"document_type": "Previous Employer Documents", "destination_subfolder": "Previous Employment", "default_mandatory": "experienced", "min_kb": 0, "max_kb": 100},
	{"document_type": "Signed Resume", "destination_subfolder": "Other Documents", "default_mandatory": "always", "min_kb": 0, "max_kb": 100},
	{"document_type": "Other Supporting Files", "destination_subfolder": "Other Documents", "default_mandatory": "optional", "min_kb": 0, "max_kb": 100},
]

DOCUMENT_SUBFOLDER_MAP = {d["document_type"]: d["destination_subfolder"] for d in DOCUMENT_CATALOG}

MAGIC_SIGNATURES = {
	"pdf": [b"%PDF"],
	"jpg": [b"\xff\xd8\xff"],
	"jpeg": [b"\xff\xd8\xff"],
	"png": [b"\x89PNG\r\n\x1a\n"],
}
ALLOWED_EXT_DEFAULT = {"pdf", "jpg", "jpeg", "png"}
ALLOWED_MIME_DEFAULT = {"application/pdf", "image/jpeg", "image/png"}


def calculate_age(dob: str | date | None) -> int:
	if not dob:
		return 0
	b = getdate(dob)
	t = getdate(today())
	if b > t:
		frappe.throw(_("Date of Birth cannot be in the future."))
	return t.year - b.year - ((t.month, t.day) < (b.month, b.day))


def normalize_mobile(val: str | None) -> str:
	digits = "".join(ch for ch in (val or "") if ch.isdigit())
	return digits[2:] if len(digits) == 12 and digits.startswith("91") else digits


BANK_IFSC_PREFIXES: dict[str, str] = {
	"CANARA BANK": "CNRB",
	"CANARA": "CNRB",
	"SYNDICATE BANK": "SYNB",
	"KARNATAKA VIKAS GRAMEENA BANK": "KVGB",
	"KARNATAKA VIKAS GRAMIN BANK": "KVGB",
	"KVGB": "KVGB",
	"KARNATAKA BANK": "KARB",
	"KBL": "KARB",
	"STATE BANK OF INDIA": "SBIN",
	"SBI": "SBIN",
	"HDFC BANK": "HDFC",
	"HDFC": "HDFC",
	"ICICI BANK": "ICIC",
	"ICICI": "ICIC",
	"AXIS BANK": "UTIB",
	"AXIS": "UTIB",
	"KOTAK MAHINDRA BANK": "KKBK",
	"KOTAK": "KKBK",
	"BANK OF BARODA": "BARB",
	"BOB": "BARB",
	"PUNJAB NATIONAL BANK": "PUNB",
	"PNB": "PUNB",
	"UNION BANK OF INDIA": "UBIN",
	"UNION BANK": "UBIN",
	"INDIAN BANK": "IDIB",
	"BANK OF INDIA": "BKID",
	"BOI": "BKID",
	"CENTRAL BANK OF INDIA": "CBIN",
	"IDFC FIRST BANK": "IDFB",
	"IDFC": "IDFB",
	"INDUSIND BANK": "INDB",
	"FEDERAL BANK": "FDRL",
	"SOUTH INDIAN BANK": "SIBL",
	"YES BANK": "YESB",
	"BANDHAN BANK": "BDBL",
	"INDIAN OVERSEAS BANK": "IOBA",
	"IOB": "IOBA",
	"UCO BANK": "UCBA",
	"BANK OF MAHARASHTRA": "MAHB",
	"PUNJAB & SIND BANK": "PSIB",
	"KARUR VYSYA BANK": "KVBL",
	"CITY UNION BANK": "CIUB",
	"IDBI BANK": "IBKL",
	"IDBI": "IBKL",
	"RBL BANK": "RATN",
	"VIJAYA BANK": "VIJB",
	"CORPORATION BANK": "CORP",
}


def get_expected_ifsc_prefix(bank_name: str | None) -> str:
	name = re.sub(r"\s+", " ", (bank_name or "").strip().upper())
	if not name:
		return ""
	if name in BANK_IFSC_PREFIXES:
		return BANK_IFSC_PREFIXES[name]
	for key in sorted(BANK_IFSC_PREFIXES, key=len, reverse=True):
		if len(key) >= 4 and key in name:
			return BANK_IFSC_PREFIXES[key]
	return ""


UPPERCASE_TEXT_FIELDS = (
	"employee_name",
	"post_applied_for",
	"father_name",
	"mother_name",
	"spouse_name",
	"present_address",
	"permanent_address",
	"previous_employer",
	"previous_employment_experience",
	"qualification",
	"additional_qualification",
	"bank_name",
	"pan_number",
	"bank_ifsc",
)


def validate_request_formats(doc) -> None:
	for fname in UPPERCASE_TEXT_FIELDS:
		val = doc.get(fname)
		if isinstance(val, str) and val:
			if isinstance(doc, dict):
				doc[fname] = val.upper()
			else:
				setattr(doc, fname, val.upper())

	if doc.get("same_as_present_address") and doc.get("present_address"):
		if isinstance(doc, dict):
			doc["permanent_address"] = doc["present_address"]
		else:
			doc.permanent_address = doc.present_address

	if doc.get("marital_status") == "Single":
		if isinstance(doc, dict):
			doc["spouse_name"] = ""
		else:
			doc.spouse_name = ""

	if doc.date_of_birth:
		doc.age = calculate_age(doc.date_of_birth)
		if doc.age < 18:
			frappe.throw(_("Employee must be at least 18 years old (calculated age: {0}).").format(doc.age))

	if doc.email_id:
		validate_email_address(doc.email_id.strip(), throw=True)

	if doc.mobile_number:
		m = normalize_mobile(doc.mobile_number)
		if not MOBILE_RE.match(m):
			frappe.throw(_("Mobile Number must be a valid 10-digit Indian mobile number."))
		doc.mobile_number = m

	if doc.alternative_contact_number:
		am = normalize_mobile(doc.alternative_contact_number)
		if not MOBILE_RE.match(am):
			frappe.throw(_("Alternative Contact Number must be a valid 10-digit Indian mobile number."))
		doc.alternative_contact_number = am

	if doc.pin_code:
		pin = (doc.pin_code or "").strip()
		if not PIN_RE.match(pin):
			frappe.throw(_("PIN Code must be a valid 6-digit Indian PIN code."))
		doc.pin_code = pin

	if doc.pan_number:
		pan = (doc.pan_number or "").strip().upper().replace(" ", "")
		if not PAN_RE.match(pan):
			frappe.throw(_("PAN Number format is invalid (expected 5 letters, 4 digits, 1 letter — e.g. ABCPK1234F)."))
		if pan in BLOCKED_SAMPLE_PANS:
			frappe.throw(_("Sample/placeholder PAN '{0}' is not allowed. Enter the employee's real PAN card number.").format(pan))
		if pan[3] != "P":
			frappe.throw(
				_("Invalid individual PAN '{0}': the 4th character must be 'P' (Person/Individual), found '{1}'.").format(
					pan, pan[3]
				)
			)
		doc.pan_number = pan

	if doc.aadhaar_number:
		aad = "".join(ch for ch in (doc.aadhaar_number or "") if ch.isdigit())
		if not AADHAAR_RE.match(aad):
			frappe.throw(_("Aadhaar Number must be 12 digits starting with 2–9."))
		if is_dummy_aadhaar(aad):
			frappe.throw(_("Invalid Aadhaar Number: repeated or sequential dummy digits are not allowed."))
		if not verhoeff_validate(aad):
			frappe.throw(_("Invalid Aadhaar Number: Verhoeff checksum failed. Please check for typos and enter a valid 12-digit Aadhaar."))
		doc.aadhaar_number = aad

	if doc.bank_ifsc:
		if not (doc.get("bank_name") or "").strip():
			frappe.throw(_("Please enter Bank Name before entering Bank IFSC."))
		ifsc = (doc.bank_ifsc or "").strip().upper().replace(" ", "")
		if not IFSC_RE.match(ifsc):
			frappe.throw(_("Bank IFSC format is invalid (expected e.g. SBIN0001234)."))
		expected_prefix = get_expected_ifsc_prefix(doc.get("bank_name"))
		if expected_prefix and not ifsc.startswith(expected_prefix):
			frappe.throw(
				_("Bank IFSC '{0}' does not match '{1}' (expected prefix '{2}0...').").format(
					ifsc, doc.get("bank_name"), expected_prefix
				)
			)
		doc.bank_ifsc = ifsc

	if doc.bank_account_number:
		acc = (doc.bank_account_number or "").strip().replace(" ", "")
		if not BANK_ACC_RE.match(acc):
			frappe.throw(_("Bank Account Number must be 9 to 18 digits."))
		doc.bank_account_number = acc

	if doc.uan_number:
		uan = (doc.uan_number or "").strip()
		if not UAN_RE.match(uan):
			frappe.throw(_("UAN Number must be exactly 12 digits."))
		doc.uan_number = uan

	if doc.esic_number:
		esic = (doc.esic_number or "").strip()
		if not ESIC_RE.match(esic):
			frappe.throw(_("ESIC Number must be exactly 17 digits."))
		doc.esic_number = esic

	if doc.total_experience is not None and float(doc.total_experience or 0) < 0:
		frappe.throw(_("Total Experience cannot be negative."))


def get_experience_doc_threshold_years() -> float:
	if frappe.db.exists("DocType", "Employee Onboarding Settings"):
		val = frappe.db.get_single_value("Employee Onboarding Settings", "experience_doc_threshold_years")
		if val is not None and val != "":
			try:
				return max(0.0, float(val))
			except Exception:
				pass
	return 1.0


def get_mandatory_document_types(doc) -> list[str]:
	# Allow HR to override mandatory list via Settings JSON
	if frappe.db.exists("DocType", "Employee Onboarding Settings"):
		raw = frappe.db.get_single_value("Employee Onboarding Settings", "mandatory_document_types_json")
		if raw:
			try:
				configured = json.loads(raw)
				if isinstance(configured, list) and configured:
					return [str(x) for x in configured if x in DOCUMENT_SUBFOLDER_MAP]
			except Exception:
				pass

	threshold = get_experience_doc_threshold_years()
	total_exp = 0.0
	try:
		total_exp = float(doc.get("total_experience") or 0)
	except Exception:
		total_exp = 0.0
	needs_exp_docs = bool(doc.get("is_experienced")) or total_exp > threshold

	required = []
	for item in DOCUMENT_CATALOG:
		mode = item["default_mandatory"]
		if mode == "always":
			required.append(item["document_type"])
		elif mode == "experienced" and needs_exp_docs:
			required.append(item["document_type"])

	if total_exp > threshold and "Previous Employer Documents" not in required:
		required.append("Previous Employer Documents")
	return required


def validate_ready_for_submission(doc) -> list[str]:
	errors: list[str] = []
	if not doc.employee_id:
		errors.append(_("Employee ID must be allocated before submitting."))

	for fieldname, label in [
		("employee_name", "Employee Name"),
		("company", "Company"),
		("division", "Division"),
		("branch", "Branch"),
		("designation", "Designation"),
		("employment_type", "Employment Type"),
		("date_of_joining", "Date of Joining"),
		("date_of_birth", "Date of Birth"),
		("gender", "Gender"),
		("mobile_number", "Mobile Number"),
		("email_id", "Email ID"),
		("present_address", "Present Address"),
		("pin_code", "PIN Code"),
		("pan_number", "PAN Number"),
		("aadhaar_number", "Aadhaar Number"),
		("bank_name", "Bank Name"),
		("bank_ifsc", "Bank IFSC"),
		("bank_account_number", "Bank Account Number"),
	]:
		if not doc.get(fieldname):
			errors.append(_("{0} is required.").format(label))

	if doc.get("same_as_present_address") and doc.get("present_address"):
		if isinstance(doc, dict):
			doc["permanent_address"] = doc["present_address"]
		else:
			doc.permanent_address = doc.present_address

	if doc.get("marital_status") == "Single":
		if isinstance(doc, dict):
			doc["spouse_name"] = ""
		else:
			doc.spouse_name = ""

	if doc.date_of_birth:
		try:
			age_val = calculate_age(doc.date_of_birth)
			if age_val < 18:
				errors.append(_("Employee must be at least 18 years old (calculated age: {0}).").format(age_val))
		except Exception as exc:
			errors.append(str(exc))

	if not doc.disclaimer_acknowledged:
		errors.append(_("Employee disclaimer acknowledgement is required."))
	if not doc.internal_transfer_consent:
		errors.append(_("Internal transfer consent is required."))
	if not doc.terms_accepted:
		errors.append(_("Terms & Conditions acceptance is required."))

	for row in doc.documents or []:
		if row.document_type == "Family Aadhaar" and row.upload_status == "Uploaded" and not (row.justification or "").strip():
			errors.append(_("Justification note is required for Family Aadhaar."))

	uploaded = {
		r.document_type for r in (doc.documents or []) if r.upload_status == "Uploaded" and r.google_drive_file_id
	}
	for req_type in get_mandatory_document_types(doc):
		if req_type not in uploaded:
			errors.append(_("Required document missing: {0}.").format(req_type))
	return errors


def validate_ready_for_approval(doc) -> list[str]:
	errors = validate_ready_for_submission(doc)
	uploaded_rows = [r for r in (doc.documents or []) if r.upload_status == "Uploaded" and r.google_drive_file_id]
	for req_type in set(get_mandatory_document_types(doc)):
		matching = [r for r in uploaded_rows if r.document_type == req_type]
		if matching and not any(r.verification_status == "Verified" for r in matching):
			errors.append(_("Required document not yet verified by HR: {0}.").format(req_type))
	return errors


def validate_upload_file(
	filename: str,
	content_type: str | None,
	data: bytes,
	document_type: str | None = None,
) -> tuple[str, str]:
	settings = (
		frappe.get_single("Employee Onboarding Settings")
		if frappe.db.exists("DocType", "Employee Onboarding Settings")
		else None
	)
	if not data:
		frappe.throw(_("Uploaded file is empty."))

	if document_type:
		_min_kb, max_kb = get_document_size_range_kb(document_type)
		max_bytes = max_kb * 1024
		if len(data) > max_bytes:
			actual_kb = len(data) / 1024.0
			frappe.throw(
				_(
					"File size ({0:.1f} KB) exceeds the maximum allowed limit. "
					"Please upload {1} up to {2} KB only."
				).format(actual_kb, document_type, max_kb)
			)
	else:
		max_mb = float((settings.max_file_size_mb if settings else 10) or 10)
		if len(data) > max_mb * 1024 * 1024:
			frappe.throw(_("File exceeds maximum allowed size of {0} MB.").format(int(max_mb)))

	base = os.path.basename(filename or "")
	# Block double extensions like doc.php.pdf
	parts = base.split(".")
	if len(parts) > 2:
		bad_inner = {"exe", "sh", "bat", "php", "js", "py", "vbs", "cmd", "msi", "html"}
		if any(p.lower() in bad_inner for p in parts[1:-1]):
			frappe.throw(_("Suspicious double file extension is not allowed."))

	allowed_ext = ALLOWED_EXT_DEFAULT
	if settings and settings.allowed_extensions:
		allowed_ext = {e.strip().lower().lstrip(".") for e in settings.allowed_extensions.split(",") if e.strip()}

	ext = os.path.splitext(base)[1].lower().lstrip(".")
	if ext not in allowed_ext:
		frappe.throw(
			_("File type '.{0}' is not allowed. Allowed: {1}.").format(
				ext or "unknown", ", ".join(sorted(allowed_ext))
			)
		)

	canonical_mime = {
		"pdf": "application/pdf",
		"jpg": "image/jpeg",
		"jpeg": "image/jpeg",
		"png": "image/png",
	}.get(ext, "application/octet-stream")

	mime = (content_type or "").split(";")[0].strip().lower()
	if mime and mime != "application/octet-stream" and mime not in ALLOWED_MIME_DEFAULT:
		frappe.throw(_("MIME type '{0}' is not allowed.").format(mime))

	sigs = MAGIC_SIGNATURES.get(ext)
	if sigs and not any(data.startswith(sig) for sig in sigs):
		frappe.throw(_("File content does not match the declared '.{0}' format.").format(ext))

	return ext, canonical_mime


def sanitize_drive_segment(text: str | None) -> str:
	cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', " ", (text or "").strip())
	cleaned = re.sub(r"\s+", " ", cleaned).strip(" .")
	return cleaned or "Unnamed"


YOUTUBE_ID_RE = re.compile(r"^[A-Za-z0-9_-]{11}$")
YOUTUBE_URL_PATTERNS = (
	re.compile(r"(?:youtu\.be/)([A-Za-z0-9_-]{11})"),
	re.compile(r"[?&]v=([A-Za-z0-9_-]{11})"),
	re.compile(r"(?:youtube\.com|youtube-nocookie\.com)/(?:embed|shorts|v)/([A-Za-z0-9_-]{11})"),
)


def extract_youtube_video_id(raw: str | None) -> str:
	"""Extract a validated 11-character YouTube video ID from any standard URL or bare ID."""
	val = (raw or "").strip()
	if not val:
		return ""
	if YOUTUBE_ID_RE.match(val):
		return val
	for pat in YOUTUBE_URL_PATTERNS:
		m = pat.search(val)
		if m:
			return m.group(1)
	return ""
