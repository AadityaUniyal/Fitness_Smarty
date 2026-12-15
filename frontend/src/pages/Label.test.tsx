import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { food } from '@/test/fixtures';
import type { LabelledMeal, User } from '@/lib/types';

const mocks = vi.hoisted(() => ({
  user: { id: 1, name: 'Asha', is_demo: false } as unknown as User,
  labels: vi.fn(),
  saveLabels: vi.fn(),
  searchFoods: vi.fn(),
  parseMeal: vi.fn(),
}));

vi.mock('@/lib/auth', () => ({ useUser: () => mocks.user }));
vi.mock('@/lib/api', async (importOriginal) => {
  const real = await importOriginal<typeof import('@/lib/api')>();
  return {
    ...real,
    api: {
      ...real.api,
      labels: mocks.labels,
      saveLabels: mocks.saveLabels,
      searchFoods: mocks.searchFoods,
      parseMeal: mocks.parseMeal,
    },
  };
});

const { LabelPage, rowProblem, toLabelItem } = await import('./Label');

const TODO: LabelledMeal = { id: 7, author: 'C01', text: '2 roti aur dal', status: 'todo', items: null };

function renderPage() {
  return render(
    <MemoryRouter>
      <LabelPage />
    </MemoryRouter>,
  );
}

describe('Label page', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mocks.user = { id: 1, name: 'Asha', is_demo: false } as unknown as User;
    mocks.labels.mockResolvedValue([TODO]);
    mocks.saveLabels.mockResolvedValue({ ...TODO, status: 'done' });
    mocks.searchFoods.mockResolvedValue([food({ code: 'R1', name: 'Chapati/Roti' })]);
  });

  it('labels blind: shows the meal, never asks the parser, and saves what the labeller picked', async () => {
    renderPage();
    expect(await screen.findByText('“2 roti aur dal”')).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText('Words for it (optional)'), { target: { value: 'roti' } });
    fireEvent.change(screen.getByLabelText('Search the food database'), { target: { value: 'roti' } });
    fireEvent.click(await screen.findByRole('button', { name: /Chapati\/Roti/ }));
    fireEvent.change(screen.getByLabelText('Amount'), { target: { value: '2' } });

    fireEvent.click(screen.getByRole('button', { name: /Add a food/ }));
    fireEvent.click(screen.getAllByLabelText('Not in the food database')[1]);
    fireEvent.click(screen.getByRole('button', { name: 'Save labels' }));

    await waitFor(() => expect(mocks.saveLabels).toHaveBeenCalledTimes(1));
    expect(mocks.saveLabels).toHaveBeenCalledWith(7, [
      { said: 'roti', codes: ['R1'], qty: 2, unit: null },
      { said: '', codes: [], qty: 1, unit: null },
    ]);
    expect(mocks.parseMeal).not.toHaveBeenCalled();
  });

  it('will not save a food row with nothing picked', async () => {
    renderPage();
    await screen.findByText('“2 roti aur dal”');
    fireEvent.click(screen.getByRole('button', { name: 'Save labels' }));
    expect(await screen.findByText(/Item 1: pick a food/)).toBeInTheDocument();
    expect(mocks.saveLabels).not.toHaveBeenCalled();
  });

  it('turns demo accounts away, since their data is deleted after a day', () => {
    mocks.user = { id: 2, name: 'Demo', is_demo: true } as unknown as User;
    renderPage();
    expect(screen.getByText('Labels need a real account')).toBeInTheDocument();
    expect(mocks.labels).not.toHaveBeenCalled();
  });
});

describe('label rows', () => {
  const row = { key: 1, said: ' dal ', foods: [food({ code: 'D1' }), food({ code: 'D2' })], absent: false, qty: '1', unit: 'katori' as const };

  it('turn into eval items with every accepted food', () => {
    expect(toLabelItem(row)).toEqual({ said: 'dal', codes: ['D1', 'D2'], qty: 1, unit: 'katori' });
    expect(toLabelItem({ ...row, absent: true, unit: '' })).toEqual({ said: 'dal', codes: [], qty: 1, unit: null });
  });

  it('need a food (or "not in the database") and a sensible amount', () => {
    expect(rowProblem(row, 0)).toBeNull();
    expect(rowProblem({ ...row, foods: [] }, 1)).toMatch(/Item 2: pick a food/);
    expect(rowProblem({ ...row, foods: [], absent: true }, 0)).toBeNull();
    expect(rowProblem({ ...row, qty: '0' }, 0)).toMatch(/amount/);
    expect(rowProblem({ ...row, qty: 'two' }, 0)).toMatch(/amount/);
  });
});
