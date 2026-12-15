app_name = "leadscraper"
app_title = "Lead Scraper"
app_publisher = "Web-SEO-Consulting"
app_description = "Google Places Lead Scraper fuer Frappe CRM"
app_email = "christian@familie-saeum.de"
app_license = "agpl-3.0"

# Send non-GET requests for this app's endpoints as native `application/json`
# bodies instead of form-encoded, per-key JSON-stringified values.
use_json_request_body = True

# Apps
# ------------------

# CRM Lead (target doctype for imported leads) is defined in the crm app.
required_apps = ["crm"]

# Fixtures
# ------------------
# Custom Fields on CRM Lead for data that has no matching standard field
# (google_maps_url/rating, address parts) - see leadscraper/fixtures/custom_field.json
fixtures = [
	{
		"doctype": "Custom Field",
		"filters": [
			["dt", "=", "CRM Lead"],
			[
				"fieldname",
				"in",
				[
					"custom_google_places_section",
					"custom_google_maps_url",
					"custom_google_rating",
					"custom_address",
					"custom_city",
					"custom_country",
					"custom_google_place_id",
				],
			],
		],
	}
]

# Each item in the list will be shown as an app in the apps page
# add_to_apps_screen = [
# 	{
# 		"name": "leadscraper",
# 		"logo": "/assets/leadscraper/logo.png",
# 		"title": "Lead Scraper",
# 		"route": "/leadscraper",
# 		"has_permission": "leadscraper.api.permission.has_app_permission",
# 	}
# ]

# Companion apps that extend a host app (instead of taking their own apps-screen icon) can pin
# their workspaces into the host app's workspace dock (rail) with this hook. Declaring it keeps
# the app off the apps screen, so it takes precedence over any add_to_apps_screen above. Who can
# see a pinned workspace is controlled by that workspace's own Roles table.
# add_to_workspace_dock = [
# 	{
# 		"app": "erpnext",
# 		"workspace": "My Workspace",
# 	}
# ]

# Includes in <head>
# ------------------

# include js, css files in header of desk.html
# app_include_css = "/assets/leadscraper/css/leadscraper.css"
# app_include_js = "/assets/leadscraper/js/leadscraper.js"

# include js, css files in header of web template
# web_include_css = "/assets/leadscraper/css/leadscraper.css"
# web_include_js = "/assets/leadscraper/js/leadscraper.js"

# include custom scss in every website theme (without file extension ".scss")
# website_theme_scss = "leadscraper/public/scss/website"

# include js, css files in header of web form
# webform_include_js = {"doctype": "public/js/doctype.js"}
# webform_include_css = {"doctype": "public/css/doctype.css"}

# include js in page
# page_js = {"page" : "public/js/file.js"}

# include js in doctype views
# doctype_js = {"doctype" : "public/js/doctype.js"}
# doctype_list_js = {"doctype" : "public/js/doctype_list.js"}
# doctype_tree_js = {"doctype" : "public/js/doctype_tree.js"}
# doctype_calendar_js = {"doctype" : "public/js/doctype_calendar.js"}

# Svg Icons
# ------------------
# include app icons in desk
# app_include_icons = "leadscraper/public/icons.svg"

# Home Pages
# ----------

# application home page (will override Website Settings)
# home_page = "login"

# website user home page (by Role)
# role_home_page = {
# 	"Role": "home_page"
# }

# Generators
# ----------

# automatically create page for each record of this doctype
# website_generators = ["Web Page"]

# automatically load and sync documents of this doctype from downstream apps
# importable_doctypes = [doctype_1]

# Jinja
# ----------

# add methods and filters to jinja environment
# jinja = {
# 	"methods": "leadscraper.utils.jinja_methods",
# 	"filters": "leadscraper.utils.jinja_filters"
# }

# Installation
# ------------

# before_install = "leadscraper.install.before_install"
# after_install = "leadscraper.install.after_install"

# Uninstallation
# ------------

# before_uninstall = "leadscraper.uninstall.before_uninstall"
# after_uninstall = "leadscraper.uninstall.after_uninstall"

# Integration Setup
# ------------------
# To set up dependencies/integrations with other apps
# Name of the app being installed is passed as an argument

# before_app_install = "leadscraper.utils.before_app_install"
# after_app_install = "leadscraper.utils.after_app_install"

# Integration Cleanup
# -------------------
# To clean up dependencies/integrations with other apps
# Name of the app being uninstalled is passed as an argument

# before_app_uninstall = "leadscraper.utils.before_app_uninstall"
# after_app_uninstall = "leadscraper.utils.after_app_uninstall"

