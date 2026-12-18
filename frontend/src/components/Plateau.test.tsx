import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import type { Plateau } from '@/lib/types';
import { PlateauCard } from './Plateau';

const base: Plateau = {
  stalled: true,
  probability: 0.93,
  since: '2026-11-20',
  weeks: 4,
  slope_kg_per_week: 0.03,
  slope_sd: 0.05,
  before_kg_per_week: -0.71,
  checks: ['Log everything for a week.'],
};

describe('PlateauCard', () => {
  it('explains a stall with how sure it is and what to check', () => {
    render(<PlateauCard plateau={base} />);
    expect(screen.getByText('Weight loss has stalled')).toBeInTheDocument();
    expect(screen.getByText(/93% sure/)).toBeInTheDocument();
    expect(screen.getByText('Log everything for a week.')).toBeInTheDocument();
    expect(screen.getByText(/not cut on top of this/)).toBeInTheDocument();
  });

  it('says there is no stall, and shows nothing in compact form', () => {
    const steady = { ...base, stalled: false, probability: 0.1, slope_kg_per_week: -0.6, checks: [] };
    const { container, rerender } = render(<PlateauCard plateau={steady} compact />);
    expect(container).toBeEmptyDOMElement();
    rerender(<PlateauCard plateau={steady} />);
    expect(screen.getByText(/No stall/)).toBeInTheDocument();
  });
});
