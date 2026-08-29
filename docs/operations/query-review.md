# Query and Index Review

Current tenant-scoped and marketplace access paths use composite ownership predicates and bounded pagination. Existing indexes cover session expiry/token lookup, tenant ownership, notification scope, marketplace reservation expiry, communication status/retry scheduling, recipient lookup, and idempotency/deduplication keys.

The Phase 41 additions index verification expiry, consumer preference ownership, fulfillment operation grouping, and communication retry state. Query plans should be rechecked with production-sized data before changing indexes. Add indexes only from measured plans; avoid indexing private payload columns or duplicating low-selectivity indexes.
