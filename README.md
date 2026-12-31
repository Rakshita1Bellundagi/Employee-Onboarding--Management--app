# Employee Onboarding App (`employee_onboarding_app`)

Custom **Anusharan Group Employee Onboarding Management System** built on **Frappe `16.x` / ERPNext `16.x` / Frappe HR `16.x`** with zero core modifications and direct **Google Drive API v3** document storage (`MY_DRIVE` and `SHARED_DRIVE` modes).

## Key Features

- **Atomic Employee ID Allocation** across all 10 divisions (`10001..90001`, `14001`, `26001`) with row-locked collision checking and immutable `Employee ID Allocation Log`.
- **Direct ERPNext Onboarding Form (9 steps)** covering Identification, Personal, Employment, Salary & Experience, Statutory, Bank, Declarations (EN/HI/KN), Documents, and Review & Submit.
- **Direct Google Drive Storage** (`Root / FY / Company / Branch / [Department] / EmpID - Name / 6 subfolders`) with zero permanent local ERPNext `File` rows, idempotent uploads, and authenticated inline preview/download proxying.
- **Dedicated HR Verification & Document Management Workspaces** with 7-panel review, PII masking, audited reveal, return-for-correction, rejection, and one-click idempotent `Employee` creation (preserving legacy `HR-EMP-*` naming).
- **6 Scoped Reports** (Onboarding Status, Pending HR, Branch-wise, ID Allocation, Document Completion, Integration Errors).
- **Role & Branch Isolation** using native Frappe `User Permission` (`Company`, `Branch`) and server-side RBAC.
- **Redis Caching (`eo:*`)** for masters, dashboards, Drive folder IDs, and metadata.

## Desk Pages

- `/desk/eo-dashboard` — Role-scoped KPI dashboard & activity
- `/desk/eo-request-form` — 9-step onboarding form & HR Review view
- `/desk/eo-requests` — Paginated request directory
- `/desk/eo-id-allocation` — Employee ID series CRUD & allocation history
- `/desk/eo-hr-verification` — HR verification queue
- `/desk/eo-documents` — Cross-request Drive document repository
- `/desk/eo-history` — Onboarding audit & activity history
- `/desk/eo-reports` — 6 PRD Section 15 reports
- `/desk/eo-settings` — Google Drive, YouTube intro video, FY, upload rules, declarations, cache controls

## Installation & Setup (Any ERPNext v16 Site)

```bash
bench get-app https://github.com/adithyam1432/ERPnext_employee_onboarding_app.git
bench --site <site> install-app employee_onboarding_app
bench --site <site> migrate
bench --site <site> clear-cache
bench build --app employee_onboarding_app
```

After installing:
1. Open `/desk/eo-settings` as **System Manager** or **HR Manager** to configure:
   - Google Drive OAuth 2.0 credentials (or Service Account for Shared Drive), Root Folder ID, and storage mode (`MY_DRIVE` / `SHARED_DRIVE`)
   - Mandatory YouTube Intro Video URL (can be changed anytime from `/desk/eo-settings` or `/desk/eo-hr-verification`)
   - Financial Year dates, upload size limits, and HR-approved declaration texts (EN / HI / KN)
2. Open `/desk/eo-id-allocation` to configure your Company/Division 5-digit Employee ID series.
3. Assign `Branch Manager` / `CRE` roles and Frappe `User Permission` records (`Company`, `Branch`) to branch users.

## Testing

```bash
# Run automated integration test suite (28 tests)
bench --site <site> run-tests --app employee_onboarding_app
```

Dependencies (`google-api-python-client`, `google-auth`, `google-auth-oauthlib`) are declared in `pyproject.toml`.

## Documentation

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
