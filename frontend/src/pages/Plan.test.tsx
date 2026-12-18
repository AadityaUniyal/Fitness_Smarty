import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { ApiError } from '@/lib/api';
import { addDays, localToday } from '@/lib/dates';
import type { MealPlan, PlanItem, WeekPlan } from '@/lib/types';

const mocks = vi.hoisted(() => ({
  mealPlan: vi.fn(),
  makeMealPlan: vi.fn(),
  weekPlan: vi.fn(),
  makeWeekPlan: vi.fn(),
  planAdherence: vi.fn(),
  day: vi.fn(),
  submit: vi.fn(),
}));

vi.mock('@/lib/api', async (importOriginal) => {
  const real = await importOriginal<typeof import('@/lib/api')>();
  return {
    ...real,
    api: {
      ...real.api,
      mealPlan: mocks.mealPlan,
      makeMealPlan: mocks.makeMealPlan,
      weekPlan: mocks.weekPlan,
      makeWeekPlan: mocks.makeWeekPlan,
      planAdherence: mocks.planAdherence,
      day: mocks.day,
    },
  };
});
vi.mock('@/lib/outbox', async (importOriginal) => {
  const real = await importOriginal<typeof import('@/lib/outbox')>();
  real.outbox.submit = mocks.submit; // keep the real queue (pending meals, events), only stub the send
  return real;
});

const { PlanPage } = await import('./Plan');

const item = (meal: PlanItem['meal'], code: string, name: string, extra: Partial<PlanItem> = {}): PlanItem => ({
  meal,
  code,
  name,
  portion: '1 katori',
  level: 1,
  grams: 150,
  kcal: 200,
  protein_g: 8,
  carbs_g: 25,
  fat_g: 6,
  familiar: false,
  ...extra,
});

const PLAN: MealPlan = {
  day: localToday(),
  veg: true,
  method: 'planner',
  targets: { kcal: 1800, protein: 70, carbs: 230, fat: 50 },
  totals: { kcal: 1790, protein: 72, carbs: 228, fat: 49 },
  items: [
    item('breakfast', 'BFP045', 'Vegetable poha', { portion: '1 plate', level: 1.5, grams: 225, familiar: true }),
    item('lunch', 'ASC096', 'Chapati/Roti', { portion: '2 roti', grams: 72 }),
    item('lunch', 'ASC151', 'Washed moong dal'),
    item('snack', 'USDA173944', 'Banana', { portion: '1 banana', grams: 118 }),
    item('dinner', 'ASC113', 'Boiled rice'),
    item('dinner', 'ASC165', 'Kidney bean curry'),
  ],
  meets_target: true,
  notes: ['5 of 6 foods are ones you’ve logged in the last 30 days.'],
};

function renderPage() {
  return render(
    <MemoryRouter>
      <PlanPage />
    </MemoryRouter>,
  );
}

