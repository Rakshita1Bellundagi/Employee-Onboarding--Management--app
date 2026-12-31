# Phase 1 — Technical Discovery & Design Report

> **Product:** Anusharan Group Employee Onboarding Management System  
> **App:** `employee_onboarding_app` *(clean slate — only `onboarding-logo.svg` icon retained)*  
> **Site:** `anusharan.localhost`  
> **Date:** 2026-12-29  
> **Status:** Phase 1 Discovery Complete — **awaiting sign-off to start Phase 2 (Foundation)**

---

## 1. Installed Environment & Version Report

| Component | Version / Detail |
| --- | --- |
| **Python** | `3.14.11` |
| **Database** | `11.8.10-MariaDB-ubu2404` |
| **Frappe** | `16.66.0` (`version-16`) |
| **ERPNext** | `16.64.0` (`version-16`) |
| **Frappe HR (HRMS)** | `16.61.0` (`version-16`) |
| **Installed Custom Apps** | `holiday_management` `1.0.0` (`main`), `employee_onboarding_app` `0.0.1` (`main` — cleaned, icon preserved) |
| **Google Client Libraries** | `google-api-python-client 2.188.0`, `google-auth 2.48.0`, `google-auth-oauthlib 1.2.4` |
| **Redis** | Cache `127.0.0.1:13000`, Queue `127.0.0.1:11000` |
| **Existing OAuth Config** | Privately preserved outside git at `/home/adithya/.secrets/eo_oauth_preserve.json` (`chmod 600`; Client ID, Secret, Refresh Token, Root Folder ID intact — zero secrets in repo) |

---

## 2. Standard DocType Inventory

| DocType | Exists? | Records | Usage in PRD |
| --- | --- | ---: | --- |
| `Employee` | Yes | `402` | Final Employee master (reused, extended non-invasively) |
| `Company` | Yes | `4` | Reused directly as Link |
| `Branch` | Yes | `10` | Reused directly as Link (mandatory on request) |
| `Department` | Yes | `66` | Reused directly as Link (optional on request) |
| `Designation` | Yes | `1` (`IT intern`) | Reused directly — **HR must add real designations before rollout** |
| `Employment Type` | Yes | `8` | Reused (`Apprentice`, `Commission`, `Contract`, `Full-time`, `Intern`, `Part-time`, `Piecework`, `Probation`) |
| `Employee Onboarding` | Yes | `0` | Standard HRMS checklist (no conflict) |
| `Employee Onboarding Template` | Yes *(actual name in HRMS v16)* | `0` | Note: `Employee Boarding Template` does **not** exist in HRMS v16 |
| `Job Applicant` / `Job Offer` | Yes | `0` / `0` | Out of scope for initial release |
| `Bank Account` | Yes | `0` | Not in use — bank details mapped directly onto `Employee` |
| `Salary Structure` / `Salary Structure Assignment` | Yes | `0` / `0` | Not in use — `ctc`, `salary_currency`, `salary_mode` mapped directly onto `Employee` |

---

## 3. Company, Branch & Division Mapping

| Existing `Company` | Abbr | Currency | Existing `Branch` Records |
| --- | --- | --- | --- |
| `Anusharan Enterprises` | `AE` | `INR` | `AE` |
| `Anusharan Venture` | `AV` | `INR` | *(none assigned to employees yet)* |
| `Nagashanti Cars Private Limited` | `NCPL` | `INR` | `NCPL ATHANI`, `NCPL BGM SR`, `NCPL BGM WS`, `NCPL CHIKKODI`, `NCPL GOKAK` |
| `Nagashanti Autocars LLP` | `NALLP` | `INR` | `NALLP HVR`, `NALLP SIRSI`, `NALLP SR`, `NALLP WS` |

### Employee ID Allocation Series (PRD Sec 6.2 & 6.3 — confirmed **4-digit sequence** for ALL 10 series)

| Prefix | Division | Parent `Company` (Initial) | Active at Seed | Example IDs |
| ---: | --- | --- | :---: | --- |
| `1` | `AE` | `Anusharan Enterprises` | Yes | `10001`, `10002` |
| `2` | `AVLLP` | `Anusharan Venture` | Yes | `20001`, `20002` |
| `3` | `Honda` | *(assign before activating)* | No | `30001`, `30002` |
| `4` | `NMPL and Premia` | *(assign before activating)* | No | `40001`, `40002` |
| `5` | `NCPL` | `Nagashanti Cars Private Limited` | Yes | `50001`, `50002` |
| `6` | `Renault` | *(assign before activating)* | No | `60001`, `60002` |
| `8` | `NALLP` | `Nagashanti Autocars LLP` | Yes | `80001`, `80002` |
| `9` | `Goa` | *(assign before activating)* | No | `90001`, `90002` |
| `14` | `Agadi Global` | *(assign before activating)* | No | **`14001`, `14002`** (6-digit) |
| `26` | `Ashra Safety` | *(assign before activating)* | No | **`26001`, `26002`** (6-digit) |

---

## 4. Employee ID Naming Compatibility Report

