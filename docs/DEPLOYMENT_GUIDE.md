# Deployment, Frappe Cloud & Operations Guide

> **App:** `employee_onboarding_app`  
> **Target Environment:** Anusharan ERPNext on Frappe Cloud (staging first, then production)

---

## 1. Pre-Deployment Checklist

1. **Test on staging first** — never install or migrate directly on live production.
2. **Take a verified backup** (`bench --site <site> backup --with-files` or Frappe Cloud Dashboard → Backups → Take Backup).
3. Confirm installed versions match `version-16` compatibility (`Frappe 16.x`, `ERPNext 16.x`, `HRMS 16.x`).
4. Confirm Python dependencies in `pyproject.toml`: `google-api-python-client`, `google-auth`, `google-auth-oauthlib` (no OS-level packages needed).
5. Confirm HR has populated real `Designation` records before rollout (dev site has only `IT intern`).
6. Confirm legal/HR-approved declaration texts for **English**, **Hindi**, and **Kannada** to replace `v1.0-DRAFT`.
7. Remove or disable local dev test users (`cre.ae`, `cre.gokak`, `hr.user`, `hr.manager`).

---

## 2. Frappe Cloud Custom App Installation

1. Push `employee_onboarding_app` to a private Git repository accessible by Frappe Cloud.
2. In **Frappe Cloud Dashboard → Bench Groups → Apps → Add App**, connect the repository and branch.
3. Deploy the bench update and install `employee_onboarding_app` onto the **staging site**.
4. Frappe Cloud automatically runs `after_install` / `after_migrate` (`install.py:ensure_setup()`), which idempotently:
   - Creates `Branch Manager` and `CRE` roles.
   - Creates the 13 `Custom Field`s on `Employee`.
   - Seeds the 10 `Onboarding Division` + `Employee ID Allocation Series` rows (4 active, 6 inactive until parent `Company` is mapped).
   - Initializes default `Employee Onboarding Settings` (without overwriting existing values).

> On local bench:
> ```bash
> bench --site anusharan.localhost migrate
> bench --site anusharan.localhost clear-cache
> ```

---

## 3. Google Drive Credential Configuration (No Env Vars or SSH Required)

All secrets are stored server-side in encrypted `Password` fields on **`Employee Onboarding Settings`** (`/desk/eo-settings`), which works identically on local dev and Frappe Cloud.

### Mode A: `MY_DRIVE` (Current Development / Pilot — OAuth 2.0)
1. Enable **Google Drive API v3** in the existing Google Cloud project.
2. Create or verify the OAuth 2.0 Client ID, Client Secret, and Refresh Token (scope: `https://www.googleapis.com/auth/drive`).
3. Create root folder `Anusharan Employee Records` in My Drive and copy its Folder ID.
4. Open `/desk/eo-settings` as **System Manager**:
   - **Drive Enabled:** Checked
   - **Storage Mode:** `MY_DRIVE`
   - **Auth Mode:** `OAuth 2.0`
   - Enter `OAuth Client ID`, `OAuth Client Secret`, `OAuth Refresh Token`, and `Root Folder ID`.
5. Click **Save** and **Test Drive Connection** → verify status reports connected.

### Mode B: `SHARED_DRIVE` (Future Production — Company Workspace)
1. Create a company-controlled **Google Workspace Shared Drive** and configure membership.
2. Provision a Service Account (or org-controlled OAuth identity) with access to the Shared Drive.
3. Migrate existing employee folders/files from My Drive into the Shared Drive, keeping a mapping of old-to-new Drive IDs until verified.
4. In `/desk/eo-settings`:
   - **Storage Mode:** `SHARED_DRIVE`
   - Enter **Shared Drive ID** and new **Root Folder ID**.
   - Provide **Service Account JSON** (or new OAuth credentials).
5. Run **Test Drive Connection** and verify preview/download of a migrated document before retiring My Drive copies.

> **Never** commit Client Secret, Refresh Token, Access Token, or Service Account JSON to Git, docs, screenshots, or chat logs.

---

## 4. Role & Branch Permission Setup

1. For each Branch Manager / CRE user:
   - Assign role `Branch Manager` or `CRE` (`User` record).
   - Create `User Permission` records for `Allow = Company` and `Allow = Branch`.
2. For HR reviewers:
   - Assign role `HR User` (verify & return) or `HR Manager` (ID allocation, approve, reject, reveal PII, integration logs).
3. Activate remaining divisions in `/desk/eo-id-allocation` after assigning each division's parent `Company`:
   - `Honda` (`3` → `30001`), `NMPL and Premia` (`4` → `40001`), `Renault` (`6` → `60001`), `Goa` (`9` → `90001`), `Agadi Global` (`14` → `14001`), `Ashra Safety` (`26` → `26001`).

---

## 5. Staging UAT Checklist

- [ ] Branch user creates draft, saves, and cannot access another branch's request (`403`).
- [ ] Branch user cannot allocate ID, approve, reject, or open Settings/Integration Errors (`403`).
- [ ] HR Manager allocates ID; Google Drive creates `Root / FY / Company / Branch / [Department] / EmpID - Name` + 6 subfolders.
- [ ] Duplicate allocation prevented across concurrent requests and existing `Employee` IDs.
- [ ] Uploading PDF/JPG/PNG succeeds with `0` local `File` rows; invalid/oversized files rejected.
- [ ] Preview & download work for authorized users and return `403` for unauthorized users.
- [ ] Return-for-correction → resubmit → HR verify → Approve & Create Employee succeeds idempotently.
- [ ] All 6 reports under `/desk/eo-reports` load scoped data.
- [ ] Legacy manual `Employee` creation still uses `HR-EMP-*`.

---

## 6. Backup & Rollback Procedure

- **Pre-change backup:** Always capture a database backup before migrating.
- **Code rollback:** On Frappe Cloud, revert the app branch to the previous commit and redeploy the bench.
- **Data rollback:** Restore the pre-migration backup snapshot if schema rollback is required. Note that Google Drive files are never auto-deleted by ERPNext and remain intact in Drive.
- **Cache reset:** Run **Clear Cache** in `/desk/eo-settings` (or `bench --site <site> clear-cache`) if stale UI or dashboard counts appear.
