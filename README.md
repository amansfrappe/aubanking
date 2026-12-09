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

Enable banking for each India leaf Company, assign Bank Payout Maker and Bank
Payout Approver, and configure the Company's release role and maker-checker policy.
The creator and submitter cannot release the same order when maker-checker is on.
The release role also needs Payment Order write access and Company permission.
Release, refresh and retry are available on submitted Payment Orders; retries
accept only bank-confirmed Failed or Rejected rows, never unresolved payments.

Consumers call `aubanking.api.create_payment_order`,
`create_payment_order_from_bank_entry`, `release_payout`, `refresh_payout_status`,
`retry_payout` and `verify_account`. Account inquiry uses a connector's optional
`verify_account` method; the current ICICI/HDFC connectors require manual
verification by an approver. Verification is cleared when account details change.
Subscribe to `aubanking_payout_status_changed(payment_order, row_id, old, new)`
for the fork's row statuses; Processed means paid.

Payout Source is stored as a code until the M5 registry provides its Link target.
M4 adds attempts, renewed bank references and automated retry/window scheduling.
The current dependency mapper ignores explicit beneficiary accounts: this app
constructs Payment Entry references and reuses the fork's summary builder instead;
the Journal Entry mapper is reused directly. No dependency code is copied.

## Tests

```sh
bench --site your-site run-tests --app aubanking
```

## License

MIT. No GPL dependency source is copied into this app. MIT source attribution is
preserved in `THIRD_PARTY_NOTICES`.
