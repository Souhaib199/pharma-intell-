# MedixOS Legacy Policy Gap Analysis

Scope: comparison of the supplied legacy commercial, stock, payment, quality, governance, and emergency rules against the current codebase. This document is an audit, not a policy engine. “Implemented” means a matching server-authoritative behavior was found; UI copy or a manually entered value is not treated as enforcement.

## Classification

- **ALREADY IMPLEMENTED**: matching behavior exists in current code.
- **PARTIALLY IMPLEMENTED**: some supporting records/workflow exist, but the rule is incomplete.
- **NOT IMPLEMENTED**: no matching behavior found.
- **DIFFERENT**: current behavior intentionally differs.
- **AMBIGUOUS**: the supplied rule needs an owner decision before implementation.
- **POLICY / LEGAL REVIEW**: implementation needs documented policy/legal approval.
- **NOT RECOMMENDED**: unsafe or opaque automation should not be implemented as stated.

## Commercial Policy

| Legacy rule | Classification | Current code / gap |
| --- | --- | --- |
| Record precise supplier acquisition costs | PARTIALLY IMPLEMENTED | Purchase/receiving and product cost fields exist; completeness and historical cost policy need review. |
| Imported products: 10% margin | NOT IMPLEMENTED | No central imported-margin policy was found. |
| Local products: 22–30% margin | NOT IMPLEMENTED | No central local-margin policy was found. |
| Add 2% for glass, cold storage, carton over 10 kg, or special buying | NOT IMPLEMENTED / AMBIGUOUS | Criteria, stacking, evidence, and rounding are unspecified. |
| Build a centralized policy engine later | RECOMMENDED NEXT DESIGN | Do not add ad hoc calculations. Prefer tenant-scoped, versioned, effective-dated draft/active/retired policies with RBAC, approval, audit, simulation, and no historical mutation. |

## Stock Allocation and Availability

| Legacy rule | Classification | Current code / gap |
| --- | --- | --- |
| Allocate 80% stock to regular clients and 20% to new clients | NOT IMPLEMENTED / AMBIGUOUS | Allocation and FEFO exist, but this commercial quota is not a current rule; define scope and release behavior first. |
| Release unused regular-client allocation | NOT IMPLEMENTED | No timed release workflow found. |
| Rare/shortage: 80% active clients proportional to revenue, 20% prospecting with cross-purchase | NOT IMPLEMENTED / POLICY / LEGAL REVIEW | No shortage allocator; revenue fairness, prospecting, and medicine access implications need approval. |
| Supplements, parapharmacy, and non-reimbursable items are exempt | AMBIGUOUS | Product categories exist, but the precise exemption and downstream policy effects are not centrally enforced. |
| Dormant customer over two months: urgent destocking, -50% margin, remove restrictions | NOT IMPLEMENTED / NOT RECOMMENDED | No dormant policy. Automatic destocking, pricing, and restriction removal are high-impact and require human approval. |
| Near expiry at six months: -15% margin every two weeks | NOT IMPLEMENTED / AMBIGUOUS | Expiry attention exists, but no recurring margin ladder or promotion policy. Define whether “six months” is inclusive and who approves price changes. |
| Safety stock: 70% consumed / 30% remaining | NOT IMPLEMENTED / AMBIGUOUS | Inventory balances and reorder policies exist; this ratio lacks product, location, demand, and time-window semantics. |

## Pricing and Discounts

| Legacy rule | Classification | Current code / gap |
| --- | --- | --- |
| 1m DZD volume: 5% per million | NOT IMPLEMENTED / AMBIGUOUS | Pricing exists, but threshold, progressive/flat calculation, period, tax, and cap are undefined. |
| 5m DZD volume: 7% per million | NOT IMPLEMENTED / AMBIGUOUS | Same ambiguity; rules appear overlapping and require an owner decision. |
| DZD-specific pricing | DIFFERENT | Tenant currency defaults to DZD but currency is configurable; do not hard-code Algeria-only behavior. |

## Organization and Payment Governance

