import { render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { DayStory } from './DayStory';

function mockReducedMotion(reduce: boolean) {
  vi.stubGlobal('matchMedia', (query: string) => ({
    matches: reduce && query.includes('reduce'),
    media: query,
    addEventListener: () => {},
    removeEventListener: () => {},
    addListener: () => {},
    removeListener: () => {},
    onchange: null,
    dispatchEvent: () => false,
  }));
}

afterEach(() => {
  vi.unstubAllGlobals();
});

describe('DayStory', () => {
  it('tells the day in five moments, with the first one showing', () => {
    mockReducedMotion(false);
    render(<DayStory />);
    expect(screen.getByRole('region', { name: 'A day with Smarty' })).toBeInTheDocument();
    for (const title of ['Wake up to a plan', 'Snap the thali', 'Lift. Log. Burn.', 'Close the rings', 'It adapts']) {
      expect(screen.getByRole('heading', { name: title, hidden: true })).toBeInTheDocument();
    }
    // Only the active moment is exposed to screen readers.
    expect(screen.getAllByRole('heading', { level: 2 })).toHaveLength(1);
    expect(screen.getByRole('heading', { level: 2 })).toHaveTextContent('Wake up to a plan');
    expect(screen.getByText('Screens are illustrations')).toBeInTheDocument();
  });

  it('is a plain list with every moment visible when motion is reduced', () => {
    mockReducedMotion(true);
    render(<DayStory />);
    expect(screen.getAllByRole('heading', { level: 2 })).toHaveLength(5);
  });
});
