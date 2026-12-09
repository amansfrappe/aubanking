# Bank Connectors

Owns the existing ICICI validation, token and hybrid-encryption extension and its idempotent custom-field installer. API endpoint whitespace cleanup and PKCS#1 private-key validation are unchanged. The btb_api_secret and btb_encryption fields are retained for existing connectors. Empty values continue to delegate to the connector dependency. No new bank API calls are introduced.
