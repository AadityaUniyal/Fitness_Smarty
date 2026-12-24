import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import { BrowserRouter } from 'react-router-dom';
import { App } from './App';
import { enableMotion } from './components/motion';
import { ErrorBoundary } from './components/ui';
import { WakeBanner } from './components/WakeBanner';
import { AuthProvider } from './lib/auth';
import { installErrorReporting } from './lib/report';
import { serviceWorkerUrl } from './lib/trustedTypes';
import './index.css';

enableMotion();
installErrorReporting();

if ('serviceWorker' in navigator) {
  if (import.meta.env.PROD) {
    // Registration can fail (private windows, some in-app and automated browsers); the app works the same without
    // the worker, only without offline start, so a failure isn't reported as a crash.
    window.addEventListener('load', () => {
      navigator.serviceWorker.register(serviceWorkerUrl('/sw.js')).catch(() => {});
    });
  } else {
    // A worker left over from a production preview would serve stale modules to the dev server.
    void navigator.serviceWorker.getRegistrations().then((regs) => regs.forEach((r) => void r.unregister()));
  }
}

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <ErrorBoundary>
      <BrowserRouter>
        <AuthProvider>
          <App />
        </AuthProvider>
      </BrowserRouter>
      <WakeBanner />
    </ErrorBoundary>
  </StrictMode>,
);
