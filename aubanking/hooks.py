app_name = "aubanking"
app_title = "AU Banking"
app_publisher = "Aman Upadhayay"
app_description = "Bank API integrations for ERPNext (ICICI statement sync)"
app_email = "amanupadhayay2906@gmail.com"
app_license = "mit"

# Apps
# ------------------

# required_apps = []

# Each item in the list will be shown as an app in the apps page
# add_to_apps_screen = [
# 	{
# 		"name": "aubanking",
# 		"logo": "/assets/aubanking/logo.png",
# 		"title": "AU Banking",
# 		"route": "/aubanking",
# 		"has_permission": "aubanking.api.permission.has_app_permission",
# 	}
# ]

# The dock, the rail down the left of the desk, is a document rather than a hook. Author it in
# Manage Dock on a developer-mode site and press Export to App, and it is written to
# `aubanking/dock/aubanking/aubanking.json` for git to carry. An app that ships none has no
# rail: its sidebar gets a switcher in the header instead.
#
# A companion app, one that extends a host app rather than standing on its own, says so with
# `mount_on` on that same record, and its entries are appended to the host's rail. Mounting keeps
# the companion off the apps screen, so it takes precedence over any add_to_apps_screen above.

# Includes in <head>
# ------------------

# include js, css files in header of desk.html
# app_include_css = "/assets/aubanking/css/aubanking.css"
# app_include_js = "/assets/aubanking/js/aubanking.js"

# include js, css files in header of web template
# web_include_css = "/assets/aubanking/css/aubanking.css"
# web_include_js = "/assets/aubanking/js/aubanking.js"

# include custom scss in every website theme (without file extension ".scss")
# website_theme_scss = "aubanking/public/scss/website"

# include js, css files in header of web form
# webform_include_js = {"doctype": "public/js/doctype.js"}
# webform_include_css = {"doctype": "public/css/doctype.css"}

# include js in page
# page_js = {"page" : "public/js/file.js"}

# include js in doctype views
# doctype_js = {"doctype" : "public/js/doctype.js"}
# doctype_list_js = {"doctype" : "public/js/doctype_list.js"}
# doctype_kanban_js = {"doctype" : "public/js/doctype_kanban.js"}
# doctype_tree_js = {"doctype" : "public/js/doctype_tree.js"}
# doctype_calendar_js = {"doctype" : "public/js/doctype_calendar.js"}

# Svg Icons
# ------------------
# include app icons in desk
# app_include_icons = "aubanking/public/icons.svg"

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
# 	"methods": "aubanking.utils.jinja_methods",
# 	"filters": "aubanking.utils.jinja_filters"
# }

# Installation
# ------------

# before_install = "aubanking.install.before_install"
after_install = "aubanking.install.setup_custom_fields"
after_migrate = "aubanking.install.setup_custom_fields"

# Uninstallation
# ------------

# before_uninstall = "aubanking.uninstall.before_uninstall"
# after_uninstall = "aubanking.uninstall.after_uninstall"

# Integration Setup
# ------------------
# To set up dependencies/integrations with other apps
# Name of the app being installed is passed as an argument

# before_app_install = "aubanking.utils.before_app_install"
# after_app_install = "aubanking.utils.after_app_install"

# Integration Cleanup
# -------------------
# To clean up dependencies/integrations with other apps
# Name of the app being uninstalled is passed as an argument

# before_app_uninstall = "aubanking.utils.before_app_uninstall"
# after_app_uninstall = "aubanking.utils.after_app_uninstall"

# Build
# ------------------
# To hook into the build process

# after_build = "aubanking.build.after_build"

# Desk Notifications
# ------------------
# See frappe.core.notifications.get_notification_config

# notification_config = "aubanking.notifications.get_notification_config"

# Awesome Bar
# -----------
# Extra search results: list of dicts with label, description, route, index.
# route: ["List", "ToDo"], "/desk/docs/some/page", or "https://example.com"
# awesomebar_search = ["aubanking.search.awesomebar_results"]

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

# doc_events = {
# 	"*": {
# 		"on_update": "method",
# 		"on_cancel": "method",
# 		"on_trash": "method"
# 	}
# }

# Scheduled Tasks
# ---------------

# scheduler_events = {
# 	"all": [
# 		"aubanking.tasks.all"
# 	],
# 	"daily": [
# 		"aubanking.tasks.daily"
# 	],
# 	"hourly": [
# 		"aubanking.tasks.hourly"
# 	],
# 	"weekly": [
# 		"aubanking.tasks.weekly"
# 	],
# 	"monthly": [
# 		"aubanking.tasks.monthly"
# 	],
# }

# Testing
# -------

# before_tests = "aubanking.install.before_tests"

# Extend DocType Class
# ------------------------------
#
# Specify custom mixins to extend the standard doctype controller.
extend_doctype_class = {
	"ICICI Connector": "aubanking.overrides.icici_connector.ICICIConnectorMixin",
}

# Overriding Methods
# ------------------------------
#
# override_whitelisted_methods = {
# 	"frappe.desk.doctype.event.event.get_events": "aubanking.event.get_events"
# }
#
# each overriding function accepts a `data` argument;
# generated from the base implementation of the doctype dashboard,
# along with any modifications made in other Frappe apps
# override_doctype_dashboards = {
# 	"Task": "aubanking.task.get_dashboard_data"
# }

# exempt linked doctypes from being automatically cancelled
#
# auto_cancel_exempted_doctypes = ["Auto Repeat"]

# Ignore links to specified DocTypes when deleting documents
# -----------------------------------------------------------

# ignore_links_on_delete = ["Communication", "ToDo"]

# Request Events
# ----------------
before_request = ["aubanking.pki_validation.serve_auth_file"]
# after_request = ["aubanking.utils.after_request"]

# Job Events
# ----------
# before_job = ["aubanking.utils.before_job"]
# after_job = ["aubanking.utils.after_job"]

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
# 	"aubanking.auth.validate"
# ]

# Automatically update python controller files with type annotations for this app.
# export_python_type_annotations = True

# default_log_clearing_doctypes = {
# 	"Logging DocType Name": 30  # days to retain logs
# }

# Translation
# ------------
# List of apps whose translatable strings should be excluded from this app's translations.
# ignore_translatable_strings_from = []


# Guards on the Aerele ICICI Connector (VE-108)
doc_events = {
	"ICICI Connector": {
		"validate": "aubanking.overrides.icici_connector.validate",
	}
}
