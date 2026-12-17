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
  authFeatures: vi.fn(),
  parseMealPhoto: vi.fn(),
}));

// jsdom can't decode images, so the shrinking step is replaced; lib/photo.test.ts covers its sizing.
vi.mock('@/lib/photo', () => ({ shrinkPhoto: vi.fn(async () => ({ data: 'c21hbGw=', mimeType: 'image/jpeg' })) }));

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
    mocks.authFeatures.mockResolvedValue({ password_reset: false, meal_photo: false });
  });

  it('offers AI only for a food the parser missed, and replaces that read with the AI one', async () => {
    mocks.parseMeal.mockResolvedValue(parsed([item('roti', food('R1', 'Roti')), item('litti', null)], true));
    mocks.parseMealWithAI.mockResolvedValue(
      parsed([item('1 piece roti', food('R1', 'Roti')), item('2 piece litti', food('L1', 'Litti'))], true),
    );
    readMeal('roti, litti');

    expect(await screen.findByText(/couldn’t find one of these foods/)).toBeInTheDocument();
    expect(screen.getByText(/Only the text you typed is sent to an AI service/)).toBeInTheDocument();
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

describe('Meal photos on the log page', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mocks.day.mockResolvedValue({ date: localToday(), entries: [], totals: zero });
    mocks.searchFoods.mockResolvedValue([]);
    URL.createObjectURL = vi.fn(() => 'blob:meal');
    URL.revokeObjectURL = vi.fn();
  });

  function renderPage() {
    render(
      <MemoryRouter>
        <LogPage />
      </MemoryRouter>,
    );
  }

  it('hides the photo button when the server has no photo reader', async () => {
    mocks.authFeatures.mockResolvedValue({ password_reset: false, meal_photo: false });
    renderPage();
    await waitFor(() => expect(mocks.authFeatures).toHaveBeenCalled());
    expect(screen.queryByRole('button', { name: /Snap your plate/ })).not.toBeInTheDocument();
  });

  it('reads a photo into draft items to check before saving, and says where the photo goes', async () => {
    mocks.authFeatures.mockResolvedValue({ password_reset: false, meal_photo: true });
    mocks.parseMealPhoto.mockResolvedValue(parsed([item('1 plate rajma', food('RJ', 'Rajma'))], true));
    renderPage();
    expect(await screen.findByRole('button', { name: /Snap your plate/ })).toBeInTheDocument();
    expect(screen.getByText(/Photos go to Google Gemini/)).toBeInTheDocument();

    const file = new File(['x'], 'plate.jpg', { type: 'image/jpeg' });
    fireEvent.change(screen.getByLabelText('Meal photo'), { target: { files: [file] } });

    await waitFor(() => expect(mocks.parseMealPhoto).toHaveBeenCalledWith('c21hbGw=', 'image/jpeg'));
    expect(await screen.findByText('Rajma')).toBeInTheDocument();
    expect(screen.getByText(/Found 1 food in your photo/)).toBeInTheDocument();
    expect(URL.revokeObjectURL).toHaveBeenCalledWith('blob:meal');
  });

  it('explains when the photo shows no food', async () => {
    mocks.authFeatures.mockResolvedValue({ password_reset: false, meal_photo: true });
    mocks.parseMealPhoto.mockResolvedValue(parsed([], true));
    renderPage();
    const file = new File(['x'], 'cat.jpg', { type: 'image/jpeg' });
    fireEvent.change(await screen.findByLabelText('Meal photo'), { target: { files: [file] } });
    expect(await screen.findByText(/No food found in that photo/)).toBeInTheDocument();
  });
});
