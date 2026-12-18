import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { ApiError } from '@/lib/api';

const mocks = vi.hoisted(() => ({
  authFeatures: vi.fn(),
  forgotPassword: vi.fn(),
  resetPassword: vi.fn(),
  login: vi.fn(),
  googleSignIn: vi.fn(),
  navigate: vi.fn(),
}));

vi.mock('@/lib/auth', () => ({
  useAuth: () => ({ login: mocks.login, resetPassword: mocks.resetPassword, googleSignIn: mocks.googleSignIn }),
}));
// Google's script never loads in tests: a stand-in button hands back a fixed credential.
vi.mock('@/components/GoogleButton', () => ({
  GoogleButton: ({ onCredential }: { onCredential: (c: string) => void }) => (
    <button type="button" onClick={() => onCredential('google-id-token')}>
      Sign in with Google
    </button>
  ),
}));
vi.mock('@/lib/api', async (importOriginal) => {
  const real = await importOriginal<typeof import('@/lib/api')>();
  return {
    ...real,
    api: { ...real.api, authFeatures: mocks.authFeatures, forgotPassword: mocks.forgotPassword },
  };
});
vi.mock('react-router-dom', async (importOriginal) => {
  const real = await importOriginal<typeof import('react-router-dom')>();
  return { ...real, useNavigate: () => mocks.navigate };
});

const { ForgotPasswordPage, LoginPage, ResetPasswordPage } = await import('./Auth');

const inRouter = (node: React.ReactNode) => render(<MemoryRouter>{node}</MemoryRouter>);

describe('password reset pages', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    window.history.replaceState(null, '', '/');
  });

  it('offers "Forgot your password?" only when the server can send email', async () => {
    mocks.authFeatures.mockResolvedValue({ password_reset: true });
    const first = inRouter(<LoginPage />);
    expect(await screen.findByRole('link', { name: 'Forgot your password?' })).toHaveAttribute(
      'href',
      '/forgot-password',
    );
    first.unmount();
    mocks.authFeatures.mockResolvedValue({ password_reset: false });
    inRouter(<LoginPage />);
    await waitFor(() => expect(mocks.authFeatures).toHaveBeenCalledTimes(2));
    expect(screen.queryByRole('link', { name: 'Forgot your password?' })).not.toBeInTheDocument();
  });

  it('asks for a link and shows the same answer whether or not the account exists', async () => {
    mocks.forgotPassword.mockResolvedValue({ detail: 'If that email has an account, a reset link is on its way.' });
    inRouter(<ForgotPasswordPage />);
    fireEvent.change(screen.getByLabelText('Email'), { target: { value: ' asha@example.com ' } });
    fireEvent.click(screen.getByRole('button', { name: 'Send reset link' }));
    expect(await screen.findByRole('status')).toHaveTextContent('a reset link is on its way');
    expect(mocks.forgotPassword).toHaveBeenCalledWith('asha@example.com');
  });

  it('reads the token from the link, hides it from the address bar and signs in with the new password', async () => {
    window.history.replaceState(null, '', '/reset-password#token=abc123-token-from-email');
    mocks.resetPassword.mockResolvedValue(undefined);
    inRouter(<ResetPasswordPage />);
    await waitFor(() => expect(window.location.hash).toBe(''));
    fireEvent.change(screen.getByLabelText('New password'), { target: { value: 'new password 1' } });
    fireEvent.change(screen.getByLabelText('Type it again'), { target: { value: 'new password 2' } });
    fireEvent.click(screen.getByRole('button', { name: 'Save and sign in' }));
    expect(await screen.findByText("The two passwords don't match.")).toBeInTheDocument();
    expect(mocks.resetPassword).not.toHaveBeenCalled();
    fireEvent.change(screen.getByLabelText('Type it again'), { target: { value: 'new password 1' } });
    fireEvent.click(screen.getByRole('button', { name: 'Save and sign in' }));
    await waitFor(() => expect(mocks.resetPassword).toHaveBeenCalledWith('abc123-token-from-email', 'new password 1'));
    expect(mocks.navigate).toHaveBeenCalledWith('/');
  });

  it('explains an expired link and a missing one', async () => {
    window.history.replaceState(null, '', '/reset-password#token=old-token-123456789012');
    mocks.resetPassword.mockRejectedValue(new ApiError(400, 'This reset link is invalid or has expired.'));
    const first = inRouter(<ResetPasswordPage />);
    fireEvent.change(screen.getByLabelText('New password'), { target: { value: 'new password 1' } });
    fireEvent.change(screen.getByLabelText('Type it again'), { target: { value: 'new password 1' } });
    fireEvent.click(screen.getByRole('button', { name: 'Save and sign in' }));
    expect(await screen.findByText(/invalid or has expired/)).toBeInTheDocument();
    first.unmount();
    inRouter(<ResetPasswordPage />);
    expect(screen.getByText('Link missing')).toBeInTheDocument();
  });
});

