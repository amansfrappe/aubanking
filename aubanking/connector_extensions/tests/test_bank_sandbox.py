import json
from base64 import b64encode
from unittest.mock import Mock, patch

import frappe
from cryptography.hazmat.primitives import padding, serialization
from cryptography.hazmat.primitives.asymmetric import padding as rsa_padding
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from frappe.tests import IntegrationTestCase
from india_banking_connector.connectors.doctype.hdfc_connector.hdfc_connector import HDFCConnector
from india_banking_connector.connectors.doctype.icici_connector.icici_connector import ICICIConnector

from aubanking.connector_extensions.icici_connector import HYBRID_CBC, ICICIConnectorMixin

MODULE = "aubanking.connector_extensions.icici_connector"


class SandboxICICI(ICICIConnectorMixin, ICICIConnector):
	@property
	def urls(self):
		return frappe._dict(
			registration_status="https://bank.invalid/registration",
			bank_statement="https://bank.invalid/statement",
		)

	def get_password(self, *args, **kwargs):
		return None


class TestBankSandbox(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
		cls.pem = cls.key.private_bytes(
			serialization.Encoding.PEM,
			serialization.PrivateFormat.TraditionalOpenSSL,
			serialization.NoEncryption(),
		)

	def connector(self):
		connector = SandboxICICI(
			{
				"doctype": "ICICI Connector",
				"btb_encryption": "",
				"private_key": "private",
				"statement_fetch": 1,
			},
			doc={"doctype": "ICICI Connector", "name": "sandbox"},
		)
		connector.client_key = "sandbox"
		return connector

	def packet(self, data, explicit_iv=False):
		key, iv = b"1234567890123456", b"6543210987654321"
		padder = padding.PKCS7(128).padder()
		encryptor = Cipher(algorithms.AES(key), modes.CBC(iv)).encryptor()
		plaintext = json.dumps(data).encode()
		ciphertext = encryptor.update(padder.update(plaintext) + padder.finalize()) + encryptor.finalize()
		return {
			"encryptedKey": b64encode(self.key.public_key().encrypt(key, rsa_padding.PKCS1v15())).decode(),
			"encryptedData": b64encode(ciphertext if explicit_iv else iv + ciphertext).decode(),
			"iv": b64encode(iv).decode() if explicit_iv else "",
			"oaepHashingAlgorithm": "NONE",
		}

	def test_registration_success_failure_and_http_error(self):
		connector = self.connector()
		for response_data, expected in [
			({"RESPONSE": "SUCCESS"}, "success"),
			({"RESPONSE": "FAILURE", "Message": "Not registered"}, "Failed"),
		]:
			response = Mock(ok=True)
			response.json.return_value = self.packet(response_data)
			with (
				patch.object(connector, "check_permission"),
				patch.object(connector, "update_client_details"),
				patch.object(connector, "get_account_config", return_value={"CORPID": "sandbox"}),
				patch.object(connector, "load_icici_public_key", return_value=self.key.public_key()),
				patch.object(connector, "read_file", return_value=self.pem),
				patch.object(connector, "set_decrypted_response"),
				patch.object(connector, "db_set") as save,
				patch(f"{MODULE}.create_api_log"),
				patch(f"{MODULE}.requests.post", return_value=response) as post,
			):
				result = connector.registration_inquiry()
				self.assertEqual(result.status, expected)
				packet = json.loads(post.call_args.kwargs["data"])
				self.assertEqual(
					json.loads(connector.decrypt_packet(packet, "registration_status")), {"CORPID": "sandbox"}
				)
				if expected == "success":
					save.assert_called_once_with("registration_status", "Registered")
				else:
					save.assert_not_called()
		self.assertEqual(
			connector.get_decrypted_response(Mock(ok=False, status_code=503), "registration_status").status,
			"Request Failure",
		)

	def test_explicit_iv_and_cleartext_gateway_error(self):
		connector = self.connector()
		with patch.object(connector, "read_file", return_value=self.pem):
			self.assertEqual(
				json.loads(
					connector.decrypt_packet(
						self.packet({"RESPONSE": "SUCCESS"}, True), "registration_status"
					)
				),
				{"RESPONSE": "SUCCESS"},
			)
		response = Mock(ok=True)
		response.json.return_value = {"Message": "Gateway denied"}
		with patch.object(connector, "set_decrypted_response"):
			self.assertEqual(
				connector.get_decrypted_response(response, "registration_status").status, "Failed"
			)

	def test_statement_sync_normalizes_debits_and_credits(self):
		connector = self.connector()
		connector.btb_encryption = HYBRID_CBC
		response = Mock(ok=True)
		response.json.return_value = self.packet(
			{
				"RESPONSE": "SUCCESS",
				"Record": [
					{"TYPE": "DR", "AMOUNT": "125", "TRANSACTIONID": "debit"},
					{"TYPE": "CR", "AMOUNT": "50", "TRANSACTIONID": "credit"},
				],
				"LISTTRID": "cursor",
			}
		)
		with (
			patch.object(connector, "update_client_details"),
			patch.object(connector, "get_account_config", return_value={}),
			patch.object(connector, "load_icici_public_key", return_value=self.key.public_key()),
			patch.object(connector, "read_file", return_value=self.pem),
			patch.object(connector, "set_decrypted_response"),
			patch(
				"india_banking_connector.connectors.doctype.icici_connector.icici_connector.create_api_log"
			),
			patch(f"{MODULE}.requests.post", return_value=response),
		):
			result = connector.get_bank_statement()
		self.assertEqual([row["transaction_amount"] for row in result.bank_statements], [-125, 50])
		self.assertEqual(result.last_transaction_id, "cursor")

	def test_hdfc_single_payment_transport(self):
		class SandboxHDFC(HDFCConnector):
			@property
			def urls(self):
				return frappe._dict(make_payment="https://bank.invalid/payment")

			@property
			def headers(self):
				return {}

		connector = SandboxHDFC(
			{"doctype": "HDFC Connector"},
			payment_doc={"name": "row", "parent": "order", "parenttype": "Payment Order"},
		)
		response = Mock(ok=True)
		with (
			patch.object(connector, "validate_duplicate_payments", return_value=None),
			patch.object(connector, "get_encrypted_payload", return_value="sandbox"),
			patch.object(connector, "get_cert", return_value=None),
			patch.object(connector, "get_account_config", return_value={}),
			patch.object(connector, "get_decrypted_response", return_value={"payment_status": "ACCEPTED"}),
			patch("india_banking_connector.connectors.doctype.hdfc_connector.hdfc_connector.create_api_log"),
			patch(
				"india_banking_connector.connectors.doctype.hdfc_connector.hdfc_connector.requests.post",
				return_value=response,
			) as post,
		):
			self.assertEqual(connector.initiate_payment()["payment_status"], "ACCEPTED")
			self.assertEqual(post.call_args.args[0], "https://bank.invalid/payment")