- Current `HR Settings.emp_created_by` = **`"Naming Series"`** (`HR-EMP-`).
- Existing **402** `Employee` records use `HR-EMP-*` (latest: `HR-EMP-00420`, `employee_number = null`).
- **0** existing numeric `Employee.name` records exist — **zero collision risk** for initial counters starting at `1`.
- **Strategy:** Use Frappe v16 `extend_doctype_class` mixin (`OnboardingEmployeeMixin`) on `Employee`:
  - When created via `create_employee_from_onboarding()` (`flag: from_onboarding_request=True`), `Employee.name = Employee.employee_number = allocated_id` (e.g., `10001`, `14001`, `26001`).
  - Manual/legacy `Employee` creation continues using `HR-EMP-` untouched.
- **No core ERPNext/HRMS files modified.**

---

## 5. Employee Field Mapping & Required Custom Fields

### Existing standard `Employee` fields reused directly
- Mandatory: `naming_series`, `first_name`, `gender`, `date_of_birth`, `date_of_joining`, `status`, `company`
- Identity & Org: `middle_name`, `last_name`, `employee_name`, `employee_number`, `branch`, `department`, `designation`, `employment_type`
- Personal & Contact: `marital_status`, `cell_number`, `emergency_phone_number`, `personal_email`, `current_address`, `permanent_address`
- Salary / Statutory / Bank: `ctc`, `salary_currency`, `salary_mode`, `pan_number`, `provident_fund_account`, `bank_name`, `bank_ac_no`, `ifsc_code`, `micr_code`
- **Do NOT reuse** `Employee.documents` (uses local ERPNext `Attach` / `File` storage).

### Non-invasive `Custom Field` additions on `Employee`
| Fieldname | Label | Type | Notes |
| --- | --- | --- | --- |
| `custom_onboarding_section` | Onboarding & Statutory Details | Section Break | Collapsible |
| `custom_division` | Division | Link → `Onboarding Division` | |
| `custom_father_name` | Father's Name | Data | Separate per PRD Sec 7.2 |
| `custom_spouse_name` | Spouse's Name | Data | Separate per PRD Sec 7.2 |
| `custom_pin_code` | PIN Code | Data | 6-digit validated |
| `custom_pf_applicable` | PF Applicable | Check | Restricted |
| `custom_esic_applicable` | ESIC Applicable | Check | Restricted |
| `custom_aadhaar_number` | Aadhaar Number | Data | `permlevel: 1`, masked |
| `custom_uan_number` | UAN Number | Data | 12-digit validated |
| `custom_esic_number` | ESIC Number | Data | 17-digit validated |
| `custom_onboarding_request` | Onboarding Request | Link → `Employee Onboarding Request` | Read-only back-link |
| `custom_drive_folder_id` | Google Drive Folder ID | Data | Read-only |
| `custom_drive_folder_url` | Google Drive Folder URL | Data | Read-only (internal) |

---

## 6. Workflow Conflict Report & Existing Roles

- **Existing Workflows:** Only `Holiday Rule Exception Approval`, `Holiday Calendar Rule Revision Approval`, and `Holiday Calendar Rule Approval` (inactive). **Zero conflicts** with onboarding.
- **Roles present:** `CRE`, `Branch Manager`, `HR User`, `HR Manager`, `System Manager`, `Employee`.
- **Dedicated least-privilege test logins ready:**
  - `cre.ae@anusharan.local` (`CRE`, `Anusharan Enterprises` / `AE`)
  - `cre.gokak@anusharan.local` (`CRE`, `Nagashanti Cars Private Limited` / `NCPL GOKAK`)
  - `hr.user@anusharan.local` (`HR User`)
  - `hr.manager@anusharan.local` (`HR Manager`)

---

## 7. Target PRD DocType Architecture (Clean Rebuild)

```mermaid
erDiagram
    ONBOARDING_DIVISION ||--o{ EMPLOYEE_ID_ALLOCATION_SERIES : "configures"
    EMPLOYEE_ID_ALLOCATION_SERIES ||--o{ EMPLOYEE_ID_ALLOCATION_LOG : "records"
    EMPLOYEE_ONBOARDING_REQUEST }o--|| ONBOARDING_DIVISION : "division"
    EMPLOYEE_ONBOARDING_REQUEST ||--o{ EMPLOYEE_DOCUMENT_REFERENCE : "documents"
    EMPLOYEE_ONBOARDING_REQUEST ||--o{ DRIVE_FOLDER_REFERENCE : "folders"
    EMPLOYEE_ONBOARDING_REQUEST ||--o{ ONBOARDING_APPROVAL_LOG : "workflow_history"
    EMPLOYEE_ONBOARDING_REQUEST ||--o{ ONBOARDING_INTEGRATION_LOG : "drive_errors"
    EMPLOYEE_ONBOARDING_REQUEST ||--o| EMPLOYEE : "creates"
    EMPLOYEE_ID_ALLOCATION_LOG }o--|| EMPLOYEE_ONBOARDING_REQUEST : "allocated_to"
```

