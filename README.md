# Banking

Banking enhancements for Frappe and ERPNext v16. Requires `erpnext`, `india_banking`
and `india_banking_connector`; `aufrappe` is optional.

## Installation

```sh
bench get-app https://github.com/amansfrappe/aubanking --branch version-16
bench --site your-site install-app aubanking
```

## Configuration

Banking Settings provides global defaults. Banking Company Settings overrides them
per Company, inheriting through its parents. Blank overrides inherit; Yes and No
explicitly enable or disable boolean settings. Retry overrides are optional
non-negative whole numbers: blank inherits, while "0" explicitly disables
attempts or delay. Values are normalized to numeric strings and the settings
helper returns integers to callers.
Rule tables replace the inherited table as a whole when nonempty.

Use `aubanking.au_banking_setup.settings.get(company, fieldname, default=None)`
for resolved settings and `aubanking.api.is_enabled(company)` before consuming
banking features. The latter requires both country India and enabled settings.
Timezone and holiday-list blanks use System Settings and Company respectively.
These are internal Python APIs, not public HTTP endpoints.

The existing ICICI encryption/token extensions and public-file PKI validation
remain available. Their `btb_` fields are retained to preserve connector behavior.
Bank connectors and bank transport remain owned by the required apps.

Connector extensions enforce configured payment windows, select single/bulk mode
per order and track bank outcomes without replacing the dependency's transport.
ICICI Registration Status uses hybrid encryption; statement fetches reuse the
dependency. See [Bank Connectors](aubanking/connector_extensions/README.md) for
configuration, supported behavior and milestone boundaries.

## Tests

```sh
bench --site your-site run-tests --app aubanking
```

## License

MIT. No GPL dependency source is copied into this app. MIT source attribution is
preserved in `THIRD_PARTY_NOTICES`.
