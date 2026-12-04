import { expect, test } from '@playwright/test';

// Every page renders without errors, has one main heading, no horizontal scrolling and no unlabeled controls.
const PAGES = ['/app/dashboard', '/app/resumes', '/app/resumes/upload', '/app/resumes/new', '/app/jobs', '/app/jobs/recommended', '/app/jobs/saved', '/app/jobs/tracker',
  '/app/interview', '/app/interview/questions', '/app/calendar', '/app/analytics', '/app/billing', '/app/settings'];

test('every page, logged in', async ({ page }) => {
  const errors = [];
  page.on('pageerror', (e) => errors.push(e.message));
  page.on('console', (m) => { if (m.type() === 'error' && !/401|Failed to load resource/.test(m.text())) errors.push(m.text()); });
  await page.goto('/register');
  await page.getByLabel('Full name').fill('Page Check');
  await page.getByLabel('Email').fill(`pages${Date.now()}@example.com`);
  await page.getByLabel('Password').fill('Page-check-pass1');
  await page.getByRole('button', { name: 'Create account' }).click();
  await expect(page.getByRole('heading', { name: 'Hello, Page' })).toBeVisible();
  for (const url of PAGES) {
    await page.goto(url);
    await expect(page.getByRole('heading', { level: 1 })).toHaveCount(1);
    await expect(page.getByRole('status').filter({ hasText: 'Loading' })).toHaveCount(0);
    const width = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
    expect(width, `${url} scrolls sideways`).toBeLessThanOrEqual(1);
    const unlabeled = await page.evaluate(() => [...document.querySelectorAll('input:not([type=hidden]):not(.sr-only), select, textarea, button')]
      .filter((el) => el.offsetParent && !(el.labels?.length || el.getAttribute('aria-label') || el.textContent.trim() || el.getAttribute('aria-labelledby')))
      .map((el) => el.outerHTML.slice(0, 80)));
    expect(unlabeled, `${url} has controls without a label`).toEqual([]);
  }
  expect(errors).toEqual([]);
});

test('public pages and the landing page make no unbacked claims', async ({ page }) => {
  for (const url of ['/', '/login', '/register', '/forgot-password']) {
    await page.goto(url);
    await expect(page.getByRole('heading', { level: 1 })).toBeVisible();
    expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)).toBeLessThanOrEqual(1);
  }
  await page.goto('/');
  await expect(page.locator('body')).not.toContainText(/users|98%|trusted by|google|microsoft|free trial/i);
});
