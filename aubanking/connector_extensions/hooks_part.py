HOOKS = {
	"extend_doctype_class": {
		"ICICI Connector": "aubanking.connector_extensions.icici_connector.ICICIConnectorMixin",
	},
	"doc_events": {
		"ICICI Connector": {"validate": "aubanking.connector_extensions.icici_connector.validate"},
	},
}
