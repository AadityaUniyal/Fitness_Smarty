import { act, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { ApiError, tokenStore } from './api';

const mocks = vi.hoisted(() => ({ me: vi.fn(), logout: vi.fn(), renew: vi.fn(), addToLog: vi.fn() }));

vi.mock('./api', async (importOriginal) => {
  const real = await importOriginal<typeof import('./api')>();
  return {
    ...real,
    api: { ...real.api, me: mocks.me, logout: mocks.logout, addToLog: mocks.addToLog },
    renewSessionIfOld: mocks.renew,
  };
});

const { AuthProvider, useAuth } = await import('./auth');
const { outbox } = await import('./outbox');

function Probe() {
  const { status, signOut } = useAuth();
  return (
    <div>
      <p>status: {status}</p>
      <button type="button" onClick={signOut}>
        Sign out
      </button>
    </div>
  );
}

async function signedIn() {
  render(
    <AuthProvider>
      <Probe />
    </AuthProvider>,
  );
  await screen.findByText('status: signedIn');
}

describe('AuthProvider', () => {
  beforeEach(() => {
    localStorage.clear();
    vi.clearAllMocks();
    tokenStore.set('device-token');
    mocks.me.mockResolvedValue({ id: 7, name: 'Asha', is_demo: false });
    mocks.renew.mockResolvedValue(undefined);
  });

  it('ends the session on the server, sending the token before it is cleared', async () => {
    let tokenWhenCalled: string | null = null;
    mocks.logout.mockImplementation(async () => {
      tokenWhenCalled = tokenStore.get();
    });
    await signedIn();
    fireEvent.click(screen.getByRole('button', { name: 'Sign out' }));

    expect(mocks.logout).toHaveBeenCalledOnce();
    expect(tokenWhenCalled).toBe('device-token');
    expect(tokenStore.get()).toBeNull();
    expect(screen.getByText('status: signedOut')).toBeInTheDocument();
  });

  it('still signs out at once when the server can’t be reached', async () => {
    let finish: (e: unknown) => void = () => undefined;
    mocks.logout.mockReturnValue(new Promise((_resolve, reject) => (finish = reject)));
    await signedIn();
    fireEvent.click(screen.getByRole('button', { name: 'Sign out' }));

    expect(screen.getByText('status: signedOut')).toBeInTheDocument(); // without waiting for the server
    expect(tokenStore.get()).toBeNull();
    await act(async () => finish(new ApiError(0, "Can't reach the server.")));
    expect(screen.getByText('status: signedOut')).toBeInTheDocument();
  });

  it('does not call the server when the token was already refused', async () => {
    mocks.me.mockRejectedValue(new ApiError(401, 'Session expired, please sign in again'));
    render(
      <AuthProvider>
        <Probe />
      </AuthProvider>,
    );
    await screen.findByText('status: signedOut');
    expect(mocks.logout).not.toHaveBeenCalled();
    expect(tokenStore.get()).toBeNull();
  });

  it('renews an old token at start-up and when the app comes back to the screen', async () => {
    await signedIn();
    await waitFor(() => expect(mocks.renew).toHaveBeenCalledTimes(1));
    act(() => {
      document.dispatchEvent(new Event('visibilitychange'));
    });
    expect(mocks.renew).toHaveBeenCalledTimes(2);
  });

  it('keeps meals waiting on the device when the session has expired, without asking about them', async () => {
    const expired = new ApiError(401, 'Session expired, please sign in again');
    mocks.addToLog.mockRejectedValue(expired);
    outbox.setUser(7);
    await outbox.submit({ eaten_on: '2026-12-19', meal: 'lunch', items: [{ food_code: 'T1', grams: 80 }] }, 'Lunch');
    outbox.setUser(null);
    mocks.me.mockRejectedValue(expired);
    render(
      <AuthProvider>
        <Probe />
      </AuthProvider>,
    );

    await screen.findByText('status: signedOut');
    expect(screen.queryByRole('alertdialog')).not.toBeInTheDocument();
    outbox.setUser(7); // the same person signs in again: the meal is still there to send
    expect(await outbox.pending()).toHaveLength(1);
    await outbox.discardAll();
  });
});
