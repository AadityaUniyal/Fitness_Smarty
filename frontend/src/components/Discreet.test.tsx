import { act, fireEvent, render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { lockVault, rememberSession, subscribeVault, type VaultSession } from '@/her/cycle/vault';
import { setDiscreet } from '@/lib/discreet';
import { DiscreetToggle, Reveal } from './Discreet';

afterEach(() => act(() => setDiscreet(false)));

describe('discreet mode', () => {
  it('is off by default, and the switch keeps the choice on this device', () => {
    render(<DiscreetToggle />);
    const toggle = screen.getByRole('switch', { name: 'Discreet mode' });
    expect(toggle).toHaveAttribute('aria-checked', 'false');
    fireEvent.click(toggle);
    expect(toggle).toHaveAttribute('aria-checked', 'true');
    expect(localStorage.getItem('smarty.discreet')).toBe('1');
    fireEvent.click(toggle);
    expect(localStorage.getItem('smarty.discreet')).toBeNull();
  });

  it('blurs revealed content until tapped, and leaves it alone when off', () => {
    const { unmount } = render(<Reveal>Next period around 3 Jan</Reveal>);
    expect(screen.getByText('Next period around 3 Jan')).toBeVisible();
    unmount();
    act(() => setDiscreet(true));
    render(<Reveal label="Show prediction">Next period around 3 Jan</Reveal>);
    expect(screen.queryByText('Next period around 3 Jan')?.closest('[aria-hidden]')).not.toBeNull();
    fireEvent.click(screen.getByRole('button', { name: 'Show prediction' }));
    expect(screen.getByText('Next period around 3 Jan').closest('[aria-hidden]')).toBeNull();
  });

  it('tells listeners when the vault is opened or locked, once per lock', () => {
    const fn = vi.fn();
    const stop = subscribeVault(fn);
    rememberSession({ userId: 1 } as unknown as VaultSession);
    lockVault();
    lockVault(); // already locked: nothing to tell
    expect(fn).toHaveBeenCalledTimes(2);
    stop();
  });
});