### All PRD DocTypes to create in Phase 2
1. `Onboarding Division` (master mapping to `Company`)
2. `Employee ID Allocation Series` (10 seeded series, 4-digit sequence — `10001`..`90001`, `14001`, `26001`)
3. `Employee ID Allocation Log` (immutable allocation history & reservation tracking)
4. `Employee Onboarding Request` (Sections A–E, separate Father’s/Spouse’s Name, EN/HI/KN declarations)
5. `Employee Document Reference` (full metadata, `verification_status`, `version`, `replacement_reference`, `upload_operation_id` idempotency key)
6. `Drive Folder Reference` (persists Drive IDs for Root, FY, Company, Branch, optional Department, Employee folder, and all 6 subfolders + org-change move mapping)
7. `Onboarding Approval Log` (immutable workflow transition audit trail)
8. `Onboarding Integration Log` (Drive OAuth/upload/retrieval errors & retry status — zero secrets)
9. `Employee Onboarding Settings` (Single DocType: `MY_DRIVE` / `SHARED_DRIVE` storage mode, OAuth / Service Account credentials encrypted server-side, FY start/end dates, mandatory document matrix, file rules, declaration versions, health check)

---

## 8. Google Drive Architecture & Frappe Cloud Readiness

- **Storage modes:** Explicit `MY_DRIVE` (initial personal Gmail OAuth 2.0) and `SHARED_DRIVE` (future company-controlled Shared Drive) behind one provider-independent service (`integrations/google_drive/`).
- **Folder structure (per PRD Sec 9):**
  ```text
  Anusharan Employee Records/
  └── <FY, e.g., 2026-2027>/          (configurable start/end; derived from DOJ)
      └── <Company>/                  (mandatory)
          └── <Branch>/               (mandatory)
              └── <Department>/       (optional — omitted if blank)
                  └── 10001 - Name/   (EmployeeID - EmployeeName)
                      ├── Personal Documents/
                      ├── Educational Certificates/
                      ├── Bank Documents/
                      ├── Previous Employment/
                      ├── Photograph/
                      └── Other Documents/
  ```
- **OAuth credentials:** Server-side encrypted `Password` fields on `Employee Onboarding Settings` (works identically on **local dev** and **Frappe Cloud** where SSH/arbitrary env vars may be restricted!). Never exposed in JS, URLs, logs, or git.
- **Frappe Cloud deployment:** Standard Git-based custom app install (`employee_onboarding_app`), zero core edits, zero system-level OS dependencies required (`google-api-python-client` / `google-auth` declared cleanly in `pyproject.toml`).
- **UI theme:** Reuses the minimalist monochrome `holiday_management` design system (`#fafafa`, `#ffffff`, `#cfcfcf`, `#171717`) with persistent top navbar on HR record views.

---

## 9. Phased Build Sequence (Strictly PRD-wise)

| Phase | Scope | Exit Criteria |
| --- | --- | --- |
| **Phase 1** | Discovery & Design *(complete — this doc)* | Approved by user |
| **Phase 2** | Foundation: all 9 DocTypes, roles, `Employee` Custom Fields, `OnboardingEmployeeMixin`, theme CSS/JS, sidebar | `bench migrate` succeeds cleanly |
| **Phase 3** | Parallel Modules: **ID Allocation** (`Employee ID Allocation Log` + atomic lock + 6-digit `14001`/`26001`), **Google Drive** (`oauth.py`, `client.py`, `folders.py`, `upload.py`, `download.py`, `health.py`, `MY_DRIVE`/`SHARED_DRIVE`, idempotency key, restore preserved OAuth config), **Frontend** (all 9 PRD nav items + `holiday_management` theme) | Unit tests pass per module |
| **Phase 4** | Workflow & Employee Creation (`Onboarding Approval Log`, exact 9 statuses/transitions, HR review 7 panels, idempotent `create_employee_from_onboarding`) | Full E2E flow passes |
| **Phase 5** | All 6 PRD Reports (Sec 15) + Redis caching (`eo:*`) | All 6 reports render scoped data |
| **Phase 6** | Security & QA: unit tests (`test_employee_id`, `test_google_drive`, `test_onboarding`, `test_employee_creation`, `test_permissions`, `test_document_security`) + **4-session HTTP tests** (`cre.ae`, `cre.gokak`, `hr.user`, `hr.manager`) | Zero critical/high defects |
| **Phase 7** | Complete PRD documentation pack (Sec 23) + Frappe Cloud deployment/backup/rollback guide | Handover ready |

---

## 10. Open Items to Confirm Before Phase 2
1. **App name:** Keep `employee_onboarding_app` (already installed on site, icon preserved) — recommended.
2. **Drive FY folder:** Confirm PRD Sec 9.2 (`Root / FY / Company / Branch / [Department] / EmpID - Name`, derived from Date of Joining).
3. **Upload storage:** Auto-restore your privately preserved OAuth 2.0 credentials into `Employee Onboarding Settings` during Phase 3 (`MY_DRIVE` mode).
