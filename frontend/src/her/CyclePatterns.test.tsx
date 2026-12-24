import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { CyclePatterns } from './CyclePatterns';
import { addDaysIso } from './cycle/predict';
import type { DayLog, VaultData } from './cycle/vault';

const vault = (periods: string[], days: Record<string, DayLog> = {}): VaultData => ({
  v: 2,
  periods: periods.map((start) => ({ start, end: addDaysIso(start, 4) })),
  days,
  settings: {},
});

describe('CyclePatterns', () => {
  it('explains what it needs before showing any pattern', () => {
    render(<CyclePatterns data={vault(['2026-11-01'], { '2026-11-02': { energy: 2 } })} today="2026-11-20" />);
    expect(screen.getByText('1 check-in across 1 cycle so far.')).toBeInTheDocument();
    expect(screen.queryByLabelText('Average energy by part of the cycle')).not.toBeInTheDocument();
  });

  it('shows patterns once two cycles have check-ins', () => {
    const days: Record<string, DayLog> = {};
    for (const start of ['2026-10-01', '2026-10-29']) {
      for (let i = 0; i < 3; i++) days[addDaysIso(start, i)] = { energy: 2 };
      for (let i = 9; i < 12; i++) days[addDaysIso(start, i)] = { energy: 4 };
    }
    render(<CyclePatterns data={vault(['2026-10-01', '2026-10-29', '2026-11-26'], days)} today="2026-12-01" />);
    expect(screen.getByText(/Your energy is usually lower on your period/)).toBeInTheDocument();
    expect(screen.getByLabelText('Average energy by part of the cycle')).toBeInTheDocument();
  });

  it('shows a note for long cycles', () => {
    render(<CyclePatterns data={vault(['2026-06-01', '2026-07-15', '2026-08-28', '2026-10-12'])} today="2026-10-20" />);
    expect(screen.getByText('Worth a look')).toBeInTheDocument();
    expect(screen.getByText(/usually 44 days/)).toBeInTheDocument();
  });

  it('pauses patterns and notes on hormonal contraception', () => {
    const data = { ...vault(['2026-06-01', '2026-07-15', '2026-08-28', '2026-10-12']), settings: { hormonal: true } };
    render(<CyclePatterns data={data} today="2026-10-20" />);
    expect(screen.getByText(/Paused while you use hormonal contraception/)).toBeInTheDocument();
    expect(screen.queryByText('Worth a look')).not.toBeInTheDocument();
  });
});
