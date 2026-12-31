# API Reference — `employee_onboarding_app`

All endpoints require an authenticated Frappe session (`401`/`403` when unauthenticated or unauthorized).  
Base path: `/api/method/employee_onboarding_app.employee_onboarding.api.<module>.<method>`

---

## 1. Onboarding API (`api.onboarding`)

| Method | HTTP | Required Access | Parameters | Description |
| --- | --- | --- | --- | --- |
| `get_bootstrap_data` | GET/POST | Any onboarding role | *(none)* | User permissions, scope, Drive status, document catalog, Redis-cached masters & declarations |
| `get_dashboard` | GET/POST | Any onboarding role | *(none)* | Scoped KPI cards, pending ID queue, review queue, recent created, recent requests, `company_summary`, `branch_summary`, `recent_activity` (HR only) |
| `list_requests` | GET/POST | Any onboarding role | `status`, `company`, `division`, `branch`, `department`, `search`, `page`, `page_size` | Paginated, permission-scoped request listing |
| `get_request_detail` | GET/POST | Request read access | `name`, `for_edit` (`0`/`1`) | Full request with masked PII (`pan_number`, `aadhaar_number`, `bank_account_number` unmasked only when `for_edit=1` and editable), validation errors, and HR `approval_logs` |
| `reveal_sensitive_field` | POST | `can_reveal_sensitive` (HR Manager / Admin) | `request_name`, `fieldname` | Returns raw `pan_number`, `aadhaar_number`, or `bank_account_number` and logs `Reveal Sensitive Field` audit entry |
| `save_request` | POST | `can_create` / `write` in editable status | `payload` (JSON/dict) | Creates or updates draft request; ignores masked placeholders (`*`/`X`); auto-allocates ID if `auto_allocate_id_on_save=1` |
| `delete_request` | POST | `can_delete` (HR Manager / Admin) | `request_name` | Clears series/log back-pointers before deleting; blocks non-admins from deleting `Employee Created` |
| `submit_for_hr_verification` | POST | `can_submit` | `request_name` | Validates `validate_ready_for_submission`, transitions to `Submitted for HR Verification`, notifies HR |
| `start_verification` | POST | `can_verify` (HR User+) | `request_name` | Transitions to `HR Verification in Progress`, sets `hr_reviewer` |
| `verify_document_row` | POST | `can_verify` (HR User+) | `request_name`, `row_name`, `verification_status`, `hr_remarks` | Sets `Pending`/`Verified`/`Rejected` on a document row; auto-moves `Submitted` → `In Verification` |
| `mark_verified_ready_for_approval` | POST | `can_verify` (HR User+) | `request_name` | Runs `validate_ready_for_approval` and transitions to `Verified – Ready for Approval` |
| `return_for_correction` | POST | `can_return` (HR User+) | `request_name`, `remarks` *(required)* | Transitions to `Clarification Required` and notifies owner |
| `reject_request` | POST | `can_reject` (HR Manager+) | `request_name`, `reason` *(required)* | Transitions to `Rejected` and notifies owner |
| `list_documents_overview` | GET/POST | Any onboarding role (scoped) | `document_type`, `upload_status`, `verification_status`, `search`, `page`, `page_size` | Cross-request Document Management query (excludes `Replaced`) |
| `remove_pending_document` | POST | `can_upload` + write access | `request_name`, `row_name` | Deletes only `Pending`/`Failed` rows with no Drive file ID; blocks deleting uploaded Drive files |
| `run_report` | GET/POST | `can_view_reports` (`integration_errors` requires `can_view_integration_logs`) | `report_name` | One of: `onboarding_status`, `pending_hr`, `branch_wise`, `id_allocation`, `document_completion`, `integration_errors` |
| `get_admin_settings` | GET/POST | System Manager | *(none)* | Returns Settings with booleans (`has_oauth_secret`, `has_oauth_refresh`, `has_sa_json`) — never raw secrets |
| `save_admin_settings` | POST | System Manager | `payload` (JSON/dict) | Saves non-secret config + non-blank password fields; flushes Redis `eo:*` cache |
| `clear_onboarding_cache` | POST | System Manager | *(none)* | Clears all `eo:*` Redis cache keys |

---

## 2. Employee ID Allocation API (`api.employee_id`)

| Method | Required Access | Parameters | Description |
| --- | --- | --- | --- |
| `list_id_series` | `can_allocate_id` | *(none)* | Lists all series sorted numerically by `series_prefix` |
| `list_allocation_logs` | `can_view_logs` | `division`, `limit` | Immutable allocation audit log |
| `create_id_series` | `can_allocate_id` | `division_name`, `division_code`, `series_prefix`, `company`, `next_employee_number`, `sequence_padding`, `active` | Creates `Onboarding Division` + `Employee ID Allocation Series` |
| `update_id_series` | `can_allocate_id` | `series_name`, `company`, `next_employee_number`, `active` | Updates parent Company, next sequence, active toggle (requires Company before activation) |
| `delete_id_series` | `can_allocate_id` | `series_name` | Deletes unused series only (blocks if requests or allocation logs exist) |
| `allocate_employee_id` | `can_allocate_id` | `request_name` | Row-locked atomic allocation; checks collisions across `Employee`, `Employee Onboarding Request`, and `Employee ID Allocation Log`; triggers Drive folder tree creation if configured |

---

## 3. Documents & Google Drive API (`api.documents`)

| Method | HTTP | Required Access | Parameters | Description |
| --- | --- | --- | --- | --- |
| `test_drive_connection` | GET/POST | System Manager | *(none)* | Runs live Drive API v3 health check and updates Settings health status |
| `upload_document` | POST (multipart) | `can_upload` + write access | `request_name`, `document_type`, `file`, `justification`, `upload_operation_id`, `is_mandatory` | Validates extension/MIME/content/size, uploads directly to Google Drive, marks prior version `Replaced`, returns Drive metadata |
| `refresh_document_metadata` | GET/POST | Request read access | `request_name`, `force` (`0`/`1`) | Fetches live Drive metadata (`name`, `size`, `modified_time`, `trashed`); cached 180s unless `force=1` |
| `preview_document` | GET | Request read access | `request_name`, `row_name` | Streams Drive file inline with `X-Content-Type-Options: nosniff` and `Cache-Control: private, no-store` |
| `download_document` | GET | Request read access | `request_name`, `row_name` | Streams Drive file as attachment with audit log entry |

---

## 4. Employee Creation API (`api.employee_creation`)

| Method | Required Access | Parameters | Description |
| --- | --- | --- | --- |
| `create_employee_from_onboarding` | `can_approve` (HR Manager+) | `request_name` | Row-locked, idempotent approval that creates standard `Employee` with `name = employee_id`, optional HRMS `Employee Onboarding`, marks allocation log `Used`, updates status to `Employee Created` |