| Legacy rule | Classification | Current code / gap |
| --- | --- | --- |
| General Director → Commercial Branch Manager → Accountant hierarchy | PARTIALLY IMPLEMENTED | Roles/permissions and approval fields exist, but this exact organizational hierarchy is not a universal enforced chain. |
| Payment by bank or cash | PARTIALLY IMPLEMENTED | Payment methods include operational methods, but accounting evidence/reconciliation policy is incomplete. |
| Payment term 45 days | IMPLEMENTED WITH REVIEW BOUNDARY | Phase 54 provides configurable tenant default and pharmacy override, with an invoice-time snapshot and immutable historical due date. |
| Ten-day grace period after contact | IMPLEMENTED WITH REVIEW BOUNDARY | Phase 54 provides append-only contact evidence and explicit, permissioned grace; legal recovery and policy ownership remain outside the platform. |
| Legal recovery after non-payment | NOT IMPLEMENTED / POLICY / LEGAL REVIEW | Requires jurisdictional process, authorization, and audit; never autonomous. |
| Customer restrictions/suspension for cancellation, late payment, disputes, or abuse | PARTIALLY IMPLEMENTED | Status/restriction concepts exist in some domains; a single cross-domain policy is not complete. |
| No autonomous punishment | ALREADY IMPLEMENTED AS DESIGN RULE | Current authorization and service boundaries do not grant AI autonomous sanction authority; preserve human approval and appeal/audit paths. |

## Returns, Recall, and Quality

| Legacy rule | Classification | Current code / gap |
| --- | --- | --- |
| B2B returns only for delivery nonconformity, company preparation error, or transport damage within 48 hours | PARTIALLY IMPLEMENTED / POLICY / LEGAL REVIEW | Return records and controls exist, but the exact reason set, 48-hour clock, evidence, and customer segment enforcement need verification. |
| Supplier return: received → quarantine → QC → accepted/rejected → supplier return → inventory adjustment/claim | IMPLEMENTED WITH REVIEW BOUNDARY | Phase 53 adds bounded dispositions, structured rejection reasons, approval-before-dispatch, distinct immutable supplier-return movements, partial shipments, supplier acknowledgement, supplier claims, and replacement linkage. Accounting settlement and supplier integrations remain external/reviewed. |
| Recall notice | NOT IMPLEMENTED | No complete recall case root was found. |
| Identify affected products and batches | PARTIALLY IMPLEMENTED | Product/batch records can support identification, but no recall case/query workflow exists. |
| Block sale and allocation | PARTIALLY IMPLEMENTED | Quality/rejection/quarantine can block availability in relevant contexts; recall-specific blocking is missing. |
| Notify customers | PARTIALLY IMPLEMENTED | Notification/event foundations exist; recall-targeted recipient selection and delivery tracking are missing. |
| Create notifications/tasks | NOT IMPLEMENTED | Generic notifications exist, but recall tasks and ownership are absent. |
| Customer acknowledgement | NOT IMPLEMENTED | No recall acknowledgement record or deadline workflow. |
| Track quantities returned/quarantined and issue credit | PARTIALLY IMPLEMENTED | Returns, quarantine, finance, and credit-note pieces exist separately; no recall-linked reconciliation. |
| Complete and audit recall | NOT IMPLEMENTED | This is a high-priority safety gap. Do not claim recall compliance. |

The complete recall flow should be a dedicated reviewed workflow: notice → affected scope → block sale/allocation → customer notification → assigned tasks/acknowledgements → return/quarantine quantities → credit/reconciliation → closure and immutable audit evidence.

## Emergency and Accounting Governance

| Legacy rule | Classification | Current code / gap |
| --- | --- | --- |
| Force majeure emergency hold mode | NOT IMPLEMENTED / NOT RECOMMENDED | No emergency mode. If added, it should pause selected actions with explicit operator controls, expiry, reason, and audit; never destructively mutate data automatically. |
| Accounting governance | PARTIALLY IMPLEMENTED | Operational invoice/payment/receivable controls exist; formal accounting governance and ledger integration do not. |
| Distinguish operating finance from general ledger | ALREADY IMPLEMENTED AS DOCUMENTED BOUNDARY | Current finance is operational. A general ledger must be a separately approved integration/domain. |

## Decision Required Before Policy Automation

The platform should not encode the legacy percentages, margins, discounts, dormancy actions, or restrictions until policy owners define jurisdiction, tenant scope, versioning, effective dates, rounding, tax treatment, exceptions, evidence, approval roles, simulation, and historical immutability. The recall gap is the first safety-critical workflow to prioritize, separately from a generalized commercial policy engine.
