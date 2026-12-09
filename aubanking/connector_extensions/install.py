from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

from aubanking.connector_extensions.icici_connector import HYBRID_CBC, HYBRID_GCM

CUSTOM_FIELDS = {
	"ICICI Connector": [
		{
			"fieldname": "btb_api_secret",
			"label": "API Secret",
			"fieldtype": "Password",
			"insert_after": "client_key",
			"allow_on_submit": 1,
			"description": "ICICI API Secret for the Generate Token API. When set, every call sends Authorization: Bearer &lt;token&gt;.",
		},
		{
			"fieldname": "btb_encryption",
			"label": "Encryption",
			"fieldtype": "Select",
			"options": f"\n{HYBRID_GCM}\n{HYBRID_CBC}",
			"insert_after": "btb_api_secret",
			"allow_on_submit": 1,
			"description": f"Empty: Aerele default. {HYBRID_GCM}: AES-256-GCM + RSA-OAEP-SHA256 (Merchant Hybrid Cryptography Guide). {HYBRID_CBC}: AES-CBC + RSA PKCS#1 v1.5 (CIB hybrid).",
		},
	]
}


def setup_custom_fields():
	create_custom_fields(CUSTOM_FIELDS)
