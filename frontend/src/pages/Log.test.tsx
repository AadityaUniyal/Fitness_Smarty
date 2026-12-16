import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { localToday } from '@/lib/dates';
import type { Food, ParsedItem, ParseOut } from '@/lib/types';

const mocks = vi.hoisted(() => ({
  day: vi.fn(),
  parseMeal: vi.fn(),
  parseMealWithAI: vi.fn(),
  searchFoods: vi.fn(),
}));

vi.mock('@/lib/api', async (importOriginal) => {
  const real = await importOriginal<typeof import('@/lib/api')>();
  return { ...real, api: { ...real.api, ...mocks } };
});

const { LogPage } = await import('./Log');

const zero = { kcal: 0, protein_g: 0, carbs_g: 0, fat_g: 0 };
const food = (code: string, name: string): Food => ({
  code,
  name,
  kcal_100g: 100,
  protein_100g: 5,
  carbs_100g: 15,
  fat_100g: 2,
  serving_unit: 'piece',
  serving_g: 40,
  source: 'INDB',
  quality_flags: [],
  quality_notes: [],
});
const item = (text: string, found: Food | null): ParsedItem => ({
  text,
  quantity: 1,
  unit: null,
  food: found,
  grams: found ? 40 : 0,
  nutrients: found ? { kcal: 40, protein_g: 2, carbs_g: 6, fat_g: 1 } : zero,
  confidence: found ? 'high' : 'none',
  notes: [],
  alternatives: [],
});
const parsed = (items: ParsedItem[], ai_available: boolean): ParseOut => ({ items, totals: zero, ai_available });

function readMeal(text: string) {
  render(
    <MemoryRouter>
      <LogPage />
    </MemoryRouter>,
  );
  fireEvent.change(screen.getByRole('combobox'), { target: { value: text } });
  fireEvent.click(screen.getByRole('button', { name: 'Find foods' }));
}

describe('Ask AI on the log page', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mocks.day.mockResolvedValue({ date: localToday(), entries: [], totals: zero });
    mocks.searchFoods.mockResolvedValue([]);
  });

  it('offers AI only for a food the parser missed, and replaces that read with the AI one', async () => {
    mocks.parseMeal.mockResolvedValue(parsed([item('roti', food('R1', 'Roti')), item('litti', null)], true));
    mocks.parseMealWithAI.mockResolvedValue(
      parsed([item('1 piece roti', food('R1', 'Roti')), item('2 piece litti', food('L1', 'Litti'))], true),
    );
    readMeal('roti, litti');

    expect(await screen.findByText(/couldn’t find one of these foods/)).toBeInTheDocument();
    expect(screen.getByText(/Only the text you typed is sent to Groq/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: /Ask AI/ }));

    await waitFor(() => expect(mocks.parseMealWithAI).toHaveBeenCalledWith('roti, litti'));
    expect(await screen.findByText('Litti')).toBeInTheDocument();
    expect(screen.getAllByText('Roti')).toHaveLength(1); // the first read was replaced, not doubled
    expect(screen.queryByRole('button', { name: /Ask AI/ })).not.toBeInTheDocument();
  });

  it('never offers AI when the server has none', async () => {
    mocks.parseMeal.mockResolvedValueOnce(parsed([item('litti', null)], false));
    readMeal('litti');
    await waitFor(() => expect(mocks.parseMeal).toHaveBeenCalled());
    expect(screen.queryByRole('button', { name: /Ask AI/ })).not.toBeInTheDocument();
  });

  it('says so when the AI finds nothing either', async () => {
    mocks.parseMeal.mockResolvedValue(parsed([], true));
    mocks.parseMealWithAI.mockResolvedValue(parsed([], true));
    readMeal('asdf');
    fireEvent.click(await screen.findByRole('button', { name: /Ask AI/ }));
    expect(await screen.findByText(/AI found no foods in that either/)).toBeInTheDocument();
  });
});
