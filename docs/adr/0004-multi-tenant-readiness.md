# ADR 0004: Multi-Tenant Readiness

## Status

Accepted

## Context

Pharma Intelligence is Algeria-first, but the architecture must remain Africa-ready, multi-company capable, and multi-region capable.

## Decision

The platform must be configurable by country and tenant. Tenancy is not implemented yet, but future domain records should be designed with tenant ownership in mind.

Tenant isolation must be enforced centrally rather than repeated manually in scattered business logic.

## Rules

- Do not hard-code Algerian wilayas as fixed application logic.
- Do not hard-code DZD as the only currency.
- Do not hard-code French or Arabic as the only supported languages.
- Do not hard-code Algeria-only phone or address formats into core domain logic.
- Do not embed country-specific tax rules directly into core domain logic.
- Country and tenant variation should live in configuration or reference data where appropriate.

## Consequences

Early domain design must leave room for tenant ownership and country-specific configuration without implementing full tenancy before it is needed.
