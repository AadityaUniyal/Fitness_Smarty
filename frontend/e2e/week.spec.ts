import { expect, test, type Locator, type Page } from '@playwright/test';

/** The "This week" meal plan: make seven daily plans at once, read the week's cost and days on target, open a
 * later day and swap one of its dishes. */

const PASSWORD = 'e2e password 123';

// Copied from journey.spec.ts: importing one spec file from another would register its tests twice.
async function signUp(page: Page, email: string) {
  await page.goto('/register');
  await page.getByLabel('Your name').fill('Meera');
  await page.getByLabel('Email').fill(email);
  await page.getByLabel('Password').fill(PASSWORD);
  await page.getByRole('button', { name: 'Create account' }).click();
}

async function onboard(page: Page) {
  const next = () => page.getByRole('button', { name: /Next|Set my target/ }).click();
  await expect(page.getByRole('heading', { name: 'First, who’s eating?' })).toBeVisible();
  await next();
  await page.getByLabel('Birth year').fill('2004');
  await page.getByLabel('Height (cm)').fill('162');
  await page.getByLabel('Weight (kg)').fill('58');
  await next();
  await expect(page.getByRole('heading', { name: 'How active are you?' })).toBeVisible();
  await next();
  await page.getByRole('radio', { name: /Build muscle/ }).click();
  await next();
  await expect(page.getByRole('heading', { name: 'What’s the goal?' })).toBeVisible();
  await next();
}

function dayFromToday(offset: number): Date {
  const d = new Date();
  d.setDate(d.getDate() + offset);
  return d;
}

/** A date `offset` days from today as the app writes it, e.g. "Tuesday, 22 December" (lib/dates formatLong). */
const longDate = (offset: number) =>
  dayFromToday(offset).toLocaleDateString('en-IN', { weekday: 'long', day: 'numeric', month: 'long' });

/** The local calendar date `offset` days from today as YYYY-MM-DD, like lib/dates localToday. */
function isoDate(offset: number): string {
  const d = dayFromToday(offset);
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
}

/** Two earlier days of food, as in `_history` in backend/tests/test_planner.py. The e2e catalog is USDA staples
 * only, where no everyday planner food can be the staple of lunch or dinner (rice, roti and dal come from INDB),
 * so a new user gets "No plan fits these foods". Logged white bread gives those meals their staple. */
const HISTORY: Record<string, { food_code: string; grams: number }[]> = {
  breakfast: [{ food_code: 'USDA172688', grams: 64 }], // brown bread
  lunch: [
    { food_code: 'USDA174924', grams: 60 }, // white bread
    { food_code: 'USDA170438', grams: 150 }, // boiled potato
  ],
  dinner: [
    { food_code: 'USDA174924', grams: 60 },
    { food_code: 'USDA170438', grams: 150 },
  ],
  snack: [{ food_code: 'USDA173944', grams: 118 }], // banana
};

async function logHistory(page: Page, api: string, token: string) {
  for (const back of [1, 2]) {
    for (const [meal, items] of Object.entries(HISTORY)) {
      const r = await page.request.post(`${api}/api/log`, {
        headers: { Authorization: `Bearer ${token}` },
        data: { eaten_on: isoDate(-back), meal, items },
      });
      expect(r.ok(), await r.text()).toBe(true);
    }
  }
}

/** The card (a <section>) whose heading is `title`. */
const card = (page: Page, title: string): Locator =>
  page.locator('section').filter({ has: page.getByRole('heading', { name: title, exact: true }) });

const rupees = (text: string) => Number(text.replace(/\D/g, ''));

/** The week card shows a positive rupee cost for the week, and it is the sum of the seven day tabs' costs. */
async function expectCostsAddUp(week: Locator) {
  await expect(async () => {
    const total = await week.getByText(/^₹[\d,]+\s*for the week$/).innerText();
    const days = (await week.getByRole('tab').allInnerTexts()).map((t) => /₹([\d,]+)/.exec(t)?.[1] ?? '');
    expect(days).toHaveLength(7);
    expect(
      days.every((d) => rupees(d) > 0),
      `day costs: ${days.join(', ')}`,
    ).toBe(true);
    expect(rupees(total)).toBe(days.reduce((s, d) => s + rupees(d), 0));
  }).toPass({ timeout: 15_000 });
}

