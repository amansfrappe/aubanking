from frappe.tests import IntegrationTestCase

from aubanking.connector_extensions.icici_connector import ICICIConnectorMixin


class TestStatementDelegation(IntegrationTestCase):
	def test_unconfigured_encryption_delegates_statement_payload(self):
		class Base:
			def get_encrypted_payload(self, method):
				return {"method": method, "dependency_payload": True}

		class Connector(ICICIConnectorMixin, Base):
			btb_encryption = ""

		self.assertEqual(
			Connector().get_encrypted_payload("get_bank_statement"),
			{"method": "get_bank_statement", "dependency_payload": True},
		)
