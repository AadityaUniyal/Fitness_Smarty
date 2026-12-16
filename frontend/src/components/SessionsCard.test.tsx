import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { ApiError, tokenStore } from '@/lib/api';
import { SessionsCard } from './SessionsCard';

const mocks = vi.hoisted(() => ({ changePassword: vi.fn(), signOutEverywhere: vi.fn() }));

vi.mock('@/lib/api', async (importOriginal) => {
  const real = await importOriginal<typeof import('@/lib/api')>();
  return {
    ...real,
    api: { ...real.api, changePassword: mocks.changePassword, signOutEverywhere: mocks.signOutEverywhere },
  };
});

function fill(label: string, value: string) {
  fireEvent.change(screen.getByLabelText(label), { target: { value } });
}

describe('SessionsCard', () => {
  beforeEach(() => {
    localStorage.clear();
    tokenStore.set('old-token');
    mocks.changePassword.mockReset();
    mocks.signOutEverywhere.mockReset();
  });

  it('changes the password and keeps this device signed in with the new token', async () => {
    mocks.changePassword.mockResolvedValue({ access_token: 'new-token', token_type: 'bearer' });
    render(<SessionsCard isDemo={false} />);
    fill('Current password', 'old secret');
    fill('New password', 'new secret 1');
    fill('New password again', 'new secret 1');
    fireEvent.click(screen.getByRole('button', { name: 'Change password' }));

    await screen.findByText(/Password changed/);
    expect(mocks.changePassword).toHaveBeenCalledWith({ current_password: 'old secret', new_password: 'new secret 1' });
    expect(tokenStore.get()).toBe('new-token');
    expect(screen.getByLabelText('Current password')).toHaveValue('');
  });

  it('checks the new password before calling the server', () => {
    render(<SessionsCard isDemo={false} />);
    fill('Current password', 'old secret');
    fill('New password', 'new secret 1');
    fill('New password again', 'new secret 2');
    fireEvent.click(screen.getByRole('button', { name: 'Change password' }));

    expect(screen.getByRole('alert')).toHaveTextContent('don’t match');
    expect(mocks.changePassword).not.toHaveBeenCalled();
  });

  it('shows the server’s message when the current password is wrong and keeps the old token', async () => {
    mocks.changePassword.mockRejectedValue(new ApiError(403, 'Your current password is wrong'));
    render(<SessionsCard isDemo={false} />);
    fill('Current password', 'wrong');
    fill('New password', 'new secret 1');
    fill('New password again', 'new secret 1');
    fireEvent.click(screen.getByRole('button', { name: 'Change password' }));

    await waitFor(() => expect(screen.getByRole('alert')).toHaveTextContent('current password is wrong'));
    expect(tokenStore.get()).toBe('old-token');
  });

  it('signs out other devices and stores the fresh token', async () => {
    mocks.signOutEverywhere.mockResolvedValue({ access_token: 'fresh', token_type: 'bearer' });
    render(<SessionsCard isDemo={false} />);
    fireEvent.click(screen.getByRole('button', { name: 'Sign out everywhere else' }));

    await screen.findByText(/every other device/);
    expect(tokenStore.get()).toBe('fresh');
  });

  it('is hidden for demo accounts, which have no password', () => {
    const { container } = render(<SessionsCard isDemo />);
    expect(container).toBeEmptyDOMElement();
  });
});
