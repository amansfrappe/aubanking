# Banking

Banking enhancements for Frappe and ERPNext v16: Company-scoped settings,
maker-checker payout release, connector extensions and bank outcome hooks.

## Dependencies and consumers

Required apps, installed in this order:

1. `frappe`: document framework, permissions and background jobs.
2. `erpnext`: Companies, Bank Accounts, Payment Entries and Payment Orders.
3. `india_banking`: ERP-side payment summaries, initiation and status polling.
4. `india_banking_connector`: bank API transport, credentials and encryption.
5. `aubanking`: the enhancement layer; bank transport is never duplicated.

Use the `version-16` branches of `UnityAppSuite/india-banking` and
`UnityAppSuite/india-banking-connector` for the two banking dependencies.
Optional `aufrappe` supplies `aufrappe.config.get` for inherited settings;
without it the local resolver follows the same Company-parent order.

Optional consumers are [auhrms](https://github.com/amansfrappe/auhrms)
(spec: `docs/school/apps/auhrms.md`) for salary, reimbursement and final-settlement
payouts, and aufees (spec: `docs/school/apps/aufees.md`) for refunds and grants. They use
`aubanking.api.create_payment_order` and `aubanking_payout_status_changed`;
aufees also consumes account verification and
`aubanking_bank_transaction_created(doc)` for settlement matching. Producers
register source handlers through `aubanking_payout_sources`; neither optional
consumer is imported by this app.

## Installation

```sh
bench get-app https://github.com/UnityAppSuite/india-banking --branch version-16
bench get-app https://github.com/UnityAppSuite/india-banking-connector --branch version-16
bench get-app https://github.com/amansfrappe/aubanking --branch version-16
bench --site your-site install-app erpnext
bench --site your-site install-app india_banking
bench --site your-site install-app india_banking_connector
bench --site your-site install-app aubanking
bench --site your-site migrate
```

## Configuration

Configure Company country and bank accounts first, then the dependencies' India
Banking Connector and Connector Settings (credentials stay there). Set Banking
Settings global defaults, then Banking Company Settings for each participating
Company; enable banking only for India leaf Companies. Configure transfer mode,
release role and maker-checker before assigning makers and approvers.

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

Payout Source is a global master linked by its exact code. Installed apps register
`aubanking_payout_sources = {"Salary": "my_app.payouts.SalarySource"}` in hooks.
Migration syncs those codes; Vendor is built in with no handler. Handler classes
may implement `on_status(payment_order, row_id, old, new)` and
`on_order_closed(payment_order)`. Closure fires when a transition leaves every
row Processed/Failed/Rejected; a later retry can close the order again.
Removing an app never deletes historical source records; executable handlers are
resolved only from installed hooks, never editable database paths. The pre-sync
patch creates missing masters for existing codes before changing Data to Link,
preserving Payment Order values and names.

Statement creation emits `aubanking_bank_transaction_created(doc)` only for enabled
India Companies. Withdrawals are matched by exact UTR, Company and bank account
to one submitted Payment Order Summary and its submitted outgoing Payment Entry.
ERPNext owns allocation/clearance; existing manual allocations are untouched.
Ambiguous matches are logged and left for Bank Reconciliation, never guessed.

Payout Attempts record each row's bank reference and outcome. Release outside a
configured window becomes Queued; the five-minute scheduler dispatches it using
the original approver's current permissions. Retry jobs obey Company policy and
only resend bank-confirmed Failed/Rejected rows. Transport timeouts remain
unresolved until the dependency's status poll confirms failure.

Configure cut-off and retry rows in Banking Settings or Company overrides.
Blank bank/mode matches all banks/modes (Mode of Transfer is a Link, not an `All`
option). Blank counts inherit; zero disables retries or removes the delay.
Maximum attempts means additional retries after the initial attempt. Automated
bank-failure retries require the matching rule flag; manual retries bypass the
failure-category flags, but not limits, delays or unresolved-outcome protection.
`aubanking.api.check_payment_window` returns allowed/code/reason/next_open_at/rule;
`is_retry_allowed` returns the aggregate decision and per-row details.

Every attempt uses new row and batch references in the dependency payload; local
Payment Order and summary names stay stable. Replies are mapped back only when
their reference belongs to the current attempt, ignoring old duplicate replies.
No bank transport or GPL dependency code is copied. Unlike the port source,
invalid windows fail validation instead of silently allowing payments; holiday
search uses the configured calendar without its arbitrary 14-day limit.
The current dependency mapper ignores explicit beneficiary accounts: this app
constructs Payment Entry references and reuses the fork's summary builder instead;
the Journal Entry mapper is reused directly. No dependency code is copied.

## Reporting workspace

Open **AU Banking** in Desk for Payment Order, Company Settings, connector,
Bank Transaction and Bank Reconciliation shortcuts, plus these reports:

- **Payout Register:** Company/source/status/transfer-mode/date filters, amounts,
  UTR and attempt count.
- **Failed & Pending Payouts:** unresolved and failed rows, optional minimum age
  in hours, next retry and next window. Age starts at the latest attempt, or
  order creation for a row never sent.
- **Payout Attempts:** per-attempt reference, status, failure kind and timestamps;
  date filters apply to attempt start, not order posting date.

Every report and card checks Company read permission; explicit inaccessible
Companies are refused. Amounts carry each Company's currency. The paid-this-month
card requires one Company (or the user's default) to avoid summing currencies;
without either it displays N/A. The other cards count submitted orders pending
release and rows failed today, scoped to readable Companies.

## Local lint and tests

```sh
uvx pre-commit run --all-files
python scripts/check_tests.py aubanking
bench --site your-site run-tests --app aubanking
```

## License

MIT. No GPL dependency source is copied into this app. MIT source attribution is
preserved in `THIRD_PARTY_NOTICES`.
