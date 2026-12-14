import { fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { draftFromParsed } from '@/lib/draft';
import { food, parsed } from '@/test/fixtures';
import { DraftRow } from './DraftRow';

describe('DraftRow', () => {
  it('shows the data warning for a flagged food and the low-confidence warning', () => {
    const fried = food({
      name: 'Test poori',
      quality_flags: ['frying_oil_overcounted'],
      quality_notes: ['Probably counts all frying oil, so calories are likely overstated.'],
    });
    const item = draftFromParsed(parsed({ text: '1 poori', food: fried, confidence: 'low' }));
    render(
      <ul>
        <DraftRow item={item} onChange={() => {}} onRemove={() => {}} />
      </ul>,
    );
    expect(screen.getByText(/Please check this one/)).toBeInTheDocument();
    expect(screen.getByText(/frying oil/)).toBeInTheDocument();
  });

  it('offers search or manual entry when nothing matched', () => {
    const onChange = vi.fn();
    const item = draftFromParsed(parsed({ text: 'momos', food: null, confidence: 'none', notes: [] }));
    render(
      <ul>
        <DraftRow item={item} onChange={onChange} onRemove={() => {}} />
      </ul>,
    );
    expect(screen.getByText('Not found in the food database')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Enter it myself' }));
    expect(onChange).toHaveBeenCalledWith(expect.objectContaining({ custom: { name: 'momos', kcal: '', protein_g: '' } }));
  });

  it('updates grams from the amount field', () => {
    const onChange = vi.fn();
    render(
      <ul>
        <DraftRow item={draftFromParsed(parsed())} onChange={onChange} onRemove={() => {}} />
      </ul>,
    );
    fireEvent.change(screen.getByLabelText('Amount'), { target: { value: '120' } });
    expect(onChange).toHaveBeenCalledWith(expect.objectContaining({ grams: 120, portion: '120 g' }));
  });
});