describe('Plan page', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    localStorage.clear();
    mocks.day.mockResolvedValue({
      date: localToday(),
      entries: [],
      totals: { kcal: 0, protein_g: 0, carbs_g: 0, fat_g: 0 },
    });
    mocks.planAdherence.mockResolvedValue({ window_days: 28, planned_days: 0, mean: null, days: [] });
    mocks.submit.mockResolvedValue('synced');
  });

  it('offers to make a plan, sends the vegetarian choice and shows the result', async () => {
    mocks.mealPlan.mockRejectedValueOnce(new ApiError(404, 'No plan for this day')).mockResolvedValue(PLAN);
    mocks.makeMealPlan.mockResolvedValue(PLAN);
    renderPage();
    fireEvent.click(screen.getByRole('radio', { name: 'Vegetarian' }));
    fireEvent.click(await screen.findByRole('button', { name: /Make my plan/ }));
    await waitFor(() => expect(mocks.makeMealPlan).toHaveBeenCalledWith(localToday(), true));
    expect(await screen.findByText('Vegetable poha')).toBeInTheDocument();
    expect(screen.getByText(/1½ × 1 plate/)).toBeInTheDocument();
    expect(screen.getByText('Hits your target')).toBeInTheDocument();
    expect(localStorage.getItem('smarty.plan.veg')).toBe('1');
  });

  it('plans from the mess menu, remembers it for the weekday and marks add-ons', async () => {
    const messPlan: MealPlan = {
      ...PLAN,
      menu: { lunch: ['ASC096', 'ASC165'] },
      items: [
        ...PLAN.items.filter((i) => i.meal !== 'lunch'),
        item('lunch', 'ASC096', 'Chapati/Roti', { portion: '2 roti', grams: 72, familiar: true }),
        item('lunch', 'ASC165', 'Kidney bean curry', { familiar: true }),
        item('lunch', 'USDA171284', 'Curd', { addon: true }),
      ],
    };
    mocks.mealPlan.mockRejectedValueOnce(new ApiError(404, 'No plan for this day')).mockResolvedValue(messPlan);
    mocks.makeMealPlan.mockResolvedValue(messPlan);
    renderPage();
    fireEvent.click(screen.getByRole('radio', { name: 'Hostel mess' }));
    const lunch = screen.getByRole('group', { name: 'Lunch' });
    fireEvent.click(within(lunch).getByRole('button', { name: 'Roti' }));
    fireEvent.click(within(lunch).getByRole('button', { name: 'Rajma' }));
    expect(within(lunch).getByRole('button', { name: 'Rajma' })).toHaveAttribute('aria-pressed', 'true');
    fireEvent.click(await screen.findByRole('button', { name: /Make my plan/ }));
    await waitFor(() =>
      expect(mocks.makeMealPlan).toHaveBeenCalledWith(localToday(), false, { lunch: ['ASC096', 'ASC165'] }),
    );
    expect(await screen.findByText('Add-on: keep or buy')).toBeInTheDocument();
    expect(screen.getAllByText('From the mess')).toHaveLength(2);
    expect(localStorage.getItem('smarty.plan.mode')).toBe('mess');
    const day = new Date(`${localToday()}T00:00:00`).getDay();
    expect(JSON.parse(localStorage.getItem(`smarty.mess.${day}`) ?? '{}').lunch).toHaveLength(2);
  });

  it('colours a macro red only where the plan missed by its own rule', async () => {
    const fill = (name: string) =>
      screen.getByRole('progressbar', { name: `${name} planned against target` }).firstElementChild;
    // Carbs a hair over (not judged), fat at 112% (allowed up to 115%), protein over (fine).
    mocks.mealPlan.mockResolvedValue({ ...PLAN, totals: { kcal: 1790, protein: 80, carbs: 230.4, fat: 56 } });
    const first = renderPage();
    await screen.findByText('Vegetable poha');
    for (const name of ['Protein', 'Carbs', 'Fat']) expect(fill(name)).not.toHaveClass('bg-tomato text-night');
    first.unmount();

    mocks.mealPlan.mockResolvedValue({ ...PLAN, meets_target: false, totals: { ...PLAN.totals, fat: 58 } });
    renderPage();
    await screen.findByText('Vegetable poha');
    expect(fill('Fat')).toHaveClass('bg-tomato text-night'); // 116%
  });

  it('logs a planned meal with its foods and grams', async () => {
    mocks.mealPlan.mockResolvedValue(PLAN);
    renderPage();
    await screen.findByText('Vegetable poha');
    const buttons = screen.getAllByRole('button', { name: /Ate this, log it/ });
    expect(buttons).toHaveLength(4);
    fireEvent.click(buttons[1]); // lunch
    await waitFor(() => expect(mocks.submit).toHaveBeenCalled());
    const [body] = mocks.submit.mock.calls[0];
    expect(body).toMatchObject({
      eaten_on: localToday(),
      meal: 'lunch',
      items: [
        { food_code: 'ASC096', grams: 72, portion_text: '2 roti' },
        { food_code: 'ASC151', grams: 150, portion_text: '1 katori' },
      ],
    });
  });

  it('marks meals already logged and offers no logging for tomorrow', async () => {
    mocks.mealPlan.mockResolvedValue(PLAN);
    mocks.day.mockResolvedValue({
      date: localToday(),
      entries: [{ meal: 'snack', food_code: 'USDA173944' }],
      totals: { kcal: 105, protein_g: 1, carbs_g: 27, fat_g: 0 },
    });
    renderPage();
    await screen.findByText('Vegetable poha');
    expect(screen.getByText('Logged')).toBeInTheDocument();
    expect(screen.getAllByRole('button', { name: /Ate this, log it/ })).toHaveLength(3);
    fireEvent.click(screen.getByRole('radio', { name: 'Tomorrow' }));
    await waitFor(() => expect(screen.queryAllByRole('button', { name: /Ate this, log it/ })).toHaveLength(0));
  });

  it('plans the week from today, shows its cost and each day', async () => {
    const days = Array.from({ length: 7 }, (_, i) => ({
      ...PLAN,
      day: addDays(localToday(), i),
      cost: 120,
      items: i === 2 ? [item('dinner', 'ASC162', 'Chole')] : PLAN.items,
    }));
    const week: WeekPlan = { start: localToday(), method: 'week', days, cost: 840, distinct_foods: 18 };
    mocks.weekPlan.mockRejectedValueOnce(new ApiError(404, 'No plans for this week')).mockResolvedValue(week);
    mocks.makeWeekPlan.mockResolvedValue(week);
    renderPage();
    fireEvent.click(screen.getByRole('radio', { name: 'This week' }));
    fireEvent.click(await screen.findByRole('button', { name: /Make my week/ }));
    await waitFor(() => expect(mocks.makeWeekPlan).toHaveBeenCalledWith(localToday(), false, null, {}));
    expect(await screen.findByText(/₹840/)).toBeInTheDocument();
    expect(screen.getByText(/7 of 7 days hit your target · 18 different dishes/)).toBeInTheDocument();
    expect(screen.getByText('Vegetable poha')).toBeInTheDocument();
    fireEvent.click(screen.getAllByRole('tab')[2]);
    expect(await screen.findByText('Chole')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /Ate this, log it/ })).not.toBeInTheDocument();
  });
});
