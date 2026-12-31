# Architecture Guide — Anusharan Employee Onboarding Management System

> **App:** `employee_onboarding_app`  
> **Target Platform:** Frappe `16.66.0` · ERPNext `16.64.0` · Frappe HR `16.61.0`  
> **Storage Modes:** `MY_DRIVE` (current personal Gmail OAuth 2.0) → `SHARED_DRIVE` (future company Workspace Shared Drive)

---

## 1. High-Level System Architecture

```mermaid
flowchart TD
    UI["Desk UI Pages (eo-dashboard, eo-requests, eo-request-form,\neo-id-allocation, eo-hr-verification, eo-documents, eo-reports, eo-settings)"]
    AUTH["Frappe Authentication + Server-Side RBAC\n(Role Flags + Company/Branch User Permissions)"]
    API["Whitelisted API Layer\n(onboarding.py · employee_id.py · documents.py · employee_creation.py)"]
    SVC["Domain Services\n(permission · validation · workflow · audit · cache · notification · search)"]
    CACHE[("Redis Cache\neo:masters · eo:dashboard\neo:drive_folder · eo:drive_meta")]
    DB[("MariaDB\n9 Custom DocTypes + Standard ERPNext/HRMS Masters")]
    GDRIVE["Google Drive Service\n(oauth · client · folders · upload · download · health)"]
    DRIVE[("Google Drive API v3\nMY_DRIVE / SHARED_DRIVE")]
    EMP["Standard ERPNext Employee Master\n(OnboardingEmployeeMixin via extend_doctype_class)"]
    HRMS["Optional HRMS Employee Onboarding\n(when Employee Onboarding Template is set)"]

    UI --> AUTH --> API
    API --> SVC
    SVC <--> CACHE
    SVC <--> DB
    API --> GDRIVE <--> DRIVE
    API --> EMP
    EMP -.-> HRMS
```

---

## 2. Core Design Principles

1. **Zero Core Modifications:** Neither Frappe, ERPNext, nor HRMS source files are edited. `Employee.name` assignment uses Frappe v16 `extend_doctype_class` (`overrides/employee.py` → `OnboardingEmployeeMixin`).
2. **Reuse Readymade Masters:** Reuses `Company`, `Branch`, `Department`, `Designation`, `Employment Type`, `Gender`, `Employee`, `Employee Onboarding`, `Employee Onboarding Template`, `User`, `Role`, `User Permission`, `Notification Log`, and `frappe.cache`.
3. **Zero Permanent Local Files:** Onboarding documents stream directly from browser → ERPNext validation/idempotency → Google Drive API v3. Zero permanent `File` attachments are stored in ERPNext.
4. **No Public Drive URLs:** All previews and downloads proxy through backend-authenticated endpoints (`preview_document`, `download_document`) with ownership, scope, and IDOR checks.
5. **Strict Server-Side Security:** Frontend hides controls for UX only; every API endpoint enforces role flags (`require_flag`), `Company`/`Branch` scope (`assert_company_branch_access` / `assert_can_access_request`), and workflow state transitions (`assert_transition`).
6. **Atomic & Idempotent Operations:** Employee ID allocation and Employee master creation use MariaDB `SELECT ... FOR UPDATE` row locks. Document uploads carry `upload_operation_id` idempotency keys.
7. **Minimalist Enterprise Theme:** Mirrors `holiday_management` monochrome tokens (`#fafafa`, `#ffffff`, `#cfcfcf`, `#171717`, dot badges, `Inter`, `tabular-nums`) with persistent injected top navigation on HR Record pages.

---

## 3. Data Model (9 Custom DocTypes)

```mermaid
erDiagram
    ONBOARDING_DIVISION ||--o{ EMPLOYEE_ID_ALLOCATION_SERIES : "configures"
    EMPLOYEE_ID_ALLOCATION_SERIES ||--o{ EMPLOYEE_ID_ALLOCATION_LOG : "records"
    EMPLOYEE_ONBOARDING_REQUEST }o--|| ONBOARDING_DIVISION : "division"
    EMPLOYEE_ONBOARDING_REQUEST ||--o{ EMPLOYEE_DOCUMENT_REFERENCE : "documents"
    EMPLOYEE_ONBOARDING_REQUEST ||--o{ DRIVE_FOLDER_REFERENCE : "drive_folders"
    EMPLOYEE_ONBOARDING_REQUEST ||--o{ ONBOARDING_APPROVAL_LOG : "workflow_audit"
    EMPLOYEE_ONBOARDING_REQUEST ||--o{ ONBOARDING_INTEGRATION_LOG : "integration_logs"
    EMPLOYEE_ONBOARDING_REQUEST ||--o| EMPLOYEE : "creates"
    EMPLOYEE_ID_ALLOCATION_LOG }o--|| EMPLOYEE_ONBOARDING_REQUEST : "allocated_to"
```

| DocType | Kind | Purpose |
| --- | --- | --- |
| `Onboarding Division` | Master | Maps business divisions (`AE`, `AVLLP`, `Honda`, etc.) to ERPNext `Company` |
| `Employee ID Allocation Series` | Master | Numeric prefix, `sequence_padding=4`, next sequence, active status, allocation stats |
| `Employee ID Allocation Log` | Immutable Log | Records every allocated ID (`Allocated` → `Used` on Employee creation) |
| `Employee Onboarding Request` | Main Transaction | Central onboarding record (Sections A–E, Drive folder references, document child table) |
| `Employee Document Reference` | Child Table | Drive metadata, category, version, replacement ref, verification status, `upload_operation_id` |
| `Drive Folder Reference` | Child Table | Persisted Drive IDs for Root, FY, Company, Branch, optional Department, Employee, and 6 subfolders |
| `Onboarding Approval Log` | Immutable Audit | Every status transition, document verification, and sensitive-field reveal event |
| `Onboarding Integration Log` | Audit/Error Log | Drive API operations, error category, retry/resolution status (scrubbed of secrets) |
| `Employee Onboarding Settings` | Single | Encrypted OAuth/SA credentials, `MY_DRIVE`/`SHARED_DRIVE`, FY start month, upload rules, declarations, `auto_allocate_id_on_save` |

