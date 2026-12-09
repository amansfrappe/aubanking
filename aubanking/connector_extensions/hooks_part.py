HOOKS = {
	"extend_doctype_class": {
		"ICICI Connector": "aubanking.connector_extensions.icici_connector.ICICIConnectorMixin",
		"India Banking Connector": "aubanking.connector_extensions.india_banking_connector.AUIndiaBankingConnector",
		"Payment Order": "aubanking.payouts.payment_order.AUPaymentOrder",
	},
	"doc_events": {
		"Bank Transaction": {"after_insert": "aubanking.statements.bank_transaction.after_insert"},
		"ICICI Connector": {
			"validate": [
				"aubanking.connector_extensions.icici_connector.validate",
				"aubanking.connector_extensions.bank_connector.validate_duplicate",
			]
		},
		"HDFC Connector": {"validate": "aubanking.connector_extensions.bank_connector.validate_duplicate"},
		"Bank Account": {"validate": "aubanking.payouts.accounts.validate_verification"},
	},
}
