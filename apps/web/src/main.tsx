import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';

import './lib/i18n';
import './styles/index.css';
import { AppShell } from './app/AppShell';
import { ReceivingPage } from './features/quality/ReceivingPage';
import { PortalApp } from './features/portal/PortalApp';

const queryClient = new QueryClient({
  defaultOptions: {
    queries: { staleTime: 30_000, retry: 1, refetchOnWindowFocus: false },
  },
});

// Until routing lands, the surface is chosen by query string. The internal
// workspace and the pharmacy portal are different audiences with different
// authentication, so they are separate trees rather than one app with flags.
const params = new URLSearchParams(window.location.search);
const view = params.get('view');
const tab = params.get('tab') === 'search' ? 'search' : 'home';

const root = document.getElementById('root');
if (root) {
  createRoot(root).render(
    <StrictMode>
      <QueryClientProvider client={queryClient}>
        {view === 'portal' ? (
          <PortalApp tab={tab} />
        ) : (
          <AppShell>
            <ReceivingPage />
          </AppShell>
        )}
      </QueryClientProvider>
    </StrictMode>,
  );
}
