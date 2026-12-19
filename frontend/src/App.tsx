import { AlertTriangle } from 'lucide-react';
import { Suspense } from 'react';
import { Navigate, Route, Routes } from 'react-router-dom';
import { AppLayout } from './components/Layout';
import { Button, Spinner } from './components/ui';
import { useAuth } from './lib/auth';
import { Landing } from './pages/Landing';
import { LogPage } from './pages/Log';
import { ForgotPasswordPage, LoginPage, RegisterPage, ResetPasswordPage } from './pages/Auth';
import { MePage } from './pages/Me';
import { Onboarding } from './pages/Onboarding';
import { PrivacyPage, PublicPrivacyPage } from './pages/Privacy';
import { EatPage } from './pages/Eat';
import { HomePage } from './pages/Home';
import { lazyRetry } from './lib/lazyRetry';

// The coach page pulls in recharts (~110 kB gzipped); load it only when opened.
const CoachPage = lazyRetry(() => import('./pages/Coach').then((m) => ({ default: m.CoachPage })));
const TrainPage = lazyRetry(() => import('./pages/Train').then((m) => ({ default: m.TrainPage })));
const WorkoutPage = lazyRetry(() => import('./pages/Workout').then((m) => ({ default: m.WorkoutPage })));
const GoalPage = lazyRetry(() => import('./pages/Goal').then((m) => ({ default: m.GoalPage })));
const LabelPage = lazyRetry(() => import('./pages/Label').then((m) => ({ default: m.LabelPage })));
// Sakhi, the women's section, has its own fonts and styles; none of it loads until someone opens it.
const SakhiLayout = lazyRetry(() => import('./her/SakhiLayout').then((m) => ({ default: m.SakhiLayout })));
const SakhiHomePage = lazyRetry(() => import('./her/SakhiHome').then((m) => ({ default: m.SakhiHomePage })));
const NourishPage = lazyRetry(() => import('./her/Nourish').then((m) => ({ default: m.NourishPage })));
const CyclePage = lazyRetry(() => import('./her/Cycle').then((m) => ({ default: m.CyclePage })));
const MotherPage = lazyRetry(() => import('./her/Mother').then((m) => ({ default: m.MotherPage })));
const PatternsPage = lazyRetry(() => import('./her/Patterns').then((m) => ({ default: m.PatternsPage })));

export function App() {
  const { status, user, error, retry } = useAuth();

  if (status === 'loading') return <Spinner label="Opening Smarty" />;

  if (status === 'unreachable') {
    return (
      <div className="mx-auto flex max-w-md flex-col items-center px-4 py-24 text-center">
        <AlertTriangle className="size-12 text-tomato" aria-hidden />
        <h1 className="mt-4 text-2xl font-extrabold">Can't reach Smarty</h1>
        <p className="mt-2 text-muted">{error}</p>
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
        <Route path="/forgot-password" element={<ForgotPasswordPage />} />
        <Route path="/reset-password" element={<ResetPasswordPage />} />
        <Route path="/privacy" element={<PublicPrivacyPage />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    );
  }

  if (!user.onboarded) {
    return (
      <Routes>
        <Route path="/onboarding" element={<Onboarding />} />
        <Route path="/privacy" element={<PublicPrivacyPage />} />
        <Route path="*" element={<Navigate to="/onboarding" replace />} />
      </Routes>
    );
  }

  return (
    <Routes>
      <Route element={<AppLayout />}>
        <Route index element={<HomePage />} />
        <Route path="eat" element={<EatPage />} />
        <Route path="log" element={<LogPage />} />
        <Route path="progress" element={<CoachPage />} />
        <Route path="train" element={<TrainPage />} />
        <Route path="train/live" element={<WorkoutPage />} />
        <Route path="goal" element={<GoalPage />} />
        <Route path="me" element={<MePage />} />
        <Route path="label" element={<LabelPage />} />
        <Route path="privacy" element={<PrivacyPage />} />
        {/* Old addresses: Coach became Progress, and the meal plan moved under Eat. */}
        <Route path="coach" element={<Navigate to="/progress" replace />} />
        <Route path="plan" element={<Navigate to="/eat?view=plan" replace />} />
        <Route path="profile" element={<Navigate to="/me" replace />} />
        {/* Just finished onboarding: this renders before navigate('/goal') lands, so send it there too. */}
        <Route path="onboarding" element={<Navigate to="/goal" replace />} />
      </Route>
      <Route
        path="her"
        element={
          <Suspense fallback={<Spinner label="Opening Sakhi" />}>
            <SakhiLayout />
          </Suspense>
        }
      >
        <Route index element={<SakhiHomePage />} />
        <Route path="nourish" element={<NourishPage />} />
        <Route path="cycle" element={<CyclePage />} />
        <Route path="baby" element={<MotherPage />} />
        <Route path="patterns" element={<PatternsPage />} />
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}
