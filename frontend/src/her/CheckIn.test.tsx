import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { localToday } from '@/lib/dates';
import type { VaultEdit, VaultSession } from './cycle/vault';

const mocks = vi.hoisted(() => ({ updateVault: vi.fn() }));
vi.mock('./cycle/vault', async (importOriginal) => {
  const real = await importOriginal<typeof import('./cycle/vault')>();
  return { ...real, updateVault: mocks.updateVault };
});

const { CheckIn } = await import('./CheckIn');

const session = { data: { v: 2, periods: [], days: {}, settings: {} } } as unknown as VaultSession;

describe('CheckIn', () => {
  it("saves today's energy, bleeding and symptoms through a vault edit", async () => {
    mocks.updateVault.mockImplementation(async (s: VaultSession, edit: VaultEdit) => ({ ...s, data: edit(s.data) }));
    const onChange = vi.fn();
    render(<CheckIn session={session} onChange={onChange} />);
    const save = screen.getByRole('button', { name: "Save today's check-in" });
    expect(save).toBeDisabled();
    fireEvent.click(screen.getByRole('radio', { name: 'Low' }));
    fireEvent.click(screen.getByRole('radio', { name: 'Heavy' }));
    fireEvent.click(screen.getByRole('button', { name: 'Cramps' }));
    expect(screen.getByText(/can lower your iron/)).toBeInTheDocument();
    fireEvent.click(save);
    await waitFor(() => expect(onChange).toHaveBeenCalled());
    expect(onChange.mock.calls[0][0].data.days[localToday()]).toEqual({
      energy: 2,
      flow: 'heavy',
      symptoms: ['cramps'],
    });
    expect(screen.getByRole('status')).toHaveTextContent('Saved, encrypted on this device.');
  });

  it('offers hot flushes around menopause and sends any bleeding after menopause to a doctor', () => {
    const { unmount } = render(<CheckIn session={session} onChange={vi.fn()} />);
    expect(screen.queryByRole('button', { name: 'Hot flushes' })).not.toBeInTheDocument();
    unmount();
    render(<CheckIn session={session} onChange={vi.fn()} stage="postmenopause" />);
    expect(screen.getByRole('button', { name: 'Night sweats' })).toBeInTheDocument();
    fireEvent.click(screen.getByRole('radio', { name: 'Spotting' }));
    expect(screen.getByText(/Bleeding after menopause should be checked by a doctor/)).toBeInTheDocument();
  });
});
