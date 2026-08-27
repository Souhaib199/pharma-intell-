# Frontend Architecture

The web application is a React and Vite client for the modular-monolith API. It is organized around application concerns, shared UI primitives, and feature ownership rather than a generic page template.

## Boundaries

- `app/` owns routing and the authenticated application shell.
- `auth/` owns cookie-session restoration, login, logout, and capability-aware UX state.
- `api/` owns typed HTTP calls, safe error mapping, credentials, and CSRF headers.
- `components/ui/` owns small reusable interaction primitives such as dialogs, status badges, loading states, and toasts.
- `features/admin/` owns tenant administration screens and their view-specific state.
- Fulfillment and logistics screens use typed API functions and display server-authoritative order, stock, delivery, and vehicle state; the client does not perform inventory transitions locally.
- Finance screens use typed API functions and display server-authoritative invoice, payment, and receivables state; the client never calculates or persists commercial totals.
- The browser never stores passwords or session tokens. The backend remains authoritative for authentication, tenant scope, permissions, and lockout protection.

## Interaction Safeguards

- Editable forms register dirty state centrally. Route changes, modal dismissal, and browser unload warn before discarding changes; successful saves clear the guard. The purchase-order composer stores only an explicitly scoped, non-sensitive draft in local storage and clears it after successful creation.
- Lifecycle actions that can consume stock, dispatch, deliver, deactivate, cancel, or delete use explicit controls and server-side permission/state checks. Owner-safe delete buttons are visible on supported master-data and draft-document screens only; operational history never gets a hard-delete control.
- Hard-delete confirmation names the record and states that the action is permanent. A blocked delete maps to the safe server message about business history and leaves the existing deactivate/archive or cancel action available.
- After a successful delete, detail screens navigate to their list and list screens refresh without a full page reload. The delete flow is intentionally separate from dirty-form prompts so an explicit confirmed delete is not accidentally blocked.
- The application supports Light, Dark, and System appearance settings. The preference is local UI state only, stored in local storage, and applied before paint to avoid a theme flash.
- Purchasing screens use server-authoritative totals and lifecycle state. Receiving submits an idempotency key and never mutates inventory locally; the API response is the source of truth.
- The authenticated shell keeps the theme selector in the sidebar footer, with a scrollable navigation region so the full operational menu remains reachable on short screens.

## Session and Security

The app restores the server-side cookie session through `GET /api/v1/auth/me`. Effective permission codes are returned for capability-aware presentation only; hidden controls are not an authorization boundary. State-changing requests include the CSRF token from the non-HttpOnly CSRF cookie through the centralized API client.

API errors are mapped to safe user-facing messages. A 401 response clears the client session state and returns protected routes to the login screen. Server internals, credentials, tokens, and sensitive operational data are not logged or displayed.

## Product Surface

The initial authenticated surface is the Administration Console: overview, organization, users, roles and permissions, and the read-only audit trail. Successful responses remain resource-oriented and each feature owns its loading, empty, validation, permission, and error states. Future pharmaceutical workflows should be added as separate feature modules without moving authorization or tenant trust into the client.
