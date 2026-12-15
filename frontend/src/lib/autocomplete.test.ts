import { describe, expect, it } from 'vitest';
import { activeItem, withoutActiveItem } from './autocomplete';

describe('meal box autocomplete', () => {
  it('searches only the item being typed', () => {
    expect(activeItem('2 roti, ek katori da')).toMatchObject({ count: 1, query: 'da' });
    expect(activeItem('poha aur cha')).toMatchObject({ count: null, query: 'cha' });
  });

  it('reads digits, Hindi number words and fractions as the amount', () => {
    expect(activeItem('3 idl').count).toBe(3);
    expect(activeItem('do paratha').count).toBe(2);
    expect(activeItem('dedh plate biryani').count).toBe(1.5);
  });

  it('does not treat a lone word as an amount', () => {
    // "do" on its own is still being typed: it may be the start of "dosa".
    expect(activeItem('do')).toMatchObject({ count: null, query: 'do' });
  });

  it('removes the picked item and its separator', () => {
    expect(withoutActiveItem('2 roti, ek katori da')).toBe('2 roti');
    expect(withoutActiveItem('poha aur cha')).toBe('poha');
    expect(withoutActiveItem('rajma')).toBe('');
  });
});
