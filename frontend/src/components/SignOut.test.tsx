import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { pendingActivity, submitCardio } from '@/lib/activityOutbox';
import { ApiError } from '@/lib/api';
import { outbox } from '@/lib/outbox';
import { setsQueue } from '@/lib/setsQueue';
import type { LogIn, User } from '@/lib/types';
import { MePage } from '@/pages/Me';
import { AppLayout } from './Layout';
import { ReauthNotice } from './ReauthNotice';
import { useSignOut } from './SignOut';

const mocks = vi.hoisted(() => ({
  signOut: vi.fn(),
  setUser: vi.fn(),
  navigate: vi.fn(),
  addToLog: vi.fn(),
  saveSets: vi.fn(),
  deleteAccount: vi.fn(),
  today: vi.fn(),
  addCardio: vi.fn(),
  goal: vi.fn(),
}));
const signedIn = vi.hoisted(() => ({ user: null as unknown as User }));

vi.mock('@/lib/auth', () => ({
  useAuth: () => ({ signOut: mocks.signOut, setUser: mocks.setUser }),
  useUser: () => signedIn.user,
}));
vi.mock('react-router-dom', async (importOriginal) => {
  const real = await importOriginal<typeof import('react-router-dom')>();
  return { ...real, useNavigate: () => mocks.navigate };
});
vi.mock('@/lib/api', async (importOriginal) => {
  const real = await importOriginal<typeof import('@/lib/api')>();
  return {
    ...real,
    api: {
      ...real.api,
      addToLog: mocks.addToLog,
      saveSets: mocks.saveSets,
      deleteAccount: mocks.deleteAccount,
      today: mocks.today,
      addCardio: mocks.addCardio,
      goal: mocks.goal,
    },
  };
});

// A refused token keeps saves queued without starting a retry timer that could fire during a later test.
const REFUSED = new ApiError(401, 'Session expired, please sign in again');
const UNREACHABLE = new ApiError(0, 'Can’t reach the server.');
const LUNCH: LogIn = { eaten_on: '2026-12-19', meal: 'lunch', items: [{ food_code: 'T1', grams: 80 }] };

function person(overrides: Partial<User> = {}): User {
  return {
    id: 7,
    email: 'asha@example.com',
    name: 'Asha',
    is_demo: false,
    onboarded: true,
    sex: 'male',
    birth_year: 1995,
    height_cm: 170,
    activity: 'light',
    goal_kind: 'maintain',
    goal_rate_kg_per_week: 0,
    ...overrides,
  };
}

async function queueMeals(userId: number, n: number) {
  outbox.setUser(userId);
  for (let i = 0; i < n; i++) await outbox.submit(LUNCH, `Lunch ${i}`);
}

async function queueSets(userId: number, reps: number[]) {
  setsQueue.setUser(userId);
  await setsQueue.submit({
    performed_on: '2026-12-19',
    exercise_key: 'push_up',
    sets: reps.map((r) => ({ weight_kg: null, reps: r, rir: 2 })),
    recorded_at: '2026-12-19T10:00:00Z',
  });
}

/** A cardio session saved while the server refused it, so it waits in the activity queue for that account. */
async function queueCardio(userId: number) {
  mocks.addCardio.mockRejectedValueOnce(REFUSED);
  expect(await submitCardio(userId, { day: '2026-12-19', kind: 'walk', minutes: 25 })).toBe('queued');
}

function Harness({ after }: { after?: () => void }) {
  const { requestSignOut, signOutDialog } = useSignOut(after);
  return (
    <>
      <button type="button" onClick={requestSignOut}>
        Sign out
      </button>
      {signOutDialog}
    </>
  );
}

const openDialog = async () => {
  fireEvent.click(screen.getByRole('button', { name: 'Sign out' }));
  return screen.findByRole('alertdialog', { name: 'Before you sign out' });
};