---

## 4. Google Drive Folder Hierarchy

```text
Anusharan Employee Records/              (Root Folder ID configured in Settings)
└── 2026-2027/                           (Financial Year derived from Date of Joining; configurable start month)
    └── Anusharan Enterprises/           (Company — mandatory)
        └── AE/                          (Branch — mandatory)
            └── [Sales - AE]/            (Department — optional; omitted when blank)
                └── 10001 - Rahul Kumar/ (EmployeeID - EmployeeName)
                    ├── Personal Documents/
                    ├── Educational Certificates/
                    ├── Bank Documents/
                    ├── Previous Employment/
                    ├── Photograph/
                    └── Other Documents/
```

Folder creation is idempotent via `get_or_create_folder(parent_folder_id, folder_name)` and cached in Redis (`eo:drive_folder:*`).

---

## 5. Workflow State Machine (9 Statuses)

```mermaid
stateDiagram-v2
    [*] --> Employee_ID_Pending
    Employee_ID_Pending --> Employee_ID_Allocated: HR allocates ID (or auto on save)
    Employee_ID_Allocated --> Draft_Details_Pending: Branch saves details / uploads
    Draft_Details_Pending --> Submitted_for_HR_Verification: Branch submits
    Submitted_for_HR_Verification --> HR_Verification_in_Progress: HR starts review
    HR_Verification_in_Progress --> Clarification_Required: HR returns (remarks required)
    Clarification_Required --> Submitted_for_HR_Verification: Branch corrects & resubmits
    HR_Verification_in_Progress --> Verified_Ready_for_Approval: HR marks verified
    Verified_Ready_for_Approval --> Employee_Created: HR Manager approves (idempotent)
    HR_Verification_in_Progress --> Rejected: HR Manager rejects (reason required)
    Verified_Ready_for_Approval --> Rejected: HR Manager rejects (reason required)
    Employee_Created --> [*]
    Rejected --> [*]
```

---

## 6. Redis Caching Strategy (`cache_service.py`)

| Key Pattern | TTL | Invalidated On |
| --- | ---: | --- |
| `eo:masters:<scope_hash>` | 300s | Master/Settings save |
| `eo:dashboard:<user_hash>` | 60s | Request create/update/delete/workflow transition |
| `eo:drive_folder:<hash>` | 3600s | Manual cache clear / Settings change |
| `eo:drive_meta:<file_id>` | 180s | Explicit refresh (`force=1`) / Settings change |

Pattern invalidation uses `frappe.cache.delete_keys(full_pattern)` with `unlink(*remaining)` fallback to ensure compatibility with Frappe v16 `RedisWrapper`.

---

## 7. Security & Permission Matrix

| Capability | Branch Manager / CRE | HR User | HR Manager | System Manager |
| --- | :---: | :---: | :---: | :---: |
| Create / edit draft / upload / submit | Scoped | — | Yes | Yes |
| Access other branch records | Denied (`403`) | All | All | All |
| Allocate Employee ID / manage ID series | Denied (`403`) | Denied (`403`) | Yes | Yes |
| Verify docs / return for correction | Denied (`403`) | Yes | Yes | Yes |
| Approve & Create Employee / Reject | Denied (`403`) | Denied (`403`) | Yes | Yes |
| Reveal raw PAN / Aadhaar / Bank Acct | Denied (`403`) | Denied (`403`) | Yes (audited) | Yes (audited) |
| View HR audit logs / 5 standard reports | Denied (`403`) | Yes | Yes | Yes |
| View Integration Error Report | Denied (`403`) | Denied (`403`) | Yes | Yes |
| Manage Settings / Drive connection test | Denied (`403`) | Denied (`403`) | Denied (`403`) | Yes |

Sensitive fields (`pan_number`, `aadhaar_number`, `bank_account_number`) are masked by default on read endpoints (`mask_pan`, `mask_aadhaar`, `mask_bank_account`). Every reveal logs a `Reveal Sensitive Field` entry in `Onboarding Approval Log`.

---

## 8. Application Layout

```text
employee_onboarding_app/
├── hooks.py
├── install.py
├── overrides/employee.py
├── desktop_icon/employee_onboarding.json
├── workspace_sidebar/employee_onboarding.json
├── public/
│   ├── css/employee_onboarding.css
│   ├── js/employee_onboarding.js
│   └── images/onboarding-logo.svg
├── employee_onboarding/
│   ├── api/{onboarding,employee_id,documents,employee_creation}.py
│   ├── services/{permission,validation,audit,cache,notification,search}_service.py
│   ├── workflows/onboarding.py
│   └── integrations/google_drive/{oauth,client,folders,upload,download,health}.py
└── onboarding/
    ├── doctype/   (9 PRD DocTypes)
    └── page/      (8 Desk pages: eo_dashboard, eo_requests, eo_request_form,
                    eo_id_allocation, eo_hr_verification, eo_documents,
                    eo_reports, eo_settings)
```
