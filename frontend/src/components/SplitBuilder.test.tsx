import { fireEvent, render, screen, within } from '@testing-library/react';
import { useState } from 'react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import type { CustomDay, Equipment, ExerciseInfo } from '@/lib/types';
import { SplitBuilder, resizeDays } from './SplitBuilder';

const mocks = vi.hoisted(() => ({ exerciseLibrary: vi.fn() }));
vi.mock('@/lib/api', async (importOriginal) => {
  const real = await importOriginal<typeof import('@/lib/api')>();
  return { ...real, api: { ...real.api, exerciseLibrary: mocks.exerciseLibrary } };
});

const ex = (key: string, name: string, primary: string, equipment: Equipment): ExerciseInfo => ({
  key,
  name,
  pattern: 'h_push',
  primary,
  equipment,
  level: 1,
  loaded: equipment !== 'none',
});
const LIBRARY = [
  ex('bench_press', 'Barbell bench press', 'chest', 'gym'),
  ex('db_bench_press', 'Dumbbell bench press', 'chest', 'dumbbells'),
  ex('push_up', 'Push-up', 'chest', 'none'),
  ex('chin_up', 'Chin-up', 'back', 'none'),
];

let latest: CustomDay[] = [];
function Harness({ initial, kit }: { initial: CustomDay[]; kit: Equipment }) {
  const [days, setDays] = useState(initial);
  latest = days;
  return <SplitBuilder value={days} equipment={kit} onChange={setDays} />;
}

describe('SplitBuilder', () => {
  beforeEach(() => mocks.exerciseLibrary.mockResolvedValue(LIBRARY));

  it('resizes the days, keeping what was built and naming new ones', () => {
    const built = [{ name: 'Mine', exercises: ['push_up'] }];
    expect(resizeDays(built, 3)).toEqual([built[0], { name: 'Pull', exercises: [] }, { name: 'Legs', exercises: [] }]);
    expect(resizeDays(resizeDays(built, 3), 2)).toHaveLength(2);
  });

  it('adds, reorders and removes exercises, offering only what the kit can do', async () => {
    render(<Harness initial={[{ name: 'Push', exercises: [] }, { name: 'Pull', exercises: [] }]} kit="dumbbells" />);
    const add = await screen.findByLabelText('Add an exercise to day 1');
    const offered = within(add).getAllByRole('option').map((o) => o.textContent);
    expect(offered).toContain('Dumbbell bench press');
    expect(offered).not.toContain('Barbell bench press');

    fireEvent.change(add, { target: { value: 'push_up' } });
    fireEvent.change(screen.getByLabelText('Add an exercise to day 1'), { target: { value: 'db_bench_press' } });
    expect(latest[0].exercises).toEqual(['push_up', 'db_bench_press']);
    // A chosen exercise isn't offered again for that day.
    expect(
      within(screen.getByLabelText('Add an exercise to day 1'))
        .getAllByRole('option')
        .map((o) => o.textContent),
    ).not.toContain('Push-up');

    fireEvent.click(screen.getAllByRole('button', { name: 'Move up' })[1]);
    expect(latest[0].exercises).toEqual(['db_bench_press', 'push_up']);
    fireEvent.click(screen.getByRole('button', { name: 'Remove Push-up' }));
    expect(latest[0].exercises).toEqual(['db_bench_press']);
    expect(screen.getAllByText('Add at least one exercise.')).toHaveLength(1);
  });

  it('drops exercises the kit can no longer do', async () => {
    const { rerender } = render(
      <Harness initial={[{ name: 'Push', exercises: ['bench_press', 'push_up'] }]} kit="gym" />,
    );
    await screen.findByText('Barbell bench press');
    rerender(<Harness initial={[]} kit="none" />);
    await screen.findByText('Push-up');
    expect(latest[0].exercises).toEqual(['push_up']);
    expect(screen.queryByText('Barbell bench press')).toBeNull();
  });
});