describe('sign-out with saves still waiting on the device', () => {
  beforeEach(async () => {
    Object.values(mocks).forEach((m) => m.mockReset());
    mocks.addToLog.mockRejectedValue(REFUSED);
    mocks.saveSets.mockRejectedValue(REFUSED);
    mocks.today.mockReturnValue(new Promise(() => undefined));
    mocks.goal.mockReturnValue(new Promise(() => undefined));
    localStorage.removeItem('smarty_activity_outbox_v1');
    for (const id of [7, 8]) {
      outbox.setUser(id);
      setsQueue.setUser(id);
      await outbox.retryNow(); // also cancels a retry left waiting by an earlier test
      await outbox.discardAll();
      await setsQueue.discardAll();
    }
    outbox.setUser(7);
    setsQueue.setUser(7);
    signedIn.user = person();
  });

  it('signs out at once when nothing is waiting', async () => {
    const after = vi.fn();
    render(<Harness after={after} />);
    fireEvent.click(screen.getByRole('button', { name: 'Sign out' }));

    await waitFor(() => expect(mocks.signOut).toHaveBeenCalledOnce());
    expect(after).toHaveBeenCalledOnce();
    expect(screen.queryByRole('alertdialog')).not.toBeInTheDocument();
  });

  it('asks first, counting only this account’s meals and workout sets', async () => {
    await queueMeals(8, 1); // another account's, from an earlier sign-in on this device
    await queueSets(8, [5]);
    await queueMeals(7, 2);
    await queueSets(7, [10, 8, 6]);
    render(<Harness />);

    const dialog = await openDialog();
    expect(dialog).toHaveAttribute('aria-modal', 'true');
    expect(dialog).toHaveAccessibleDescription(/^2 meals and 3 workout sets haven’t reached the server yet\./);
    expect(screen.getByRole('button', { name: 'Cancel' })).toHaveFocus();
    expect(mocks.signOut).not.toHaveBeenCalled();
  });

  it('counts this account’s activity and cardio waiting too', async () => {
    await queueCardio(8);
    await queueMeals(7, 1);
    await queueSets(7, [10, 8]);
    await queueCardio(7);
    render(<Harness />);

    expect(await openDialog()).toHaveAccessibleDescription(
      /^1 meal, 2 workout sets and 1 activity entry haven’t reached the server yet\./,
    );
  });

  it('Discard clears this account’s saves, keeps another account’s, then signs out', async () => {
    await queueMeals(8, 1);
    await queueCardio(8);
    await queueMeals(7, 2);
    await queueSets(7, [10]);
    await queueCardio(7);
    const after = vi.fn();
    render(<Harness after={after} />);

    await openDialog();
    fireEvent.click(screen.getByRole('button', { name: 'Discard and sign out' }));

    await waitFor(() => expect(mocks.signOut).toHaveBeenCalledOnce());
    expect(after).toHaveBeenCalledOnce();
    expect(screen.queryByRole('alertdialog')).not.toBeInTheDocument();
    expect(await outbox.pending()).toEqual([]);
    expect(await setsQueue.pending()).toEqual([]);
    expect(pendingActivity(7)).toBe(0);
    expect(pendingActivity(8)).toBe(1);
    outbox.setUser(8);
    expect(await outbox.pending()).toHaveLength(1);
  });

  it('Send now sends everything while still signed in, then signs out', async () => {
    await queueMeals(7, 2);
    await queueSets(7, [10, 8]);
    await queueCardio(7);
    mocks.addToLog.mockResolvedValue([]);
    mocks.saveSets.mockResolvedValue({ saved: 2 });
    mocks.addCardio.mockResolvedValue({});
    render(<Harness />);

    await openDialog();
    fireEvent.click(screen.getByRole('button', { name: 'Send now' }));

    await waitFor(() => expect(mocks.signOut).toHaveBeenCalledOnce());
    expect(await outbox.pending()).toEqual([]);
    expect(await setsQueue.pending()).toEqual([]);
    const sets = [10, 8].map((reps) => ({ weight_kg: null, reps, rir: 2 }));
    expect(mocks.saveSets).toHaveBeenLastCalledWith('push_up', sets, '2026-12-19', '2026-12-19T10:00:00Z');
    expect(pendingActivity(7)).toBe(0);
    const lastSend = Math.max(
      ...mocks.addToLog.mock.invocationCallOrder,
      ...mocks.saveSets.mock.invocationCallOrder,
      ...mocks.addCardio.mock.invocationCallOrder,
    );
    expect(lastSend).toBeLessThan(mocks.signOut.mock.invocationCallOrder[0]);
  });

  it('Send now says what is left when part of it can’t go, and stays signed in', async () => {
    await queueMeals(7, 1);
    await queueSets(7, [10, 8]);
    mocks.addToLog.mockResolvedValue([]);
    mocks.saveSets.mockRejectedValue(UNREACHABLE);
    render(<Harness />);

    expect(await openDialog()).toHaveAccessibleDescription(/^1 meal and 2 workout sets haven’t reached/);
    fireEvent.click(screen.getByRole('button', { name: 'Send now' }));

    expect(await screen.findByText(/^Couldn’t send everything\. 2 workout sets are still waiting\./)).toBeVisible();
    expect(mocks.signOut).not.toHaveBeenCalled();
    expect(await outbox.pending()).toEqual([]);
    expect(await setsQueue.pending()).toHaveLength(1);
  });

  it('Cancel or Escape keeps everything, stays signed in and puts focus back', async () => {
    await queueMeals(7, 1);
    render(<Harness />);
    const trigger = screen.getByRole('button', { name: 'Sign out' });
    trigger.focus();

    expect(await openDialog()).toHaveAccessibleDescription(/^1 meal hasn’t reached the server yet\./);
    fireEvent.click(screen.getByRole('button', { name: 'Cancel' }));
    expect(screen.queryByRole('alertdialog')).not.toBeInTheDocument();
    expect(trigger).toHaveFocus();

    await openDialog();
    fireEvent.keyDown(screen.getByRole('button', { name: 'Cancel' }), { key: 'Escape' });
    expect(screen.queryByRole('alertdialog')).not.toBeInTheDocument();

    expect(mocks.signOut).not.toHaveBeenCalled();
    expect(await outbox.pending()).toHaveLength(1);
  });

  it('keeps Tab inside the dialog', async () => {
    await queueMeals(7, 1);
    render(<Harness />);
    await openDialog();
    const send = screen.getByRole('button', { name: 'Send now' });
    const cancel = screen.getByRole('button', { name: 'Cancel' });

    fireEvent.keyDown(cancel, { key: 'Tab' });
    expect(send).toHaveFocus();
    fireEvent.keyDown(send, { key: 'Tab', shiftKey: true });
    expect(cancel).toHaveFocus();
  });

  it('offers no sending while the browser is offline', async () => {
    const onLine = vi.spyOn(navigator, 'onLine', 'get').mockReturnValue(false);
    try {
      await queueMeals(7, 1);
      render(<Harness />);
      await openDialog();
      expect(screen.getByRole('button', { name: 'Send now' })).toBeDisabled();
      expect(screen.getByText('You’re offline, so it can’t be sent now.')).toBeInTheDocument();
      expect(screen.getByRole('button', { name: 'Discard and sign out' })).toBeEnabled();
    } finally {
      onLine.mockRestore();
    }
  });

  describe('which ways out ask', () => {
    it('Sign out on Me asks when something is waiting', async () => {
      signedIn.user = person({ is_demo: true }); // no session or reminder cards, so no requests for them
      await queueMeals(7, 1);
      render(
        <MemoryRouter>
          <MePage />
        </MemoryRouter>,
      );
      expect(await screen.findByText(/When you sign out, you can send it first or discard it\./)).toBeInTheDocument();

      expect(await openDialog()).toHaveAccessibleDescription(/^1 meal hasn’t reached the server yet\./);
      expect(mocks.signOut).not.toHaveBeenCalled();
    });

    it('Create a real account on the demo banner asks, then goes to sign-up', async () => {
      signedIn.user = person({ is_demo: true });
      await queueSets(7, [10]);
      render(
        <MemoryRouter>
          <AppLayout />
        </MemoryRouter>,
      );
      fireEvent.click(screen.getByRole('button', { name: 'Create a real account' }));
      fireEvent.click(await screen.findByRole('button', { name: 'Discard and sign out' }));

      await waitFor(() => expect(mocks.signOut).toHaveBeenCalledOnce());
      expect(mocks.navigate).toHaveBeenCalledWith('/register');
      expect(await setsQueue.pending()).toEqual([]);
    });

    it('deleting the account signs out without asking', async () => {
      signedIn.user = person({ is_demo: true });
      mocks.deleteAccount.mockResolvedValue(undefined);
      await queueMeals(7, 1);
      await queueCardio(7);
      render(
        <MemoryRouter>
          <MePage />
        </MemoryRouter>,
      );
      fireEvent.change(screen.getByLabelText('Type DELETE to confirm'), { target: { value: 'DELETE' } });
      fireEvent.click(screen.getByRole('button', { name: 'Delete' }));

      await waitFor(() => expect(mocks.signOut).toHaveBeenCalledOnce());
      expect(screen.queryByRole('alertdialog')).not.toBeInTheDocument();
      expect(await outbox.pending()).toEqual([]);
      expect(pendingActivity(7)).toBe(0);
      expect(mocks.navigate).toHaveBeenCalledWith('/');
    });

    it('signing in again for a sensitive action signs out without asking and keeps the saves', async () => {
      await queueMeals(7, 1);
      render(
        <MemoryRouter initialEntries={['/me']}>
          <ReauthNotice message="For your safety, sign in again to do this." />
        </MemoryRouter>,
      );
      fireEvent.click(screen.getByRole('button', { name: 'Sign in again' }));

      expect(mocks.signOut).toHaveBeenCalledOnce();
      expect(screen.queryByRole('alertdialog')).not.toBeInTheDocument();
      expect(await outbox.pending()).toHaveLength(1);
    });
  });
});
