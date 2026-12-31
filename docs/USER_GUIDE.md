# User Guide — Anusharan Employee Onboarding Management System

> **Local Site URL:** `http://anusharan.localhost:8000/desk/eo-dashboard`  
> **Navigation Tip:** Hard-refresh (`Ctrl + Shift + R`) after app updates to load the latest UI assets.

---

## 1. Navigation Overview

| Page | URL | Purpose |
| --- | --- | --- |
| **Dashboard** | `/desk/eo-dashboard` | Role-scoped KPI cards, queues, company/branch summaries, recently created employees, and workflow activity |
| **New Onboarding** | `/desk/eo-request-form` | 9-step onboarding form (also switches to HR Review workspace when opened by HR) |
| **Requests** | `/desk/eo-requests` | Searchable, filterable, paginated list of onboarding requests |
| **ID Allocation** | `/desk/eo-id-allocation` | HR Manager CRUD for Employee ID series & immutable allocation logs |
| **HR Verification** | `/desk/eo-hr-verification` | Dedicated HR queue across Pending, In Progress, Clarification, Ready for Approval, and Rejected |
| **Documents** | `/desk/eo-documents` | Cross-request Google Drive document repository with preview & download |
| **Reports** | `/desk/eo-reports` | All 6 PRD Section 15 reports |
| **Settings** | `/desk/eo-settings` | System Manager configuration for Google Drive, FY policy, upload rules, declarations, and Redis cache |

---

## 2. Branch Manager / CRE Workflow

1. Open **New Onboarding** (`/desk/eo-request-form`).
2. Complete **Step 1 — Identification** (`Employee Name`, `Division`, `Company`, `Branch`, optional `Department`, `Designation`, `Employment Type`, `Date of Joining`) and click **Save Draft**.
   - If `Auto-allocate ID on Save` is enabled in Settings, your Employee ID (e.g. `10001`) and 6 Google Drive subfolders are created immediately.
   - Otherwise, status is **Employee ID Pending** — wait for HR Manager to allocate the ID.
3. Once Employee ID is allocated, fill:
   - **Step 2 — Personal** (DOB, Gender, Marital Status, Mobile, Email, Father's / Spouse's Name, Addresses, PIN)
   - **Step 3 — Employment** (Designation, Employment Type, DOJ, optional HRMS Onboarding Template)
   - **Step 4 — Salary & Exp** (Salary Offered, Annual CTC, Qualification, Experience)
   - **Step 5 — Statutory** (PF/ESIC toggles, UAN, ESIC, PAN, Aadhaar)
   - **Step 6 — Bank** (Bank Name, IFSC, Account Number)
   - **Step 7 — Declarations** (EN/HI/KN language, disclaimer acknowledgement, transfer consent, terms acceptance)
   - **Step 8 — Documents** (upload PDF/JPG/PNG files directly to Google Drive; use **Remove** on any `Pending`/`Failed` row or **Replace** on an already-uploaded file)
4. On **Step 9 — Review & Submit**, verify the checklist shows no errors and click **Submit for HR Verification**.
5. If HR returns the request with **Clarification Required**, read the remarks banner, update fields or replace documents, and resubmit.

> **Security note:** Branch users only see requests for their assigned `Company` and `Branch` (via Frappe `User Permission`) and cannot allocate IDs, approve requests, or view HR-only audit logs.

---

## 3. HR User Workflow

1. Open **HR Verification** (`/desk/eo-hr-verification`) and select a request under **Pending Review**.
2. Review all 7 panels inside the HR Review view:
   - Employee summary, Personal details, Employment & Salary, Statutory & Bank (PAN/Aadhaar/Bank masked), Document checklist, Declarations, and HR Decision.
3. For each uploaded document:
   - Click **Fetch Live Drive Metadata** to confirm the file exists in Google Drive.
   - Click **Preview** or **Download** (proxied securely through ERPNext).
   - Mark each row **Verified** or **Rejected** with optional remarks.
4. Choose an action:
   - **Return for Correction** — requires mandatory clarification remarks; notifies the Branch Manager/CRE.
   - **Mark Verified – Ready for Approval** — enabled once all required checks pass; hands off to HR Manager.

---

## 4. HR Manager Workflow

In addition to all HR User capabilities:
- **Allocate Employee ID:** Open any `Employee ID Pending` request and click **Allocate Employee ID** (or manage series under **ID Allocation** `/desk/eo-id-allocation`).
- **Reveal Sensitive Fields:** Click **Reveal** beside masked PAN, Aadhaar, or Bank Account when required (each reveal is audited in `Onboarding Approval Log`).
- **Approve & Create Employee:** On `Verified – Ready for Approval` requests, click **Approve & Create Employee**. ERPNext atomically creates the standard `Employee` master using the allocated ID (idempotent — double-clicking will never duplicate the Employee) and links any configured HRMS `Employee Onboarding` checklist.
- **Reject:** Requires a mandatory rejection reason; record is kept permanently for audit.
- **Reports:** Access all 6 reports including **Integration Error Report** under **Reports** (`/desk/eo-reports`).

---

## 5. Local Dev Test Accounts (Example Setup)

Test CRE, HR User, and HR Manager in separate browser profiles or Incognito windows using your own local passwords:

| Role | Example Email | Scope | Password |
| --- | --- | --- | --- |
| **CRE (Branch A)** | `cre.ae@example.local` | Assigned Company / Branch | `<set-locally>` |
| **CRE (Branch B)** | `cre.gokak@example.local` | Assigned Company / Branch | `<set-locally>` |
| **HR User** | `hr.user@example.local` | All companies/branches | `<set-locally>` |
| **HR Manager** | `hr.manager@example.local` | All companies/branches | `<set-locally>` |

> Never commit real passwords or reuse dev accounts in staging/production.
