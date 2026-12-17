import { expect, test, type Page } from '@playwright/test';

/** One person's first day: sign up, onboard, pick a look, see the roadmap and today's targets, then sign out and
 * back in. */

const PASSWORD = 'e2e password 123';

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

test('sign up, onboard, see targets, sign out and back in', async ({ page }) => {
  const email = `meera-${Date.now()}@example.com`;
  await signUp(page, email);
  await onboard(page);
  // Onboarding ends on the look picker; the preview is the real body model and planner.
  await expect(page.getByRole('heading', { name: 'Pick your look' })).toBeVisible();
  await page.getByRole('radio', { name: /^Muscular/ }).click();
  await expect(page.getByText(/^(On course|Getting as close)/).first()).toBeVisible();
  await page.getByRole('button', { name: 'Start my roadmap' }).click();

  await expect(page.getByRole('heading', { name: 'Namaste, Meera' })).toBeVisible();
  await expect(page.getByText('Muscular roadmap')).toBeVisible();
  await expect(page.getByRole('list', { name: "Today's goals" })).toBeVisible();

  await page.getByRole('link', { name: 'Me', exact: true }).first().click();
  await page.getByRole('button', { name: 'Sign out', exact: true }).click();
  await page.goto('/login');
  await page.getByLabel('Email').fill(email);
  await page.getByLabel('Password').fill(PASSWORD);
  await page.getByRole('button', { name: 'Sign in' }).click();
  await expect(page.getByRole('heading', { name: 'Namaste, Meera' })).toBeVisible();
});

test('log a meal by typing it, and see it on the day', async ({ page }) => {
  await signUp(page, `log-${Date.now()}@example.com`);
  await onboard(page);
  await page.goto('/log?meal=breakfast');
  await page.locator('#meal-text').fill('2 boiled eggs and 1 banana');
  await page.getByRole('button', { name: 'Find foods' }).click();
  await page.getByRole('button', { name: /^Add to breakfast/ }).click();
  await expect(page.getByRole('button', { name: /Delete Boiled egg/ })).toBeVisible();
  await expect(page.getByRole('button', { name: /Delete Banana/ })).toBeVisible();
});

test('the trainer builds a week of workouts', async ({ page }) => {
  await signUp(page, `train-${Date.now()}@example.com`);
  await onboard(page);
  await page.getByRole('link', { name: 'Train' }).first().click();
  const week = page.getByRole('navigation', { name: 'This week' });
  await expect(week).toBeVisible();
  await expect(week.getByRole('button')).toHaveCount(7);
  await expect(page.getByText(/kcal/).first()).toBeVisible();
});
