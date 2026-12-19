[payouts](https://github.com/amansfrappe/payouts): banking and [payouts](https://github.com/amansfrappe/payouts) with bank transfers, payout queues, transfer modes and reconciliation.

# Banking Operations ([`payouts`](https://github.com/amansfrappe/payouts))

Use this schema on a fresh site with matching versions of the suite apps. App package names and app-specific hooks are unchanged; DocTypes and custom fields use descriptive names without a suite prefix.

For ERPNext v16 finance teams that need controlled bank [payouts](https://github.com/amansfrappe/payouts), this app adds a second-person release check, payment windows, retry history and statement matching to existing Payment Orders. It can be installed without any education or HR app. The banking dependencies still import statements and communicate with banks; this app governs when to send money and what to do with the result. See [CONTEXT.txt](CONTEXT.txt) for contracts, code paths and known integration limits.

## What it offers today

| Module | What it does | Key DocTypes / APIs | Status |
| --- | --- | --- | --- |
| [Banking Setup](payouts/banking_setup/README.md) | Company defaults, India gate, roles and policy tables | Banking Settings, Banking Company Settings, `payouts.api.is_enabled` | Shipped M1 |
| [PKI](payouts/pki/README.md) | Serves public text files for domain validation independently of Company | File, `serve_auth_file` | Shipped M1 |
| [Connector Extensions](payouts/connector_extensions/README.md) | Checks initiation windows, chooses Single/Bulk, handles OTP challenges, extends ICICI registration and validates ICICI/HDFC duplicates | India Banking Connector, ICICI Connector | Shipped M2; offline tests, not live certification |
| [Payouts](payouts/payouts/README.md) | Builds orders, separates maker and releaser, queues closed windows, retries confirmed failures and notifies producers | Payment Order, Payout Attempt, Payout Source, `payouts.api.create_payment_order` | Shipped M3–M5 |
| [Statements](payouts/statements/README.md) | Matches exact withdrawal references after import and publishes new transactions | Bank Transaction, `aubanking_bank_transaction_created` | Shipped M5 |
| Payout reporting | Six Desk workspaces, three scoped reports and three cards | Banking Operations, Payout Register, Failed & Pending Payouts, Payout Attempts | Shipped M6 |

## Architecture

```mermaid
flowchart LR
    Producers[staffhub or feeflow] -->|order request| P[Payouts]
    Setup[Banking Setup] --> P
    Setup --> X[Connector Extensions]
    P -->|release and status| I[india_banking]
    X -.->|extends| I
    I --> C[india_banking_connector]
    X -.->|extends| C
    I -->|statement import| BT[ERPNext Bank Transaction]
    BT --> S[Statements]
    S -->|exact withdrawal match| PE[ERPNext Payment Entry]
    P -.->|row status| Producers
    PKI[PKI] --> File[Frappe public File]
```

**How it fits:** a producer owns the reason for paying. Banking owns maker-checker, attempt identity and release policy. ERPNext owns vouchers and allocation. This keeps payroll and student data out of bank connectors, and keeps checkout, card gateways, charge creation and wallet balances out of banking. Submission alone is not payment; a summary row becomes paid on `Processed`.

## Relationship to other repos

| Repo | Direction | Via | Why |
| --- | --- | --- | --- |
| `frappe` / `erpnext` | Needs | Framework plus required `erpnext`; Company, Bank Account, Payment Order, Payment Entry, Journal Entry, Bank Transaction | Permissions, documents, accounting and reconciliation |
| `india_banking` | Needs | `required_apps`, `get_party_summary`, `make_payment`, `get_payment_status` | ERP-side mapping, initiation, polling and statement flow |
| `india_banking_connector` | Needs | `required_apps`, Connector Settings, ICICI/HDFC Connector | Bank transport, credentials, encryption and bank-specific operations |
| [`campuscore`](https://github.com/amansfrappe/campuscore) | Optional | `aufrappe_settings_doctypes`, `campuscore.config.get` | Shared resolver if installed; local parent traversal otherwise |
| [`feeflow`](https://github.com/amansfrappe/feeflow) | Needed by | Declares [`payouts`](https://github.com/amansfrappe/payouts); uses `payouts.api.verify_account`, `create_payment_order` and `aubanking_payout_status_changed` | Refunds and grants, subject to the source-code gap below; not statement settlement matching |
| [`staffhub`](https://github.com/amansfrappe/staffhub) | Optional consumer | `staffhub.hr_core.banking`, `aubanking_payout_sources` | Salary and Reimbursement source handlers receive row outcomes; manual path without banking |

## Settings & configuration model

Set up Company country, bank accounts, India Banking Connector and Connector Settings first. Keep credentials in the dependencies. **Banking Company Settings** overrides **Banking Settings** by Company, following `parent_company` (Branch → School → Group → Single in an institution tree). Enable [payouts](https://github.com/amansfrappe/payouts) only for India leaf Companies. Use Banking Administrator for setup, Bank Payout Maker for preparation and Bank Payout Approver or the configured release role for release. Company and document permissions still apply.

## Install, develop and test

Use a Frappe v16 bench with Python 3.14+, ERPNext already fetched and compatible v16 banking apps. These are upstream sources for the banking prerequisites; skip fetching apps already on the bench. Replace `your-site` with an isolated development site for tests.

```sh
bench get-app https://github.com/aerele/india-banking --branch version-16
bench get-app https://github.com/aerele/india-banking-connector --branch version-16
bench get-app https://github.com/amansfrappe/payouts --branch main
bench --site your-site install-app erpnext
bench --site your-site install-app india_banking
bench --site your-site install-app india_banking_connector
bench --site your-site install-app payouts
bench --site your-site migrate
bench build --app payouts
bench --site your-site run-tests --app payouts
```

From the app root (with pre-commit, or use `uvx pre-commit run --all-files`):

```sh
pre-commit run --all-files
python scripts/check_tests.py payouts
```

Tests live under `payouts/`, including `payouts/tests/`, `connector_extensions/tests/`, `statements/tests/` and next to DocTypes and APIs. Keep the scheduler and long-queue worker running for timed releases. Bank tests use stub HTTP, not live accounts.

## Roadmap: Not built yet

- **M0:** managed dependency branches and a clean-site installation CI job are outside this repository's shipped checks. Its workflow runs lint and test-file checks, not a bank integration environment. Confirm the deployed dependency pair and complete bank UAT separately.
- **M3/M5:** order creation accepts only a Payout Source code synced from `aubanking_payout_sources`. The document stays in the separate source reference. Statement lines settle, fail or reverse the matching payout row for the same Company and bank account, and the same line can be replayed.
- **M2/M3:** no universal name inquiry or HDFC bulk support is supplied here. Registration inquiry is an ICICI document method, not a standalone accounts RPC. Do not infer bank certification from offline coverage.

## Operational reference

### Configuration and release

Banking Settings provides global defaults. Banking Company Settings overrides them
per Company, inheriting through its parents. Blank overrides inherit; Yes and No
explicitly enable or disable boolean settings. Retry overrides are optional
non-negative whole numbers: blank inherits, while "0" explicitly disables
attempts or delay. Values are normalized to numeric strings and the settings
helper returns integers to callers.
Rule tables replace the inherited table as a whole when nonempty.

Use `payouts.banking_setup.settings.get(company, fieldname, default=None)`
for resolved settings and `payouts.api.is_enabled(company)` before consuming
banking features. The latter requires both country India and enabled settings.
Timezone and holiday-list blanks use System Settings and Company respectively.
These are internal Python APIs, not public HTTP endpoints.

The existing ICICI encryption/token extensions and public-file PKI validation
remain available. Their `btb_` fields are retained to preserve connector behavior.
Bank connectors and bank transport remain owned by the required apps.

Connector extensions enforce configured payment windows, select single/bulk mode
per order and track bank outcomes without replacing the dependency's transport.
ICICI Registration Status uses hybrid encryption; statement fetches reuse the
dependency. See [Bank Connectors](payouts/connector_extensions/README.md) for
configuration, supported behavior and milestone boundaries.

Enable banking for each India leaf Company, assign Bank Payout Maker and Bank
Payout Approver, and configure the Company's release role and maker-checker policy.
The creator and submitter cannot release the same order when maker-checker is on.
The release role also needs Payment Order write access and Company permission.
Release, refresh and retry are available on submitted Payment Orders; retries
accept only bank-confirmed Failed or Rejected rows, never unresolved payments.

Consumers call `payouts.api.create_payment_order`,
`create_payment_order_from_bank_entry`, `release_payout`, `refresh_payout_status`,
`retry_payout` and `verify_account`. Account inquiry uses a connector's optional
`verify_account` method; the current ICICI/HDFC connectors require manual
verification by an approver. Verification is cleared when account details change.
Subscribe to `aubanking_payout_status_changed(payment_order, row_id, old, new)`
for the fork's row statuses; Processed means paid.

Payout Source is a global master linked by its exact code. Installed apps register
`aubanking_payout_sources` (a mapping from source code to handler class path) in hooks.
Migration syncs those codes. Vendor and Account Verification are built in, so a
site without another app can still verify an account. Account Verification has
no handler; another app may register one for the same code without creating a
second master. Handler classes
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
`payouts.api.check_payment_window` returns allowed/code/reason/next_open_at/rule;
`is_retry_allowed` returns the aggregate decision and per-row details.

Every attempt uses new row and batch references in the dependency payload; local
Payment Order and summary names stay stable. Replies are mapped back only when
their reference belongs to the current attempt, ignoring old duplicate replies.
No bank transport or GPL dependency code is copied. Unlike the legacy source apps,
invalid windows fail validation instead of silently allowing payments; holiday
search uses the configured calendar without its arbitrary 14-day limit.
The current dependency mapper ignores explicit beneficiary accounts: this app
constructs Payment Entry references and reuses the fork's summary builder instead;
the Journal Entry mapper is reused directly. No dependency code is copied.

### Reporting workspace

Open **Banking Operations** in Desk for Payment Order, Company Settings, connector,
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

## License

MIT. No GPL dependency source is copied into this app. MIT source attribution is
preserved in `THIRD_PARTY_NOTICES`.
