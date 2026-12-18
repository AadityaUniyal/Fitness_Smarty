import { render, screen, waitFor } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';

const mocks = vi.hoisted(() => ({ pushConfig: vi.fn() }));
vi.mock('@/lib/api', async (importOriginal) => {
  const real = await importOriginal<typeof import('@/lib/api')>();
  return { ...real, api: { ...real.api, pushConfig: mocks.pushConfig } };
});
vi.mock('@/lib/push', () => ({
  pushSupported: () => true,
  needsHomeScreen: () => false,
  currentSubscription: async () => null,
  enablePush: vi.fn(),
  disablePush: vi.fn(),
}));

const { RemindersCard } = await import('./RemindersCard');
const prefs = { weigh_in: true, meals: true, workout: true };

describe('RemindersCard', () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it('stays hidden when the server has no push keys', async () => {
    mocks.pushConfig.mockResolvedValue({ public_key: null, devices: 0, prefs });
    const { container } = render(<RemindersCard isDemo={false} />);
    await waitFor(() => expect(mocks.pushConfig).toHaveBeenCalled());
    expect(container).toBeEmptyDOMElement();
  });

  it('offers to turn reminders on when push is set up', async () => {
    mocks.pushConfig.mockResolvedValue({ public_key: 'BKEY', devices: 0, prefs });
    render(<RemindersCard isDemo={false} />);
    expect(await screen.findByRole('button', { name: 'Turn on reminders' })).toBeInTheDocument();
  });

  it('never asks the server for demo accounts', () => {
    render(<RemindersCard isDemo />);
    expect(mocks.pushConfig).not.toHaveBeenCalled();
  });
});
