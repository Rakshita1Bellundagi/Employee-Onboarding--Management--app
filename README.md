# Employee Onboarding App (`employee_onboarding_app`)

Custom **Employee Onboarding Management System** built on **Frappe `16.x` / ERPNext `16.x` / Frappe HR `16.x`** with zero core modifications and direct **Google Drive API v3** document storage (`MY_DRIVE` and `SHARED_DRIVE` modes).

---

## Key Features

- **5-Digit Atomic Employee ID Allocation** — Row-locked sequential IDs across divisions/companies (supports shared continuous counters across multiple companies/units, e.g., `40001`), collision checks against existing `Employee` records, and immutable `Employee ID Allocation Log`.
- **Direct 9-Step Onboarding Form** — Identification, Personal (with Mother's Name, conditional Spouse's Name, auto-calculated Age & `<18` block), Employment, Salary & Experience (Fresher vs. Experienced), Statutory (offline **UIDAI Verhoeff Aadhaar checksum** + Individual **PAN `'P'`** check), Bank (filtered dropdown + bank-prefix IFSC validation), Documents, Declarations (EN/HI/KN), and Review & Submit.
- **Mandatory Company Intro Video Gate** — Non-closable, non-skippable, unmutable **YouTube IFrame Player** modal after Step 7 (Documents) before Step 8 (Declarations), with built-in MP4 fallback and one-click URL swap for HR Manager / System Manager.
- **Direct Google Drive Storage** — `Root / FY / Company / Branch / [Department] / EmpID - Name / 6 subfolders` with zero permanent local ERPNext `File` rows, max-size caps (`200 KB` KYC/Photo, `100 KB` other docs), replaced-file versioning into `Archived/`, and authenticated inline preview/download proxying.
- **Dedicated HR Verification Workspace** — 7-panel single-screen review, PII masking with audited reveal, batch document verification save, return-for-correction with remarks, rejection with reason, and one-click idempotent `Employee` creation (preserving legacy `HR-EMP-*` naming).
- **6 Scoped Reports & Audit History** — Onboarding Status, Pending HR, Branch-wise, ID Allocation, Document Completion, and Integration Errors, plus dedicated `/desk/eo-history`.
- **Role & Branch Isolation** — Native Frappe `User Permission` (`Company`, `Branch`) enforced server-side on every API, query, and document stream.
- **Auto-Save, Draft Recovery & Redis Caching (`eo:*`)** — Database remains the permanent source of truth; Redis accelerates masters, dashboards, and Drive metadata.

---

## Prerequisites

| Requirement | Version / Notes |
| --- | --- |
| **Frappe** | `16.x` |
| **ERPNext** | `16.x` |
| **Frappe HR (`hrms`)** | `16.x` |
| **Python** | `>= 3.10` |
| **Database** | MariaDB (Frappe default) |
| **Redis** | Enabled (standard in Frappe Bench) for caching & background jobs |
| **Google Cloud Project** | Google Drive API v3 enabled (OAuth 2.0 or Service Account) |

Python dependencies (`google-api-python-client>=2.100`, `google-auth>=2.20`, `google-auth-oauthlib>=1.0`) are declared in `pyproject.toml` and installed automatically by `bench`.

---

## Full Step-by-Step Installation Guide

### Step 1: Back up your existing site *(recommended)*

```bash
cd /path/to/frappe-bench
bench --site <your-site> backup --with-files
```

*(Example: replace `<your-site>` with `mysite.localhost` or your production domain.)*

---

### Step 2: Download the app into your bench

```bash
cd /path/to/frappe-bench
bench get-app https://github.com/adithyam1432/ERPnext_employee_onboarding_app.git
```

If you want to verify dependencies were installed inside the bench virtualenv:

```bash
./env/bin/python -c "import googleapiclient, google.oauth2, google_auth_oauthlib; print('OK')"
```

---

### Step 3: Install the app on your site

Make sure `erpnext` and `hrms` are already installed on `<your-site>`, then run:

```bash
bench --site <your-site> install-app employee_onboarding_app
```

During installation, `install.py:ensure_setup()` runs idempotently and automatically:
- Creates the `Branch Manager` and `CRE` roles.
- Adds the required custom fields to the standard `Employee` DocType.
- Seeds default `Onboarding Division` and `Employee ID Allocation Series` records (5-digit format; safe to edit or deactivate for your own organization).
- Initializes `Employee Onboarding Settings` with default values (never overwrites existing values).

---

### Step 4: Run migrations, build assets & clear cache

```bash
bench --site <your-site> migrate
bench build --app employee_onboarding_app
bench --site <your-site> clear-cache
```

---

### Step 5: Verify background services & open the dashboard

Ensure Redis and at least one background worker are running (Drive folder tree creation and `Archived/` moves run asynchronously via `frappe.enqueue`):

```bash
# In production (supervisor)
bench restart

# In local dev
bench start
```