test('make a week of meal plans, open a later day and swap a dish', async ({ page }) => {
  test.setTimeout(240_000); // planning seven days is the slowest call in the app
  // The register response gives the API's address and the new account's token, for logging past days.
  const registered = page.waitForResponse(
    (r) => r.url().endsWith('/api/auth/register') && r.request().method() === 'POST',
  );
  await signUp(page, `week-${Date.now()}@example.com`);
  const reg = await registered;
  expect(reg.status()).toBe(201);
  const { access_token: token } = await reg.json();
  await onboard(page);
  // The profile is saved when onboarding reaches the look picker.
  await expect(page.getByRole('heading', { name: 'Pick your look' })).toBeVisible();
  await logHistory(page, new URL(reg.url()).origin, token);

  await page.goto('/eat?view=plan');
  await page.getByRole('radiogroup', { name: 'Which day' }).getByRole('radio', { name: 'This week' }).click();
  await page.getByRole('button', { name: 'Make my week' }).click();

  const week = card(page, 'Your week');
  await expect(week).toBeVisible({ timeout: 120_000 });
  await expect(week.getByText(/^[0-7] of 7 days hit your target · \d+ different dishes$/)).toBeVisible();
  const tabs = week.getByRole('tab');
  await expect(tabs).toHaveCount(7);
  await expectCostsAddUp(week);
  for (let i = 0; i < 7; i++) {
    await expect(tabs.nth(i)).toHaveAttribute('aria-label', new RegExp(`^${longDate(i)}, (hits target|close)$`));
  }
  await expect(tabs.nth(0)).toHaveAttribute('aria-selected', 'true');
  await expect(page.getByRole('heading', { name: `Plan for ${longDate(0)}` })).toBeVisible();

  // Open a later day: its own plan replaces today's below the week card.
  await tabs.nth(3).click();
  await expect(tabs.nth(3)).toHaveAttribute('aria-selected', 'true');
  await expect(tabs.nth(0)).toHaveAttribute('aria-selected', 'false');
  await expect(page.getByRole('heading', { name: `Plan for ${longDate(3)}` })).toBeVisible();
  await expect(page.getByRole('heading', { name: `Plan for ${longDate(0)}` })).toHaveCount(0);

  // Swap one breakfast dish on that day: that dish leaves breakfast, the other meals stay, the week stays whole.
  const breakfast = card(page, 'Breakfast');
  const others = ['Lunch', 'Snacks', 'Dinner'].map((meal) => card(page, meal).getByRole('listitem'));
  const before = await Promise.all(others.map((items) => items.allTextContents()));
  expect(before.every((texts) => texts.length > 0)).toBe(true);
  const swap = breakfast.getByRole('button', { name: /^Swap .+ for something else$/ }).first();
  const label = (await swap.getAttribute('aria-label')) ?? '';
  expect(label).toMatch(/^Swap .+ for something else$/);
  const swapped = page.waitForResponse((r) => r.url().includes('/api/plan/swap') && r.request().method() === 'POST', {
    timeout: 60_000,
  });
  await swap.click();
  const res = await swapped;
  expect(res.status(), await res.text()).toBe(200);
  await expect(breakfast.getByRole('button', { name: label, exact: true })).toHaveCount(0);
  for (const [i, items] of others.entries()) await expect(items).toHaveText(before[i]);

  await expect(tabs).toHaveCount(7);
  await expect(tabs.nth(3)).toHaveAttribute('aria-selected', 'true');
  await expect(page.getByRole('heading', { name: `Plan for ${longDate(3)}` })).toBeVisible();
  await expectCostsAddUp(week);
  await expect(page.getByRole('alert')).toHaveCount(0);
  await expect(page.getByText(/No plan fits|Couldn't load|Nothing else fits/)).toHaveCount(0);
});
