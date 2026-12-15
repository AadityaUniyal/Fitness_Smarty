import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import type { User } from '@/lib/types';

const mocks = vi.hoisted(() => ({
  setUser: vi.fn(),
  signOut: vi.fn(),
  navigate: vi.fn(),
  saveProfile: vi.fn(),
}));

const USER = {
  id: 1,
  email: 'test@example.com',
  name: 'Asha',
  sex: null,
  birth_year: null,
  height_cm: null,
  activity: null,
  goal_kind: null,
  goal_rate_kg_per_week: null,
} as unknown as User;

vi.mock('@/lib/auth', () => ({
  useUser: () => USER,
  useAuth: () => ({ setUser: mocks.setUser, signOut: mocks.signOut }),
}));

vi.mock('@/lib/api', async (importOriginal) => {
  const real = await importOriginal<typeof import('@/lib/api')>();
  return { ...real, api: { ...real.api, saveProfile: mocks.saveProfile } };
});

vi.mock('react-router-dom', async (importOriginal) => {
  const real = await importOriginal<typeof import('react-router-dom')>();
  return { ...real, useNavigate: () => mocks.navigate };
});

const { Onboarding } = await import('./Onboarding');

function next() {
  fireEvent.click(screen.getByRole('button', { name: /Next|Set my target/ }));
}

describe('Onboarding wizard', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mocks.saveProfile.mockResolvedValue({ ...USER, sex: 'male' });
  });

  it('walks the four steps, blocks invalid input and saves the profile', async () => {
    render(
      <MemoryRouter>
        <Onboarding />
      </MemoryRouter>,
    );

    // Step 1: name is prefilled; pick a sex with the arrow keys (radio-group pattern).
    expect(screen.getByRole('heading', { name: 'First, who’s eating?' })).toBeInTheDocument();
    const female = screen.getByRole('radio', { name: 'Female' });
    expect(female).toHaveAttribute('aria-checked', 'true');
    female.focus();
    fireEvent.keyDown(female, { key: 'ArrowRight' });
    expect(screen.getByRole('radio', { name: 'Male' })).toHaveAttribute('aria-checked', 'true');
    next();

    // Step 2: empty fields are rejected with field errors tied to their inputs.
    expect(await screen.findByRole('heading', { name: 'Your body today' })).toBeInTheDocument();
    next();
    const year = screen.getByLabelText('Birth year');
    expect(year).toHaveAttribute('aria-invalid', 'true');
    expect(screen.getByText(/Enter a year between 1920/)).toBeInTheDocument();
    fireEvent.change(year, { target: { value: '1998' } });
    fireEvent.change(screen.getByLabelText('Height (cm)'), { target: { value: '172' } });
    fireEvent.change(screen.getByLabelText('Weight (kg)'), { target: { value: '74.5' } });
    next();

    // Step 3: no text field, so focus moves to the step heading.
    const activityHeading = await screen.findByRole('heading', { name: 'How active are you?' });
    expect(activityHeading).toHaveFocus();
    next();

    // Step 4: choose "Lose" and submit.
    expect(await screen.findByRole('heading', { name: 'What’s the goal?' })).toBeInTheDocument();
    fireEvent.click(screen.getByRole('radio', { name: 'Lose' }));
    next();

    await waitFor(() => expect(mocks.saveProfile).toHaveBeenCalledTimes(1));
    const body = mocks.saveProfile.mock.calls[0][0];
    expect(body).toMatchObject({
      name: 'Asha',
      sex: 'male',
      birth_year: 1998,
      height_cm: 172,
      weight_kg: 74.5,
      goal_kind: 'lose',
    });
    expect(body.goal_rate_kg_per_week).toBeGreaterThan(0);
    await waitFor(() => expect(mocks.navigate).toHaveBeenCalledWith('/'));
    expect(mocks.setUser).toHaveBeenCalled();
  });

  it('keeps the user on the last step and shows the error when saving fails', async () => {
    mocks.saveProfile.mockRejectedValue(new Error('Server is down'));
    render(
      <MemoryRouter>
        <Onboarding />
      </MemoryRouter>,
    );
    next();
    fireEvent.change(await screen.findByLabelText('Birth year'), { target: { value: '1990' } });
    fireEvent.change(screen.getByLabelText('Height (cm)'), { target: { value: '160' } });
    fireEvent.change(screen.getByLabelText('Weight (kg)'), { target: { value: '60' } });
    next();
    next();
    next();
    expect(await screen.findByText(/Server is down/)).toBeInTheDocument();
    expect(mocks.navigate).not.toHaveBeenCalled();
    expect(screen.getByRole('heading', { name: 'What’s the goal?' })).toBeInTheDocument();
  });
});
