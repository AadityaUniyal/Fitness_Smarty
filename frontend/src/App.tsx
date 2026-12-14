import { lazy } from 'react';
import { Navigate, Route, Routes } from 'react-router-dom';
import { AppLayout } from './components/Layout';
import { Button, Spinner } from './components/ui';
import { useAuth } from './lib/auth';
import { Landing } from './pages/Landing';
import { LogPage } from './pages/Log';
import { LoginPage, RegisterPage } from './pages/Auth';
import { Onboarding } from './pages/Onboarding';
import { ProfilePage } from './pages/Profile';
import { TodayPage } from './pages/Today';

// The two chart pages pull in recharts (~110 kB gzipped); load them only when opened.
const CoachPage = lazy(() => import('./pages/Coach').then((m) => ({ default: m.CoachPage })));
const ProgressPage = lazy(() => import('./pages/Progress').then((m) => ({ default: m.ProgressPage })));

export function App() {
  const { status, user, error, retry } = useAuth();

  if (status === 'loading') return <Spinner label="Opening Smarty" />;

  if (status === 'unreachable') {
    return (
      <div className="mx-auto max-w-md px-4 py-24 text-center">
        <h1 className="text-xl font-semibold">Can't reach Smarty</h1>
        <p className="mt-2 text-stone-600">{error}</p>
        <Button className="mt-6" onClick={retry}>
          Try again
        </Button>
      </div>
    );
  }

  if (status === 'signedOut' || !user) {
    return (
      <Routes>
        <Route path="/" element={<Landing />} />
        <Route path="/login" element={<LoginPage />} />
        <Route path="/register" element={<RegisterPage />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    );
  }

  if (!user.onboarded) {
    return (
      <Routes>
        <Route path="/onboarding" element={<Onboarding />} />
        <Route path="*" element={<Navigate to="/onboarding" replace />} />
      </Routes>
    );
  }

  return (
    <Routes>
      <Route element={<AppLayout />}>
        <Route index element={<TodayPage />} />
        <Route path="log" element={<LogPage />} />
        <Route path="coach" element={<CoachPage />} />
        <Route path="progress" element={<ProgressPage />} />
        <Route path="profile" element={<ProfilePage />} />
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}
