HOOKS = {
	"override_whitelisted_methods": {
		"india_banking.india_banking.doctype.india_banking_connector.india_banking_connector.get_bank_statement": "payouts.api.get_bank_statement"
	},
	"extend_doctype_class": {
		"ICICI Connector": "payouts.connector_extensions.icici_connector.ICICIConnectorMixin",
		"India Banking Connector": "payouts.connector_extensions.india_banking_connector.IndiaBankingConnectorMixin",
		"Payment Order": "payouts.payouts.payment_order.PaymentOrderMixin",
	},
	"doc_events": {
		"Bank Transaction": {"after_insert": "payouts.statements.bank_transaction.after_insert"},
		"ICICI Connector": {
			"validate": [
				"payouts.connector_extensions.icici_connector.validate",
				"payouts.connector_extensions.bank_connector.validate_duplicate",
			]
		},
		"HDFC Connector": {"validate": "payouts.connector_extensions.bank_connector.validate_duplicate"},
		"Bank Account": {"validate": "payouts.payouts.accounts.validate_verification"},
	},
}
