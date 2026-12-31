# Automated Test & Verification Report

> **App:** `employee_onboarding_app`  
> **Site:** `anusharan.localhost` (Frappe `16.66.0`, ERPNext `16.64.0`, HRMS `16.61.0`)  
> **Date:** 2026-12-29  
> **Overall Result:** **PASS** (24/24 integration tests + full UI/API checks)

---

## 1. Frappe Integration Test Suite

Command:
```bash
bench --site anusharan.localhost run-tests --app employee_onboarding_app
```
Result: **`Ran 24 tests in 2.097s — OK`**

| Module | Tests | Coverage | Status |
| --- | ---: | --- | :---: |
| `tests/test_employee_id.py` | 5 | 4-digit padding across all 10 series (`10001..90001`, `14001`, `26001`), sequential/idempotent allocation, collision skipping, inactive series blocking, CRE denial | PASS |
| `tests/test_google_drive.py` | 6 | FY Apr–Mar boundaries, filename sanitization, idempotent folder reuse, blank `Department` omission (11 levels), `Department` inclusion + `SHARED_DRIVE` mode (12 levels), error classification & secret scrubbing | PASS |
| `tests/test_onboarding.py` | 4 | Valid format normalization & age calc, invalid DOB/email/mobile/PIN/PAN/Aadhaar/IFSC rejection, incomplete submission blocking, workflow bypass rejection | PASS |
| `tests/test_employee_creation.py` | 3 | Standard `Employee` creation with allocated ID + idempotency + CTC calc, unverified blocking, CRE approval denial | PASS |
| `tests/test_permissions.py` | 3 | PAN/Aadhaar/Bank masking, full role flag matrix (`CRE`, `HR User`, `HR Manager`), branch isolation + `403` on Settings / Reports / Integration Errors / PII Reveal | PASS |
| `tests/test_document_security.py` | 3 | Magic-byte PDF/PNG allowlist, spoofed EXE / double-extension / empty upload rejection, cross-branch IDOR document access blocking | PASS |

---

## 2. Live UI & Multi-Session HTTP Verification

| Suite | Result | Key Checks |
| --- | :---: | --- |
| `verify_prd_rebuild.py` *(4 sessions: `cre.ae`, `cre.gokak`, `hr.user`, `hr.manager`)* | **PASS** | Live OAuth 2.0 Drive folder creation, Redis cache `set/get/invalidate`, 14/14 `403` security/IDOR checks, full E2E workflow → Employee creation, 6/6 PRD reports |
| `verify_prd_ui.py` | **PASS** | `node --check` on all 9 JS files, CSS/JS `200`, 8 Desk pages in `tabPage`, 9-step form, nav/sidebar wiring, `get_dashboard` (`branch_summary` + `recent_activity`), `list_documents_overview` branch isolation, `remove_pending_document` guard |

---

## 3. Clean Database Baseline Confirmed After Tests

| Check | Value |
| --- | ---: |
| `tabEmployee` | `402` (legacy `HR-EMP-*` preserved untouched) |
| `tabEmployee Onboarding Request` | `0` |
| `AE` series `next_employee_number` | `1` |
| Local `tabFile` attached to onboarding requests | `0` |

---

## 4. Minor Deprecation Notices Observed (Non-Blocking, Frappe v17)
- `limit_page_length` in `frappe.get_all` → can be migrated to `limit` when upgrading to Frappe v17.
- One internal Frappe core warning (`frappe.cache()` → `frappe.cache`) from upstream `frappe/utils/redis_wrapper.py`.
