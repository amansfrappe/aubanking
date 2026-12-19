# Bank Connectors

The India Banking Connector extension applies company-inherited settings only when banking is enabled for an India Company. Other companies retain the dependency's behavior.

- Initiation is blocked before HTTP or OTP generation outside the matching Bank Cut-off Rule. Exact Mode of Transfer takes precedence over a blank (all modes) rule. Rules use Banking Timezone and holiday settings. No rules means no additional restriction; the dependency's own transfer windows still apply.
- `aub_transfer_mode` selects Single or Bulk per order; blank uses Default Transfer Mode. Bulk capability comes from Connector Map. Runtime flags are restored after each call. Background per-row requests always use single mode and recheck the window.
- Banking Status reflects bank summary results: Released, Partly Paid, Paid or Failed. An OTP challenge is returned as `otp_required` without marking the order released. Closed windows become Queued with a next-open timestamp; eligible confirmed failures become Retry Scheduled.
- ICICI Registration Status always uses hybrid AES-CBC/RSA, including when Encryption is blank. Success updates Registration Status to Registered; errors preserve the existing state. The endpoint uses the dependency's credentials, request log and response formatter. Other operations retain the configured encryption mode and token behavior.
- ICICI/HDFC duplicate connector validation uses the dependency's account and mode fields. HDFC currently supports single payments only; it is not advertised as bulk capable by this app.

The existing token fields, endpoint whitespace cleanup and PKCS#1 validation remain available. When Encryption is set, ICICI requests also send `x-forwarded-for` with the connector's IP Address, as listed in the v2.6 hybrid mode headers. ICICI statement fetching remains in the dependency, with hybrid decryption covered by offline HTTP-stub tests. Statement dates (DD-MM-YYYY from ICICI) are converted to ISO before Bank Transactions are created, so 05-12 means 5 December. A FAILURE response marks the fetch as Failed with ICICI's message, rather than as an empty successful fetch. A non-200 reply shows the first 500 characters of the bank's error body.

The payout module owns release authorization, attempt history and queue/retry jobs. This extension enforces the window on every initiation path, substitutes attempt-specific bank references in outgoing payloads, and maps current-reference replies back to stable Payment Order Summary rows. Duplicate or terminal-attempt replies cannot overwrite current outcomes. Bulk attempts retain their own file sequence for later status polling.

Tests use generated RSA keys and stub HTTP only; no bank credentials or live bank calls are needed. Bank UAT is still required before production use.