Now open your browser and sign in as **Administrator** or **System Manager**:

```text
http://<your-site>:8000/desk/eo-dashboard
```

---

### Step 6: Configure Google Drive API v3 (`/desk/eo-settings`)

All Google secrets are stored server-side in encrypted `Password` fields on **`Employee Onboarding Settings`**. **Never** commit credentials to Git or put them in JavaScript.

First, in [Google Cloud Console](https://console.cloud.google.com/):
1. Create or open a Google Cloud project.
2. Enable **Google Drive API** (APIs & Services → Library).
3. Create a root folder in Google Drive (e.g., `Employee Records`) and copy its **Folder ID** from the browser URL (`https://drive.google.com/drive/folders/<FOLDER_ID>`).

Then choose **one** storage mode:

#### Option A — Personal / Pilot (`MY_DRIVE` with OAuth 2.0)
1. In Google Cloud Console → **APIs & Services → Credentials**, create an **OAuth 2.0 Client ID** (Web application or Desktop) and add redirect URI `https://developers.google.com/oauthplayground` if generating a refresh token via OAuth Playground.
2. Generate a **Refresh Token** with scope `https://www.googleapis.com/auth/drive`.
3. Open `/desk/eo-settings` and set:
   - **Enable Google Drive Storage:** Checked
   - **Storage Mode:** `MY_DRIVE`
   - **Auth Mode:** `OAuth 2.0`
   - **OAuth Client ID:** `<your-client-id>`
   - **OAuth Client Secret:** `<your-client-secret>`
   - **OAuth Refresh Token:** `<your-refresh-token>`
   - **Root Folder Name:** `Employee Records` (or your folder name)
   - **Root Folder ID:** `<your-root-folder-id>`
4. Click **Save**, then click **Test Drive Connection** and verify the status turns green/connected.

#### Option B — Production / Company Workspace (`SHARED_DRIVE` with Service Account)
1. Create a company-controlled **Google Workspace Shared Drive** and note its **Shared Drive ID**.
2. Create a **Service Account**, download its JSON key, and share the **Shared Drive** (or root folder) with the service account email as **Content Manager** (or Manager).
3. Provide the key in either of two ways:
   - **In Desk (recommended for Frappe Cloud):** Open `/desk/eo-settings` → set **Storage Mode** = `SHARED_DRIVE`, **Auth Mode** = `Service Account`, paste the JSON into **Service Account JSON**, enter **Shared Drive ID** and **Root Folder ID**.
   - **In `site_config.json` (self-hosted servers):** Set `"eo_drive_service_account_path": "/secure/path/to/sa-key.json"` (or `"eo_drive_service_account_json"`).
4. Click **Save**, then click **Test Drive Connection**.

> **Security:** Keep the root folder private — never enable "Anyone with the link" sharing. All previews and downloads are proxied securely through Frappe permission checks.

---

### Step 7: Configure Intro Video, FY, Upload Rules & Declarations (`/desk/eo-settings`)

While in `/desk/eo-settings`, review and save:
- **Company Intro Video (YouTube URL):** Paste any YouTube video URL (e.g., `https://youtu.be/<VIDEO_ID>`). HR Managers and System Managers can also swap it anytime using **Change Intro Video** on `/desk/eo-hr-verification`. Leave blank to use the built-in MP4 fallback.
- **Financial Year Start Month:** Default `4` (April–March).
- **Allowed Extensions:** Default `pdf,jpg,jpeg,png`.
- **Experience Document Threshold (Years):** Default `1` (requests Experience/Relieving Letter & Salary Slips when experience exceeds threshold).
- **Auto-allocate Employee ID on Request Save:** Toggle ON if IDs should auto-allocate on Step 1 save instead of waiting for HR.
- **Declaration Version & Texts (EN / HI / KN):** Replace `v1.0-DRAFT` with your legal/HR-approved wording.
- **Default HRMS Onboarding Template** *(optional)*: Link an existing HRMS `Employee Onboarding Template` if you want checklists triggered automatically after Employee creation.

---

### Step 8: Configure Companies, Branches, Divisions & ID Series (`/desk/eo-id-allocation`)

1. Open `/desk/eo-id-allocation` as **HR Manager** or **System Manager**.
2. Customize, create, or deactivate **Onboarding Division** and **Employee ID Allocation Series** rows to match your organization's `Company` and `Branch` records.
   - Each series generates **strictly 5-digit Employee IDs** (e.g., prefix `1` + padding `4` → `10001`, prefix `14` + padding `3` → `14001`).
   - Multiple divisions can link to the **same** `id_series` to share one continuous locked counter across companies/units.
3. Ensure your `Employee ID` counter is set higher than any existing numeric ID in your `Employee` table (the allocator also checks the live DB automatically to prevent collisions).

---

### Step 9: Create Users, Assign Roles & Set Branch Permissions

Assign roles under **User** (`/desk/user`):

| Role | Access Scope |
| --- | --- |
| **`CRE`** | Create/edit draft onboarding requests, upload docs, respond to clarifications, submit (restricted to assigned Company/Branch). |
| **`Branch Manager`** | Same core branch scope as `CRE` for managing branch onboarding requests. |
| **`HR User`** | Review requests, preview/download docs securely, verify docs, return for correction. |
| **`HR Manager`** | All HR User capabilities + allocate Employee IDs, reveal masked PII (audited), approve & create `Employee`, reject, view all reports & audit logs, change intro video URL. |
| **`System Manager`** | App configuration (`/desk/eo-settings`), ID series setup, integration error logs. |

For every **`CRE`** or **`Branch Manager`** user, restrict access via **User Permission** (`/desk/user-permission`):
1. **Allow:** `Company` → **For Value:** `<Assigned Company>`
2. **Allow:** `Branch` → **For Value:** `<Assigned Branch>` *(repeat if a user manages multiple branches)*

---

### Step 10: Populate Standard Masters

Before users start creating onboarding requests, make sure your site has:
- **Companies** (`/desk/company`)
- **Branches** (`/desk/branch`)
- **Departments** (`/desk/department`, optional)
- **Designations** (`/desk/designation`) — required in Step 1 of the onboarding form

---

### Step 11: Run Automated Tests *(optional but recommended)*

```bash
bench --site <your-site> run-tests --app employee_onboarding_app
```

Expected result: all **28 tests** pass (`OK`).

---

## Frappe Cloud Installation

1. In **Frappe Cloud Dashboard → Bench Groups → Apps → Add App**, connect `https://github.com/adithyam1432/ERPnext_employee_onboarding_app` on branch `main`.
2. Deploy the bench update and install **`employee_onboarding_app`** onto your **staging site** first.
3. Complete **Steps 6–10** above directly through the browser UI (no SSH or environment variables required).
4. Once UAT passes on staging, repeat on production after taking a backup.

---

## Updating to a New Version

```bash
cd /path/to/frappe-bench/apps/employee_onboarding_app
git pull origin main

cd /path/to/frappe-bench
bench --site <your-site> migrate
bench build --app employee_onboarding_app
bench --site <your-site> clear-cache
bench restart
```

---

## Desk Pages

| Route | Purpose |
| --- | --- |
| `/desk/eo-dashboard` | Role-scoped KPI dashboard, action queue & activity |
| `/desk/eo-request-form` | 9-step onboarding form & HR Review view |
| `/desk/eo-requests` | Paginated request directory with live filters |
| `/desk/eo-id-allocation` | Employee ID series CRUD & allocation history |
| `/desk/eo-hr-verification` | HR verification queue & Change Intro Video action |
| `/desk/eo-documents` | Cross-request Google Drive document repository |
| `/desk/eo-history` | Onboarding audit & activity history |
| `/desk/eo-reports` | 6 scoped PRD reports |
| `/desk/eo-settings` | Google Drive, intro video, FY, upload rules, declarations & cache controls |

---

## Troubleshooting

| Issue | Fix |
| --- | --- |
| **Blank screen or old UI after updating** | Run `bench build --app employee_onboarding_app && bench --site <site> clear-cache` and hard-refresh the browser (`Ctrl+Shift+R`). |
| **`OAuth / Auth` or `invalid_grant` on Drive test** | Re-generate your Google OAuth Refresh Token with scope `https://www.googleapis.com/auth/drive` and update `/desk/eo-settings`. Note: Google Cloud apps in *Testing* mode expire refresh tokens after 7 days — publish the OAuth consent screen or use a Service Account in production. |
| **`Folder Error` / `404` on Drive test** | Confirm **Root Folder ID** is the ID only (not the full URL) and that your OAuth user / Service Account has write access to it. |
| **Drive folders not created after allocating ID** | Ensure `bench worker` (background queue) is running (`bench start` in dev or `bench restart` in production). |
| **Branch user sees `403` or wrong requests** | Check their `User Permission` rows for **both** `Company` and `Branch` in `/desk/user-permission`, then click the Refresh icon in the app navbar. |
| **No Designations in Step 1 dropdown** | Add records under `/desk/designation` first. |

---

## Additional Documentation

- [Discovery Report](docs/DISCOVERY_REPORT.md)
- [Architecture Guide](docs/ARCHITECTURE.md)
- [Field Mapping](docs/FIELD_MAPPING.md)
- [API Reference](docs/API_DOCS.md)
- [User Guide (Branch / CRE / HR)](docs/USER_GUIDE.md)
- [Deployment & Frappe Cloud Guide](docs/DEPLOYMENT_GUIDE.md)
- [Test Report](docs/TEST_REPORT.md)
- [Security Review](docs/SECURITY_REVIEW.md)

## License

MIT
