# Bank Payouts

Payment Order and bank transport remain owned by the required banking apps.
Consumers first call `aubanking.api.is_enabled(company)`, then the creation,
release, status and retry APIs described in the root README.

Release checks Company permissions and maker-checker, queues closed windows,
and records Payout Attempts with fresh bank references. Scheduler jobs run every
five minutes, enqueue deduplicated long-queue work and recheck the recorded
approver's permissions. Only confirmed Failed/Rejected rows may be retried;
timeouts remain unresolved until bank status polling resolves them.

Banking Settings and Company overrides control windows, holiday calendars,
maximum retries and delay. Blank mode means all transfer modes; zero maximum
retries disables retry. Attempt history is visible on Payment Order.

AU Banking contains Payout Register, Failed & Pending Payouts and Payout Attempts
reports and three scoped number cards. Filter by Company, source, bank status,
transfer mode, dates or order. Pending age and failure kind are available where
relevant. Reports preserve Company currency and never include unreadable Companies.
The monthly paid amount card is single-Company; choose Company in its filters.