# Build
# ------------------
# To hook into the build process

# after_build = "leadscraper.build.after_build"

# Desk Notifications
# ------------------
# See frappe.core.notifications.get_notification_config

# notification_config = "leadscraper.notifications.get_notification_config"

# Permissions
# -----------
# Permissions evaluated in scripted ways

# permission_query_conditions = {
# 	"Event": "frappe.desk.doctype.event.event.get_permission_query_conditions",
# }
#
# has_permission = {
# 	"Event": "frappe.desk.doctype.event.event.has_permission",
# }

# Document Events
# ---------------
# Hook on document methods and events

# Frappe CRM's own Lead-to-Deal conversion creates a CRM Organization but never
# carries an address over. This hook links back to the Address we created for
# the source CRM Lead (see crm_lead_sync.py::create_lead_address()), so the
# address collected at the Interessenten stage survives the manual Convert-to-
# Deal step instead of being silently dropped.
doc_events = {
	"CRM Organization": {
		"after_insert": "leadscraper.lead_scraper.crm_lead_sync.link_organization_address",
	}
}

# Scheduled Tasks
# ---------------

scheduler_events = {
	"daily": [
		"leadscraper.lead_scraper.jobs.run_due_jobs",
	],
}

# Further scheduler slots (unused):
# scheduler_events = {
# 	"all": [
# 		"leadscraper.tasks.all"
# 	],
# 	"daily": [
# 		"leadscraper.tasks.daily"
# 	],
# 	"hourly": [
# 		"leadscraper.tasks.hourly"
# 	],
# 	"weekly": [
# 		"leadscraper.tasks.weekly"
# 	],
# 	"monthly": [
# 		"leadscraper.tasks.monthly"
# 	],
# }

# Testing
# -------

# before_tests = "leadscraper.install.before_tests"

# Commands
# --------
# `bench leadscraper-search|leadscraper-import|leadscraper-run` - see leadscraper/commands.py
# (bench discovers this via the module name "leadscraper.commands" directly,
# this hook entry is just documentation-by-convention.)
commands = "leadscraper.commands"

# Extend DocType Class
# ------------------------------
#
# Specify custom mixins to extend the standard doctype controller.
# extend_doctype_class = {
# 	"Task": "leadscraper.custom.task.CustomTaskMixin"
# }

# Overriding Methods
# ------------------------------
#
# override_whitelisted_methods = {
# 	"frappe.desk.doctype.event.event.get_events": "leadscraper.event.get_events"
# }
#
# each overriding function accepts a `data` argument;
# generated from the base implementation of the doctype dashboard,
# along with any modifications made in other Frappe apps
# override_doctype_dashboards = {
# 	"Task": "leadscraper.task.get_dashboard_data"
# }

# exempt linked doctypes from being automatically cancelled
#
# auto_cancel_exempted_doctypes = ["Auto Repeat"]

# Ignore links to specified DocTypes when deleting documents
# -----------------------------------------------------------

# ignore_links_on_delete = ["Communication", "ToDo"]

# Request Events
# ----------------
# before_request = ["leadscraper.utils.before_request"]
# after_request = ["leadscraper.utils.after_request"]

# Job Events
# ----------
# before_job = ["leadscraper.utils.before_job"]
# after_job = ["leadscraper.utils.after_job"]

# after_file_upload = ["leadscraper.utils.after_file_upload"]

# User Data Protection
# --------------------

# user_data_fields = [
# 	{
# 		"doctype": "{doctype_1}",
# 		"filter_by": "{filter_by}",
# 		"redact_fields": ["{field_1}", "{field_2}"],
# 		"partial": 1,
# 	},
# 	{
# 		"doctype": "{doctype_2}",
# 		"filter_by": "{filter_by}",
# 		"partial": 1,
# 	},
# 	{
# 		"doctype": "{doctype_3}",
# 		"strict": False,
# 	},
# 	{
# 		"doctype": "{doctype_4}"
# 	}
# ]

# Authentication and authorization
# --------------------------------

# auth_hooks = [
# 	"leadscraper.auth.validate"
# ]

# Automatically update python controller files with type annotations for this app.
export_python_type_annotations = True

# Require all whitelisted methods to have type annotations
require_type_annotated_api_methods = True

# default_log_clearing_doctypes = {
# 	"Logging DocType Name": 30  # days to retain logs
# }

# Translation
# ------------
# List of apps whose translatable strings should be excluded from this app's translations.
# ignore_translatable_strings_from = []
