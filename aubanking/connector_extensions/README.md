# Bank Connectors

The India Banking Connector extension applies company-inherited settings only when banking is enabled for an India Company. Other companies retain the dependency's behavior.

- Initiation is blocked before HTTP or OTP generation outside the matching Bank Cut-off Rule. Exact Mode of Transfer takes precedence over a blank (all modes) rule. Rules use Banking Timezone and holiday settings. No rules means no additional restriction; the dependency's own transfer windows still apply.
- `aub_transfer_mode` selects Single or Bulk per order; blank uses Default Transfer Mode. Bulk capability comes from Connector Map. Runtime flags are restored after each call. Background per-row requests always use single mode and recheck the window.
- Banking Status reflects bank summary results: Released, Partly Paid, Paid or Failed. An OTP challenge is returned as `otp_required` without marking the order released. Blocked requests record Blocked by Window.
- ICICI Registration Status always uses hybrid AES-CBC/RSA, including when Encryption is blank. Success updates Registration Status to Registered; errors preserve the existing state. The endpoint uses the dependency's credentials, request log and response formatter. Other operations retain the configured encryption mode and token behavior.
- ICICI/HDFC duplicate connector validation uses the dependency's account and mode fields. HDFC currently supports single payments only; it is not advertised as bulk capable by this app.

The existing token fields, endpoint whitespace cleanup and PKCS#1 validation remain available. ICICI statement fetching remains in the dependency, with hybrid decryption covered by offline HTTP-stub tests.

This milestone does not release payouts, emit payout-source hooks, append attempts, dispatch queues or retry payments. Those belong to M3–M5. The four Payment Order tracking fields needed by this connector are installed now; the rest of the payout fields remain with their milestones.

Tests use generated RSA keys and stub HTTP only; no bank credentials or live bank calls are needed. Bank UAT is still required before production use.
