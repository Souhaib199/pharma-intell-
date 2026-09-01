# MedixOS Credit Control Workflow

Phase 54 is a bounded B2B receivable workflow for distributor invoices issued to pharmacy customer records. It is operational finance, not a general ledger or a generalized commercial policy engine.

## Terms and invoices

The tenant supplies configurable defaults of 45 payment-term days and 10 grace days. A pharmacy may override either value or disable terms through an authorized finance action. At invoice issuance, the effective term is snapshotted and the due date is calculated from the issue date in the tenant timezone. Historical due dates are never rewritten.

## Collection workflow

Outstanding equals the authoritative invoice total less valid payment allocations. Amounts use `NUMERIC` and `Decimal`. Aging is read-time derived. Finance staff append contact attempts, then explicitly grant grace against an overdue invoice and matching contact. Repeated grace requires `finance.credit_control.grace_extend`, a reason, and an audit event. Expiry raises an escalation-review state; it does not automatically punish or place a hold.

## Holds and orders

A credit hold is a manual, tenant-scoped operational restriction. It does not disable authentication or portal access. New pharmacy orders are checked at both submission and confirmation. An authorized, audited order override is idempotent and applies only to that order; it never releases the customer hold. Hold release is a separate explicit finance action.

## Privacy and boundaries

The internal finance route exposes collection state only to permissioned staff. The pharmacy portal retains its existing invoice view and receives neutral order-blocking messages; internal notes, contact history, grace reasons, and hold reasons are not exposed. Institutional commercial accounts and their credit notes remain in their existing domain. Automatic communications, credit limits, legal recovery, general-ledger postings, and policy automation are deferred pending explicit governance.
