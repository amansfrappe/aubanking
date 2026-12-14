"""ICICI Connector customisations; the dependency's implementation remains unchanged.

- `validate`: guards from real UAT failures (an endpoint URL saved with spaces,
  a certificate attached as the Private Key).
- `ICICIConnectorMixin`: ICICI Account Services Suite v2.6 (Dec 2026 UAT kit).
  * API Secret set  -> Generate Token API, `Authorization: Bearer <token>` on every call.
  * Encryption set  -> JSON hybrid packet for every request and response, and the
    `x-forwarded-for` header from IP Address (v2.6 hybrid mode headers).
  Statement rows always get ISO dates (ICICI sends DD-MM-YYYY, read month-first downstream).
  Both stay off until filled on the connector, so other connectors keep Aerele's flow.
"""

import json
import os
import secrets
import string
from base64 import b64decode, b64encode
from hashlib import sha256

import frappe
import requests
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives import padding as sym_padding
from cryptography.hazmat.primitives.asymmetric import padding
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from frappe import _
from frappe.utils import getdate
from india_banking_connector.india_banking_connector.doctype.bank_request_log.bank_request_log import (
	create_api_log,
)

PRIVATE_KEY_MARKER = "-----BEGIN RSA PRIVATE KEY-----"

HYBRID_GCM = "Hybrid AES-GCM"
HYBRID_CBC = "Hybrid AES-CBC"

# ICICI tokens live 60 minutes; renew a little early.
TOKEN_TTL = 55 * 60

OAEP_SHA256 = padding.OAEP(mgf=padding.MGF1(hashes.SHA256()), algorithm=hashes.SHA256(), label=None)


def validate(doc, method=None):
	clean_endpoint_urls(doc)
	check_private_key(doc)


def clean_endpoint_urls(doc):
	for row in doc.get("api_endpoints") or []:
		if row.url:
			row.url = "".join(row.url.split())


def check_private_key(doc):
	if not doc.private_key:
		return
	file_name = frappe.db.get_value("File", {"file_url": doc.private_key})
	if not file_name:
		frappe.throw(_("Private Key file {0} was not found.").format(doc.private_key))
	content = frappe.get_doc("File", file_name).get_content()
	if isinstance(content, bytes):
		content = content.decode("utf-8", errors="ignore")
	if PRIVATE_KEY_MARKER in content:
		return
	if "BEGIN CERTIFICATE" in content:
		reason = _("it is a certificate (public), not a private key")
	elif "BEGIN PRIVATE KEY" in content:
		reason = _("it is PKCS#8; convert it to PKCS#1 (openssl rsa -traditional)")
	else:
		reason = _("it is not a PEM private key")
	frappe.throw(
		_("Private Key must be a PKCS#1 PEM starting with {0}: {1}.").format(PRIVATE_KEY_MARKER, reason),
		title=_("Invalid Private Key"),
	)