describe('Google sign-in', () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it('is hidden when the server has no Google client id', async () => {
    mocks.authFeatures.mockResolvedValue({ password_reset: false, google_client_id: null });
    inRouter(<LoginPage />);
    await waitFor(() => expect(mocks.authFeatures).toHaveBeenCalled());
    expect(screen.queryByRole('button', { name: 'Sign in with Google' })).not.toBeInTheDocument();
  });

  it('signs in with the Google credential and goes home', async () => {
    mocks.authFeatures.mockResolvedValue({ password_reset: false, google_client_id: 'abc.apps.googleusercontent.com' });
    mocks.googleSignIn.mockResolvedValue(undefined);
    inRouter(<LoginPage />);
    fireEvent.click(await screen.findByRole('button', { name: 'Sign in with Google' }));
    await waitFor(() => expect(mocks.navigate).toHaveBeenCalledWith('/'));
    expect(mocks.googleSignIn).toHaveBeenCalledWith('google-id-token');
  });

  it('shows the server\'s reason when Google sign-in is refused', async () => {
    mocks.authFeatures.mockResolvedValue({ password_reset: false, google_client_id: 'abc.apps.googleusercontent.com' });
    mocks.googleSignIn.mockRejectedValue(new ApiError(409, 'This email is linked to another Google account'));
    inRouter(<LoginPage />);
    fireEvent.click(await screen.findByRole('button', { name: 'Sign in with Google' }));
    expect(await screen.findByText('This email is linked to another Google account')).toBeInTheDocument();
    expect(mocks.navigate).not.toHaveBeenCalled();
  });
});

describe('signing in again before a sensitive action', () => {
  const back = { pathname: '/login', state: { returnTo: '/me', reauth: true } };

  beforeEach(() => {
    vi.clearAllMocks();
  });

  it('says why, and goes back to Me after a password sign-in', async () => {
    mocks.authFeatures.mockResolvedValue({ password_reset: false, google_client_id: null });
    mocks.login.mockResolvedValue(undefined);
    render(
      <MemoryRouter initialEntries={[back]}>
        <LoginPage />
      </MemoryRouter>,
    );
    expect(screen.getByRole('status')).toHaveTextContent('sign in again to finish what you started');
    fireEvent.change(screen.getByLabelText('Email'), { target: { value: 'asha@example.com' } });
    fireEvent.change(screen.getByLabelText('Password'), { target: { value: 'correct horse' } });
    fireEvent.click(screen.getByRole('button', { name: 'Sign in' }));
    await waitFor(() => expect(mocks.navigate).toHaveBeenCalledWith('/me'));
  });

  it('goes back to Me after a Google sign-in', async () => {
    mocks.authFeatures.mockResolvedValue({ password_reset: false, google_client_id: 'abc.apps.googleusercontent.com' });
    mocks.googleSignIn.mockResolvedValue(undefined);
    render(
      <MemoryRouter initialEntries={[back]}>
        <LoginPage />
      </MemoryRouter>,
    );
    fireEvent.click(await screen.findByRole('button', { name: 'Sign in with Google' }));
    await waitFor(() => expect(mocks.navigate).toHaveBeenCalledWith('/me'));
  });

  it('never follows a return address that leaves the app', async () => {
    mocks.authFeatures.mockResolvedValue({ password_reset: false, google_client_id: null });
    mocks.login.mockResolvedValue(undefined);
    render(
      <MemoryRouter initialEntries={[{ pathname: '/login', state: { returnTo: '//evil.example/me' } }]}>
        <LoginPage />
      </MemoryRouter>,
    );
    expect(screen.queryByRole('status')).not.toBeInTheDocument();
    fireEvent.change(screen.getByLabelText('Email'), { target: { value: 'asha@example.com' } });
    fireEvent.change(screen.getByLabelText('Password'), { target: { value: 'correct horse' } });
    fireEvent.click(screen.getByRole('button', { name: 'Sign in' }));
    await waitFor(() => expect(mocks.navigate).toHaveBeenCalledWith('/'));
  });
});
