from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase

from aubanking.connector_extensions.icici_connector import ICICIConnectorMixin, validate


class TestICICIConnector(IntegrationTestCase):
	def test_validation_cleans_endpoint_whitespace(self):
		doc = frappe._dict(
			private_key=None, api_endpoints=[frappe._dict(url=" https://bank.example/ token\n")]
		)
		validate(doc)
		self.assertEqual(doc.api_endpoints[0].url, "https://bank.example/token")

	def test_validation_rejects_certificate_as_private_key(self):
		doc = frappe._dict(private_key="/private/files/key.pem", api_endpoints=[])
		with patch("frappe.db.get_value", return_value="key-file"), patch("frappe.get_doc") as get_doc:
			get_doc.return_value.get_content.return_value = "-----BEGIN CERTIFICATE-----"
			self.assertRaises(frappe.ValidationError, validate, doc)

	def test_disabled_extensions_preserve_dependency_headers(self):
		class Base:
			def headers(self, mode_of_transfer=None, params=None):
				return {"apikey": "example-key"}

		class Connector(ICICIConnectorMixin, Base):
			btb_encryption = ""

			def get_password(self, fieldname, raise_exception=False):
				return None

		self.assertEqual(Connector().headers(), {"apikey": "example-key"})
