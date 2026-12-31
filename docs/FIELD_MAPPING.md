# Field Mapping Reference — Onboarding Request → ERPNext `Employee`

> **Source DocType:** `Employee Onboarding Request`  
> **Target DocType:** `Employee` (standard ERPNext/HRMS v16)  
> **Creation Service:** `employee_onboarding_app.employee_onboarding.api.employee_creation.create_employee_from_onboarding`

---

## 1. Naming & Identity Mapping

| Source Field | Target `Employee` Field | Transformation / Rule |
| --- | --- | --- |
| `employee_id` | `name` | Assigned via `OnboardingEmployeeMixin` (`extend_doctype_class`) when `flags.from_onboarding_request=True`. Legacy manual hires keep `HR-EMP-*`. |
| `employee_id` | `employee_number` | Exact match (e.g. `10001`, `14001`, `26001`) |
| `employee_name` | `first_name`, `middle_name`, `last_name` | Split via `_split_name()` (`1 word → first`, `2 words → first + last`, `3+ → first + middle + last`) |
| `employee_name` | `employee_name` | Full display name |
| *(constant)* | `status` | `"Active"` |

### Employee ID Allocation Series (4-digit sequence padding across all 10 divisions)

| Prefix | Division | Parent `Company` (Initial) | Example IDs |
| ---: | --- | --- | --- |
| `1` | `AE` | `Anusharan Enterprises` | `10001`, `10002` |
| `2` | `AVLLP` | `Anusharan Venture` | `20001`, `20002` |
| `3` | `Honda` | *(unmapped — inactive)* | `30001`, `30002` |
| `4` | `NMPL and Premia` | *(unmapped — inactive)* | `40001`, `40002` |
| `5` | `NCPL` | `Nagashanti Cars Private Limited` | `50001`, `50002` |
| `6` | `Renault` | *(unmapped — inactive)* | `60001`, `60002` |
| `8` | `NALLP` | `Nagashanti Autocars LLP` | `80001`, `80002` |
| `9` | `Goa` | *(unmapped — inactive)* | `90001`, `90002` |
| `14` | `Agadi Global` | *(unmapped — inactive)* | `14001`, `14002` |
| `26` | `Ashra Safety` | *(unmapped — inactive)* | `26001`, `26002` |

---

## 2. Standard `Employee` Fields Reused Directly

| Onboarding Request Field | `Employee` Field | Notes |
| --- | --- | --- |
| `company` | `company` | Mandatory |
| `branch` | `branch` | Mandatory |
| `department` | `department` | Optional (omitted in Drive folder tree if blank) |
| `designation` | `designation` | Mandatory |
| `employment_type` | `employment_type` | Standard `Employment Type` Link |
| `date_of_joining` | `date_of_joining` | Mandatory; also determines Drive FY folder |
| `date_of_birth` | `date_of_birth` | Future dates rejected |
| `gender` | `gender` | Standard `Gender` Link |
| `marital_status` | `marital_status` | Select |
| `mobile_number` | `cell_number` | Validated mobile number |
| `alternative_contact_number` | `emergency_phone_number` | Optional |
| `email_id` | `personal_email` | Validated email format |
| `present_address` | `current_address` | Text |
| `permanent_address` | `permanent_address` | Falls back to `present_address` when blank |
| `annual_ctc` / `salary_offered` | `ctc` | Uses `annual_ctc`, or `salary_offered * 12` if CTC is blank |
| *(from Company)* | `salary_currency` | `Company.default_currency` or `"INR"` |
| *(constant)* | `salary_mode` | `"Bank"` |
| `bank_name` | `bank_name` | Bank details |
| `bank_account_number` | `bank_ac_no` | Restricted / masked in UI |
| `bank_ifsc` | `ifsc_code` | IFSC format validated |
| `pan_number` | `pan_number` | PAN format validated; masked in UI |

> Only non-empty values for fields that actually exist on `Employee` (`emp_meta.has_field(k)`) are written.

---

## 3. Non-Invasive `Custom Field`s Added to `Employee`

Installed idempotently by `install.py` (`EMPLOYEE_CUSTOM_FIELDS`):

| Fieldname | Label | Type | Options / Notes |
| --- | --- | --- | --- |
| `custom_onboarding_section` | Onboarding & Statutory Details | Section Break | Collapsible after `pan_number` |
| `custom_division` | Division | Link | `Onboarding Division` |
| `custom_father_name` | Father's Name | Data | Separate per PRD Sec 7.2 |
| `custom_spouse_name` | Spouse's Name | Data | Separate per PRD Sec 7.2 |
| `custom_pin_code` | PIN Code | Data | 6-digit validated |
| `custom_pf_applicable` | PF Applicable | Check | Restricted |
| `custom_esic_applicable` | ESIC Applicable | Check | Restricted |
| `custom_aadhaar_number` | Aadhaar Number | Data | `permlevel: 1`, masked |
| `custom_uan_number` | UAN Number | Data | 12-digit validated |
| `custom_esic_number` | ESIC Number | Data | 17-digit validated |
| `custom_onboarding_request` | Onboarding Request | Link | `Employee Onboarding Request` (read-only back-link) |
| `custom_drive_folder_id` | Google Drive Folder ID | Data | Read-only |
| `custom_drive_folder_url` | Google Drive Folder URL | Data | Read-only internal reference |

---

## 4. Optional Standard HRMS `Employee Onboarding` Creation

If `Employee Onboarding Request.hrms_onboarding_template` (or fallback `Employee Onboarding Settings.default_hrms_onboarding_template`) points to an existing `Employee Onboarding Template`, `create_employee_from_onboarding()` also creates a linked standard HRMS `Employee Onboarding` record and stores its name in `created_hrms_onboarding`. Failures are logged via `frappe.log_error()` without blocking Employee creation.

---

## 5. Fields Intentionally Kept Only on `Employee Onboarding Request`

- `post_applied_for`, `age` (computed), `same_as_present_address`
- `is_experienced`, `previous_employer`, `previous_employment_experience`, `total_experience`, `qualification`, `additional_qualification`
- `declaration_language`, `disclaimer_acknowledged`, `internal_transfer_consent`, `terms_accepted`, `additional_disclaimer_accepted`, `applicable_options_json`
- `documents` (`Employee Document Reference` — Google Drive metadata only; `Employee.documents` local `Attach` table is **not** used)
- `drive_folders` (`Drive Folder Reference` — full folder tree IDs)
- Workflow metadata (`id_series`, `id_allocated_by/on`, `submitted_by/on`, `hr_reviewer`, `verification_started_on`, `clarification_remarks`, `rejection_reason`, `approved_by/on`, `creation_result`)
