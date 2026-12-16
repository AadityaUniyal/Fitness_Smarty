import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { ActivityRings, type RingSpec } from './ActivityRings';

const rings: RingSpec[] = [
  { key: 'eat', label: 'Eat', value: 2300, goal: 2000, unit: 'kcal', color: '#c6f432', overIsBad: true },
  { key: 'protein', label: 'Protein', value: 60, goal: 120, unit: 'g', color: '#ff5ca8' },
  { key: 'train', label: 'Train this week', value: 3, goal: 3, unit: 'sessions', color: '#3b5bff' },
];

describe('activity rings', () => {
  it('lists every goal with its value, target and share', () => {
    render(<ActivityRings rings={rings}>300 kcal over</ActivityRings>);
    expect(screen.getByRole('list', { name: "Today's goals" })).toBeInTheDocument();
    expect(screen.getByLabelText('Eat: 115% of goal')).toHaveClass('text-tomato-deep');
    expect(screen.getByLabelText('Protein: 50% of goal')).not.toHaveClass('text-tomato-deep');
    expect(screen.getByLabelText('Train this week: 100% of goal')).toBeInTheDocument();
    expect(screen.getByText('300 kcal over')).toBeInTheDocument();
  });

  it('draws one track and one arc per ring, plus a second lap only when a bonus goal is passed', () => {
    const { container, rerender } = render(<ActivityRings rings={rings} />);
    expect(container.querySelectorAll('svg circle')).toHaveLength(6);
    rerender(<ActivityRings rings={[{ ...rings[1], value: 180 }]} />);
    expect(container.querySelectorAll('svg circle')).toHaveLength(3);
  });
});
