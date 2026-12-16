import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { CountUp } from './motion';

describe('CountUp', () => {
  it('gives assistive tech the final value while the visible number animates', () => {
    render(<CountUp value={2120} suffix=" kcal" />);
    const finalValue = screen.getByText('2,120 kcal');
    expect(finalValue).toHaveClass('sr-only');
    const animated = finalValue.previousElementSibling;
    expect(animated).toHaveAttribute('aria-hidden', 'true');
  });

  it('formats decimals the same way in both copies', () => {
    render(<CountUp value={0.5} decimals={2} />);
    expect(screen.getByText('0.50')).toHaveClass('sr-only');
  });
});
