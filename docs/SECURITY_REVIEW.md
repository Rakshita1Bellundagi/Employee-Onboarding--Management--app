# Security Review — `employee_onboarding_app`

> **Date:** 2026-12-29  
> **Scope:** Authentication, RBAC, branch isolation, PII protection, Google Drive OAuth, file uploads, audit logs, and static source scan.  
> **Critical / High Open Issues:** **0**

---

## 1. Static Source Scan Results

| Scan | Result |
| --- | --- |
| Guest-accessible endpoints (`allow_guest`) | **None** (`NO_GUEST_ENDPOINTS`) |
| Hard-coded secrets (`AIza`, `GOCSPX`, `BEGIN PRIVATE KEY`) | **None** (`NO_SECRETS_IN_REPO`) |
| Public Drive sharing links (`drive.google.com/file`, `anyone`) | **None** (`NO_PUBLIC_DRIVE_SHARING`) |

---

## 2. Security Controls Verified

| Control | Implementation | Verified By |
| --- | --- | --- |
| **Authentication** | Every `@frappe.whitelist()` endpoint requires an active Frappe session; no public routes exist. | Static scan + HTTP `301` redirect check |
| **Role-Based Access Control** | Server-side `require_flag()` across all APIs (`can_create`, `can_allocate_id`, `can_verify`, `can_approve`, `can_reveal_sensitive`, `can_view_reports`, `can_view_integration_logs`). | `test_permissions.py` + 4-session HTTP test |
| **Branch & Company Isolation** | Uses native Frappe `User Permission` (`Company`, `Branch`) enforced in `permission_query_conditions`, `has_permission`, `list_requests`, `list_documents_overview`, and `get_request_detail`. | `test_permissions.py` + `verify_prd_ui.py` |
| **IDOR Protection** | `preview_document`, `download_document`, and `refresh_document_metadata` resolve Drive file IDs strictly from the authorized request's child table (`_get_doc_row`), never accepting raw Drive IDs from the browser. | `test_document_security.py` |
| **Sensitive PII Masking** | `pan_number`, `aadhaar_number`, and `bank_account_number` are masked by default on read APIs; `reveal_sensitive_field` requires `HR Manager`/`System Manager` and writes an immutable audit log entry. `custom_aadhaar_number` on `Employee` uses `permlevel: 1`. | `test_permissions.py` |
| **Google OAuth & Secrets** | Stored server-side in encrypted `Password` fields on `Employee Onboarding Settings` (`has_*` booleans returned to UI — never raw secrets). Secret patterns redacted in `audit_service._scrub()`. | `test_google_drive.py` + static scan |
| **File Upload Hardening** | Extension allowlist, MIME check, magic-byte verification (`%PDF`, JPEG, PNG), double-extension blocking (`*.php.pdf`), empty/oversized rejection, filename sanitization, idempotent `upload_operation_id`, zero permanent local `File` rows. | `test_document_security.py` |
| **Concurrency & Idempotency** | `SELECT ... FOR UPDATE` row locks on `allocate_employee_id_internal()` and `create_employee_from_onboarding()`. Double-click retries return existing ID/Employee cleanly. | `test_employee_id.py`, `test_employee_creation.py` |
| **Audit Trail** | Immutable `Onboarding Approval Log`, `Employee ID Allocation Log`, and `Onboarding Integration Log` (`write`/`delete` blocked for non-admins via `has_permission`). | Hooks + `permission_service.py` |
| **Workflow Integrity** | Strict `ALLOWED_TRANSITIONS` matrix prevents skipping verification or reopening terminal `Employee Created` / `Rejected` records. | `test_onboarding.py` |

---

## 3. Production Hardening Recommendations (Pre-Go-Live)

1. **Disable/remove dev test accounts** (`cre.ae@anusharan.local`, `cre.gokak@anusharan.local`, `hr.user@anusharan.local`, `hr.manager@anusharan.local`) before staging/production cutover.
2. **Migrate storage mode from `MY_DRIVE` to `SHARED_DRIVE`** once company Google Workspace Shared Drive is provisioned (follow [DEPLOYMENT_GUIDE.md](DEPLOYMENT_GUIDE.md)).
3. **Replace `v1.0-DRAFT` declaration texts** (EN/HI/KN) with HR/legal-approved wording and review DPDP Act notice/retention policy with legal counsel.
4. **Rotate the OAuth refresh token** if moving from developer Gmail to a company-owned identity.
5. **Confirm `permlevel: 1` Role Permissions** on `Employee` in ERPNext so only authorized HR roles can read `custom_aadhaar_number`.
