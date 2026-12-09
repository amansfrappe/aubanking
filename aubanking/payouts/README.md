# Bank Payouts

Payment Order and payment transport remain owned by the required banking apps. This module exposes their existing Desk records; no payout release, retry or maker-checker implementation is added in the skeleton milestone. Consumers first call aubanking.api.is_enabled(company).
