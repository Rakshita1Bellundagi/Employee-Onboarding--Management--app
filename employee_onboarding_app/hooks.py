app_name = "employee_onboarding_app"
app_title = "Employee Onboarding"
app_publisher = "Adithya"
app_description = "Anusharan Group Employee Onboarding Management System"
app_email = "adithyam.mca@gmail.com"
app_license = "mit"

required_apps = ["frappe", "erpnext", "hrms"]
app_home = "/desk/eo-dashboard"

add_to_apps_screen = [
	{
		"name": app_name,
		"logo": "/assets/employee_onboarding_app/images/onboarding-logo.svg",
		"title": app_title,
		"route": app_home,
		"setup_wizard_text": "Direct ERPNext employee onboarding with Google Drive document storage.",
		"has_permission": "employee_onboarding_app.employee_onboarding.services.permission_service.has_any_access",
		"sequence_id": 4,
	}
]

app_include_css = ["/assets/employee_onboarding_app/css/employee_onboarding.css?v=37"]
app_include_js = ["/assets/employee_onboarding_app/js/employee_onboarding.js?v=37"]

awesomebar_search = ["employee_onboarding_app.employee_onboarding.services.search_service.awesomebar_results"]

after_install = "employee_onboarding_app.install.after_install"
after_migrate = "employee_onboarding_app.install.after_migrate"

extend_doctype_class = {
	"Employee": "employee_onboarding_app.overrides.employee.OnboardingEmployeeMixin",
}

permission_query_conditions = {
	"Employee Onboarding Request": "employee_onboarding_app.employee_onboarding.services.permission_service.get_request_permission_query_conditions",
	"Employee ID Allocation Log": "employee_onboarding_app.employee_onboarding.services.permission_service.get_hr_log_query_conditions",
	"Onboarding Approval Log": "employee_onboarding_app.employee_onboarding.services.permission_service.get_hr_log_query_conditions",
	"Onboarding Integration Log": "employee_onboarding_app.employee_onboarding.services.permission_service.get_integration_log_query_conditions",
}

has_permission = {
	"Employee Onboarding Request": "employee_onboarding_app.employee_onboarding.services.permission_service.has_request_permission",
	"Employee ID Allocation Log": "employee_onboarding_app.employee_onboarding.services.permission_service.has_hr_log_permission",
	"Onboarding Approval Log": "employee_onboarding_app.employee_onboarding.services.permission_service.has_hr_log_permission",
	"Onboarding Integration Log": "employee_onboarding_app.employee_onboarding.services.permission_service.has_integration_log_permission",
}

doc_events = {
	"Employee Onboarding Request": {
		"on_update": "employee_onboarding_app.employee_onboarding.services.cache_service.on_request_change",
		"on_trash": "employee_onboarding_app.employee_onboarding.services.cache_service.on_request_change",
	},
	"Employee Onboarding Settings": {
		"on_update": "employee_onboarding_app.employee_onboarding.services.cache_service.on_settings_change",
	},
	"Onboarding Division": {
		"on_update": "employee_onboarding_app.employee_onboarding.services.cache_service.on_master_change",
		"on_trash": "employee_onboarding_app.employee_onboarding.services.cache_service.on_master_change",
	},
	"Employee ID Allocation Series": {
		"on_update": "employee_onboarding_app.employee_onboarding.services.cache_service.on_master_change",
		"on_trash": "employee_onboarding_app.employee_onboarding.services.cache_service.on_master_change",
	},
	"Company": {"on_update": "employee_onboarding_app.employee_onboarding.services.cache_service.on_master_change"},
	"Branch": {"on_update": "employee_onboarding_app.employee_onboarding.services.cache_service.on_master_change"},
	"Department": {"on_update": "employee_onboarding_app.employee_onboarding.services.cache_service.on_master_change"},
	"Designation": {"on_update": "employee_onboarding_app.employee_onboarding.services.cache_service.on_master_change"},
	"User Permission": {
		"on_update": "employee_onboarding_app.employee_onboarding.services.cache_service.on_master_change",
		"on_trash": "employee_onboarding_app.employee_onboarding.services.cache_service.on_master_change",
	},
}

ignore_links_on_delete = [
	"Employee ID Allocation Log",
	"Onboarding Approval Log",
	"Onboarding Integration Log",
]

export_python_type_annotations = True
