# ADR 0014: Communications Outbox and Token Security

## Decision

Transactional email uses a PostgreSQL outbox. A delivery is claimed with
`FOR UPDATE SKIP LOCKED`, marked `processing`, and leased before any SMTP call.
The claim transaction is committed before network I/O. Attempts use bounded
exponential backoff and end in `dead_letter` after the configured maximum.

One-time verification, reset, and invitation tokens remain hashed in their
domain tables. The outbox stores no raw token in metadata or logs. When a
configured email provider requires deferred delivery, the minimal template
payload is encrypted with an application-managed Fernet key before persistence.
The key is required for SMTP production configuration and must be supplied
through the deployment secret manager. This provides pragmatic at-least-once
delivery; a worker crash after provider acceptance and before the final status
commit can still cause a retry, so provider idempotency/message IDs should be
used where supported.

Email templates are controlled, plain text, and contain only the minimum secure
link information. User-controlled HTML is never rendered as email content.
Email is optional: without SMTP, business transactions commit and the worker
records a bounded operational failure instead of blocking the API.
