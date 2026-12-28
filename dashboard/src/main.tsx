// Starts the dashboard: the theme, the error reports, the query cache, and then the app.
import '@fontsource-variable/geist';
import '@fontsource-variable/geist-mono';
import './index.css';
import { QueryClientProvider } from '@tanstack/react-query';
import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import { BrowserRouter } from 'react-router';
import { App } from './app';
import { ConfirmProvider } from './components/confirm';
import { TooltipProvider } from './components/tooltip';
import { ApiError } from './lib/api';
import { startErrorReports } from './lib/error-report';
import { createQueryClient } from './lib/query-client';
import { applyTheme, loadTheme } from './lib/theme';

applyTheme(loadTheme());
startErrorReports();

const queryClient = createQueryClient();

// The session is over: back to the sign-in page. The member store has its own sign-in.
queryClient.getQueryCache().subscribe((event) => {
  const { error } = event.query.state;
  const isSignedOut = error instanceof ApiError && error.status === 401;
  const hasOwnSignIn = location.pathname === '/login' || location.pathname.startsWith('/store/');
  if (isSignedOut && !hasOwnSignIn) location.assign('/login');
});

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <TooltipProvider>
      <ConfirmProvider>
        <QueryClientProvider client={queryClient}>
          <BrowserRouter>
            <App />
          </BrowserRouter>
        </QueryClientProvider>
      </ConfirmProvider>
    </TooltipProvider>
  </StrictMode>,
);
