app_name = "stock_retour"
app_title = "Stock Retour"
app_publisher = "B.walid,L.walid,L.Dris"
app_description = "module de gestion des retours clients"
app_email = "177968636+boulanouarwalid@users.noreply.github.com"
app_license = "mit"

# Apps
# ------------------

required_apps = ["frappe/erpnext"]

before_install = "stock_retour.setup.ensure_roles"
after_migrate = "stock_retour.setup.ensure_roles"
before_tests = "erpnext.setup.utils.before_tests"

doc_events = {
    doctype: {"before_cancel": "stock_retour.integrity.prevent_linked_cancellation"}
    for doctype in ("Delivery Note", "Stock Entry", "Sales Invoice")
}

doc_events["Delivery Note"]["before_submit"] = "stock_retour.integrity.guard_standard_delivery_return"
doc_events["Sales Invoice"]["before_submit"] = "stock_retour.integrity.guard_stock_credit_note"

# Each item in the list will be shown as an app in the apps page
# add_to_apps_screen = [
# 	{
# 		"name": "stock_retour",
# 		"logo": "/assets/stock_retour/logo.png",
# 		"title": "Stock Retour",
# 		"route": "/stock_retour",
# 		"has_permission": "stock_retour.api.permission.has_app_permission"
# 	}
# ]

# Includes in <head>
# ------------------

# include js, css files in header of desk.html
# app_include_css = "/assets/stock_retour/css/stock_retour.css"
# app_include_js = "/assets/stock_retour/js/stock_retour.js"

# include js, css files in header of web template
# web_include_css = "/assets/stock_retour/css/stock_retour.css"
# web_include_js = "/assets/stock_retour/js/stock_retour.js"

# include custom scss in every website theme (without file extension ".scss")
# website_theme_scss = "stock_retour/public/scss/website"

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
# app_include_icons = "stock_retour/public/icons.svg"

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

# Jinja
# ----------

# add methods and filters to jinja environment
# jinja = {
# 	"methods": "stock_retour.utils.jinja_methods",
# 	"filters": "stock_retour.utils.jinja_filters"
# }

# Installation
# ------------

# before_install = "stock_retour.install.before_install"
# after_install = "stock_retour.install.after_install"

# Uninstallation
# ------------

# before_uninstall = "stock_retour.uninstall.before_uninstall"
# after_uninstall = "stock_retour.uninstall.after_uninstall"

# Integration Setup
# ------------------
# To set up dependencies/integrations with other apps
# Name of the app being installed is passed as an argument

# before_app_install = "stock_retour.utils.before_app_install"
# after_app_install = "stock_retour.utils.after_app_install"

# Integration Cleanup
# -------------------
# To clean up dependencies/integrations with other apps
# Name of the app being uninstalled is passed as an argument

# before_app_uninstall = "stock_retour.utils.before_app_uninstall"
# after_app_uninstall = "stock_retour.utils.after_app_uninstall"

# Build
# ------------------
# To hook into the build process

# after_build = "stock_retour.build.after_build"

# To hook into the build process of other apps
# The list of apps being built is passed as an argument

# after_app_build = "stock_retour.build.after_app_build"

# Desk Notifications
# ------------------
# See frappe.core.notifications.get_notification_config

# notification_config = "stock_retour.notifications.get_notification_config"

# Awesome Bar
# -----------
# Extra search results: list of dicts with label, description, route, index.
# route: ["List", "ToDo"], "/desk/docs/some/page", or "https://example.com"
# awesomebar_search = ["stock_retour.search.awesomebar_results"]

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

# DocType Class
# ---------------
# Override standard doctype classes

# override_doctype_class = {
# 	"ToDo": "custom_app.overrides.CustomToDo"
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
# 		"stock_retour.tasks.all"
# 	],
# 	"daily": [
# 		"stock_retour.tasks.daily"
# 	],
# 	"hourly": [
# 		"stock_retour.tasks.hourly"
# 	],
# 	"weekly": [
# 		"stock_retour.tasks.weekly"
# 	],
# 	"monthly": [
# 		"stock_retour.tasks.monthly"
# 	],
# }

# Testing
# -------

# before_tests = "stock_retour.install.before_tests"

# Overriding Methods
# ------------------------------
#
# override_whitelisted_methods = {
# 	"frappe.desk.doctype.event.event.get_events": "stock_retour.event.get_events"
# }
#
# each overriding function accepts a `data` argument;
# generated from the base implementation of the doctype dashboard,
# along with any modifications made in other Frappe apps
# override_doctype_dashboards = {
# 	"Task": "stock_retour.task.get_dashboard_data"
# }

# exempt linked doctypes from being automatically cancelled
#
# auto_cancel_exempted_doctypes = ["Auto Repeat"]

# Ignore links to specified DocTypes when deleting documents
# -----------------------------------------------------------

# ignore_links_on_delete = ["Communication", "ToDo"]

# Request Events
# ----------------
# before_request = ["stock_retour.utils.before_request"]
# after_request = ["stock_retour.utils.after_request"]

# Job Events
# ----------
# before_job = ["stock_retour.utils.before_job"]
# after_job = ["stock_retour.utils.after_job"]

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
# 	"stock_retour.auth.validate"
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

