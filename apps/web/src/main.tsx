/**
 * Placeholder entry point.
 *
 * The previous frontend was deleted wholesale in Stage 0: it had no shared
 * component layer, no data or form library, and 222 lines over 500 characters.
 * Rebuilding page by page would have let those patterns spread into the new
 * code, so the slate is clean on purpose.
 *
 * Stage 1 replaces this file with the real foundation: Tailwind + shadcn/ui,
 * TanStack Query and Table, react-hook-form + zod, an API client generated
 * from the backend OpenAPI schema, AR/FR/EN with RTL, and a scanner primitive.
 *
 * The old screens remain in git history and are the specification for what
 * each page must contain:
 *   git show 2e51631:apps/web/src/features/quality/QualityPage.tsx
 */
import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';

function App() {
  return (
    <main>
      <h1>MedixOS</h1>
      <p>Frontend foundation lands in Stage 1.</p>
    </main>
  );
}

const root = document.getElementById('root');
if (root) {
  createRoot(root).render(
    <StrictMode>
      <App />
    </StrictMode>,
  );
}
