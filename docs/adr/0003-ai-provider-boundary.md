# ADR 0003: AI Provider Boundary

## Status

Accepted

## Context

The platform will use AI features over time, including document intelligence, voice ordering, and future agents. Provider choice must not control business architecture.

## Decision

Business logic must depend on an internal AI gateway interface, not directly on provider SDKs.

```text
Business Logic
      ↓
AI Gateway Interface
      ↓
Provider Adapters
      ├── OpenAI
      ├── Gemini
      ├── Anthropic
      └── Local Open-Source Models
```

## Rules

- No business module directly imports a provider SDK.
- Provider switching must not require rewriting domain logic.
- AI must never receive unrestricted database access.
- Future agents must use controlled backend tools or services.
- High-impact actions require application-level authorization.
- AI outputs are not automatically trusted as system truth.
- Local and on-premise AI must remain possible.

## Consequences

AI provider adapters may be added later, but the first AI implementation must honor this boundary.
