import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';

import './lib/i18n';
import './styles/index.css';
import { AppShell } from './app/AppShell';
import { ReceivingPage } from './features/quality/ReceivingPage';

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 30_000,
      retry: 1,
      refetchOnWindowFocus: false,
    },
  },
});

const root = document.getElementById('root');
if (root) {
  createRoot(root).render(
    <StrictMode>
      <QueryClientProvider client={queryClient}>
        <AppShell>
          <ReceivingPage />
        </AppShell>
      </QueryClientProvider>
    </StrictMode>,
  );
}