class ICICIConnectorMixin:
	@frappe.whitelist()
	def registration_inquiry(self):
		self.check_permission("write")
		self.bulk_transaction = False
		self.update_client_details("registration_status")
		response = requests.post(
			self.urls.registration_status,
			headers={**self.headers(), "content-type": "application/json"},
			data=self.get_encrypted_payload("registration_status"),
			timeout=(10, 60),
		)
		log_id = create_api_log(
			response,
			action="Registration Status",
			account_config=self.get_account_config("registration_status"),
			ref_doctype=self.doc.doctype,
			ref_docname=self.doc.name,
			connector=self,
		)
		result = self.get_decrypted_response(response, "registration_status", log_id)
		if result.status == "success":
			self.db_set("registration_status", "Registered")
		frappe.msgprint(result.message or _("Registration status could not be fetched."))
		return result

	def get_formated_response(self, data, res_dict, method):
		if method not in ("registration_status", "bank_statement"):
			return super().get_formated_response(data, res_dict, method)

		data = json.loads(data) if isinstance(data, str) else dict(data)
		success = str(data.get("RESPONSE", "")).upper() == "SUCCESS"
		if method == "registration_status":
			if success:
				data["RESPONSE"] = "Success"
			return super().get_formated_response(data, res_dict, method)

		if success:
			data["RESPONSE"] = "SUCCESS"
		super().get_formated_response(data, res_dict, method)
		if data and not success:
			res_dict.server_status = "Failed"
			res_dict.message = data.get("MESSAGE") or data
		for row in res_dict.bank_statements or []:
			if row.get("transaction_date"):
				row["transaction_date"] = str(getdate(row["transaction_date"], parse_day_first=True))
		return res_dict

	def headers(self, mode_of_transfer=None, params=None):
		headers = super().headers(mode_of_transfer, params)
		if self.btb_encryption:
			headers["content-type"] = "application/json"
			if self.ip_address:
				headers["x-forwarded-for"] = self.ip_address
		if self.get_password("btb_api_secret", raise_exception=False):
			headers["Authorization"] = f"Bearer {self.get_access_token()}"
		return headers

	def get_access_token(self):
		"""Generate Token API; `self.client_key` is the API key of the current method."""
		cache_key = f"aubanking:icici_token:{sha256(self.client_key.encode()).hexdigest()}"
		if token := frappe.cache.get_value(cache_key):
			return token

		if not self.urls.oauth_token:
			frappe.throw(_("Set the oauth_token endpoint URL on ICICI Connector {0}.").format(self.name))

		basic = b64encode(f"{self.client_key}:{self.get_password('btb_api_secret')}".encode()).decode()
		response = requests.post(
			self.urls.oauth_token,
			headers={
				"apikey": self.client_key,
				"Content-Type": "application/x-www-form-urlencoded",
				"Authorization": f"Basic {basic}",
			},
			data={"grant_type": "client_credentials"},
			timeout=30,
		)
		token = response.ok and response.json().get("access_token")
		if not token:
			frappe.throw(
				_("ICICI token request failed (HTTP {0}): {1}").format(
					response.status_code, response.text[:500]
				),
				title=_("ICICI Token"),
			)

		frappe.cache.set_value(cache_key, token, expires_in_sec=TOKEN_TTL)
		return token

	def get_encrypted_payload(self, method):
		if not self.btb_encryption and method != "registration_status":
			return super().get_encrypted_payload(method)

		data = json.dumps(self.get_account_config(method)).encode()
		public_key = self.load_icici_public_key()

		if self.btb_encryption == HYBRID_GCM and method != "registration_status":
			# Merchant Hybrid Cryptography Guide: AES-256-GCM, RSA-OAEP-SHA256, IV prepended.
			key = AESGCM.generate_key(bit_length=256)
			iv = os.urandom(12)
			encrypted_key = public_key.encrypt(key, OAEP_SHA256)
			encrypted_data = iv + AESGCM(key).encrypt(iv, data, None)
			oaep = "SHA-256"
		else:
			# CIB hybrid: 16-digit key and IV, data = IV + JSON, AES-CBC, RSA PKCS#1 v1.5.
			key = random_digits(16)
			iv = random_digits(16)
			encrypted_key = public_key.encrypt(key, padding.PKCS1v15())
			padder = sym_padding.PKCS7(128).padder()
			encryptor = Cipher(algorithms.AES(key), modes.CBC(iv)).encryptor()
			encrypted_data = (
				encryptor.update(padder.update(iv + data) + padder.finalize()) + encryptor.finalize()
			)
			oaep = "NONE"

		return json.dumps(
			{
				"requestId": secrets.token_hex(10),
				"service": "",
				"encryptedKey": b64encode(encrypted_key).decode(),
				"oaepHashingAlgorithm": oaep,
				"iv": "",
				"encryptedData": b64encode(encrypted_data).decode(),
				"clientInfo": "",
				"optionalParam": "",
			}
		)

	def get_decrypted_response(self, response, method, log_id=None):
		if not self.btb_encryption and method != "registration_status":
			return super().get_decrypted_response(response, method, log_id)
		if not response.ok:
			return frappe._dict(
				status="Request Failure",
				message=_("Bank request failed (HTTP {0}): {1}").format(
					response.status_code, response.text[:500]
				),
			)

		packet = response.json()
		data = self.decrypt_packet(packet, method) if packet.get("encryptedKey") else packet
		self.set_decrypted_response(log_id, data)

		res_dict = frappe._dict()
		self.get_formated_response(data, res_dict, method)
		return res_dict

	def decrypt_packet(self, packet, method=None):
		private_key = serialization.load_pem_private_key(self.read_file(self.private_key), password=None)
		oaep = (packet.get("oaepHashingAlgorithm") or "NONE").upper()
		if oaep not in ("NONE", "SHA-256"):
			raise ValueError("Unsupported response RSA padding")
		key = private_key.decrypt(
			b64decode(packet["encryptedKey"]),
			padding.PKCS1v15() if oaep == "NONE" else OAEP_SHA256,
		)
		raw = b64decode(packet["encryptedData"])

		if self.btb_encryption == HYBRID_GCM and method != "registration_status":
			iv, ciphertext = (b64decode(packet["iv"]), raw) if packet.get("iv") else (raw[:12], raw[12:])
			return AESGCM(key).decrypt(iv, ciphertext, None).decode()

		iv, ciphertext = (b64decode(packet["iv"]), raw) if packet.get("iv") else (raw[:16], raw[16:])
		decryptor = Cipher(algorithms.AES(key), modes.CBC(iv)).decryptor()
		unpadder = sym_padding.PKCS7(128).unpadder()
		plain = decryptor.update(ciphertext) + decryptor.finalize()
		return (unpadder.update(plain) + unpadder.finalize()).decode()

	def load_icici_public_key(self):
		pem = self.read_file(self.public_key)
		if b"BEGIN CERTIFICATE" in pem:
			return x509.load_pem_x509_certificate(pem).public_key()
		return serialization.load_pem_public_key(pem)

	def read_file(self, file_url):
		with open(self.get_file_relative_path(file_url), "rb") as f:
			return f.read()


def random_digits(length):
	return "".join(secrets.choice(string.digits) for _ in range(length)).encode()
