"""Serve CA domain-validation files from /.well-known/pki-validation/ (VE-108).

ICICI needs a CA-signed 4096-bit certificate for the site domain. CAs such as
ZeroSSL / Sectigo verify the domain by fetching an auth file from this path, but
Frappe answers every /.well-known/ path itself (frappe.app -> handle_wellknown)
and returns 404 for unknown ones, so the file is never reachable.

Upload the CA's auth file as a public File with its original name; this hook
serves it as plain text. Private files are never served.
"""

import frappe
from werkzeug.exceptions import NotFound, abort
from werkzeug.wrappers import Response

PREFIX = "/.well-known/pki-validation/"


def serve_auth_file():
	path = frappe.request.path
	if not path.startswith(PREFIX):
		return

	file_name = path.removeprefix(PREFIX)
	if "/" in file_name or not file_name.endswith(".txt"):
		raise NotFound

	file = frappe.db.get_value("File", {"file_url": "/files/" + file_name, "is_private": 0}, "name")
	if not file:
		raise NotFound

	content = frappe.get_doc("File", file).get_content()
	abort(Response(content, mimetype="text/plain"))
