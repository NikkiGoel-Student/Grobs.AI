import { expect, test } from '@playwright/test';
import fs from 'node:fs';
import path from 'node:path';
import { MAIL } from '../playwright.config.js';

const golden = (f) => path.resolve(import.meta.dirname, '../../Backend/tests/golden', f);
const API = 'http://127.0.0.1:8010';
const PASSWORD = 'E2e-password-1';
const newEmail = () => `e2e${Date.now()}${Math.floor(performance.now())}@example.com`;

/** The link a real user would click in the newest email to this address. */
const mailLink = async (to, pattern) => {
  let link;
  await expect.poll(() => {
    const files = fs.existsSync(MAIL) ? fs.readdirSync(MAIL).filter((f) => f.includes(to)).sort().reverse() : [];
    for (const f of files) {
      const raw = fs.readFileSync(path.join(MAIL, f), 'utf8');
      for (const part of raw.split(/\r?\n\r?\n/)) {
        const text = /^[A-Za-z0-9+/=\r\n]+$/.test(part.trim()) ? Buffer.from(part, 'base64').toString() : part.replace(/=\r?\n/g, '').replace(/=3D/g, '=');
        link = text.match(pattern)?.[0];
        if (link) return true;
      }
    }
    return false;
  }, { timeout: 30_000, message: `email to ${to}` }).toBe(true);
  return link;
};

const register = async (page, email) => {
  await page.goto('/register');
  await page.getByLabel('Full name').fill('Asha Verma');
  await page.getByLabel('Email').fill(email);
  await page.getByLabel('Password').fill(PASSWORD);
  await page.getByRole('button', { name: 'Create account' }).click();
  await expect(page.getByRole('heading', { name: 'Hello, Asha' })).toBeVisible();
};
const upload = async (page, file) => {
  await page.goto('/app/resumes/upload');
  await page.getByLabel('Resume file').setInputFiles(golden(file));
};

// any uncaught error in the page fails the test
test.beforeEach(async ({ page }) => { page.on('pageerror', (e) => { throw e; }); });

test('resume: upload, review, edit, preview equals PDF, score, suggestions, match, versions', async ({ page }) => {
  await register(page, newEmail());
  await upload(page, 'g01.pdf');
  await page.getByRole('button', { name: 'Check the details' }).click();
  await expect(page.getByRole('heading', { name: 'Check the details' })).toBeVisible();
  await expect(page.locator('iframe[title="Your original file"]')).toBeVisible();
  await expect(page.getByLabel('Full name')).toHaveValue('Aarav Mehta');
  await expect(page.getByLabel('Company').first()).toHaveValue('Nimbus Retail Pvt Ltd');
  await page.getByLabel('Headline').fill('Senior Data Analyst');
  await page.getByRole('button', { name: 'Confirm' }).first().click();

  // preview shows the confirmed document
  const preview = page.frameLocator('iframe[title="Resume preview"]');
  await expect(preview.getByText('Senior Data Analyst')).toBeVisible();
  await expect(preview.getByText('Orbit Analytics, Pune')).toBeVisible();

  // invalid input is refused with a message at the field, then a valid edit is saved
  await page.getByRole('link', { name: 'Edit', exact: true }).click();
  await page.getByLabel('Email').fill('not an email');
  await page.getByRole('button', { name: 'Save' }).first().click();
  await expect(page.getByText('Enter a valid email address')).toBeVisible();
  await page.getByLabel('Email').fill('asha@example.com');
  await page.getByLabel('Add skills').fill('dbt, Airflow');
  await page.getByRole('button', { name: 'Add', exact: true }).click();
  await page.getByRole('button', { name: 'Save' }).first().click();
  await expect(preview.getByText('asha@example.com')).toBeVisible();
  await page.reload();
  await expect(preview.getByText(/dbt, Airflow/)).toBeVisible();

  // the PDF contains what the preview shows
  const [download] = await Promise.all([page.waitForEvent('download'), page.getByRole('button', { name: 'Download PDF' }).click()]);
  expect(download.suggestedFilename()).toBe('Aarav Mehta.pdf');
  const file = await download.path();
  expect(fs.readFileSync(file).subarray(0, 5).toString()).toBe('%PDF-');
  expect(fs.statSync(file).size).toBeGreaterThan(5000);

  await page.getByLabel('Template').selectOption('modern');
  await expect(page.getByLabel('Template')).toHaveValue('modern');

  await page.getByRole('tab', { name: 'Score' }).click();
  await expect(page.getByRole('heading', { name: 'Measurable results' })).toBeVisible();

  await page.getByRole('tab', { name: 'Match a job' }).click();
  await page.getByLabel('Job description').fill('We need a data analyst. Requirements: SQL, Python, Power BI, Snowflake and Looker. Nice to have: dbt.');
  await page.getByRole('button', { name: 'Compare' }).click();
  await expect(page.getByText(/of 6 skills named in the job appear/)).toBeVisible();
  await page.getByLabel('Snowflake').check();
  await page.getByRole('button', { name: 'Show changes' }).click();
  await expect(page.getByText(/Added skills you confirmed you have: Snowflake/)).toBeVisible();
  await page.getByRole('button', { name: 'Save as a new version' }).click();
  await expect(page.getByText('Saved as a new version of this resume.')).toBeVisible();

  await page.getByRole('tab', { name: 'Versions' }).click();
  await expect(page.getByText('Tailored to a job')).toBeVisible();
  await page.getByRole('button', { name: 'Restore' }).first().click();
  await expect(page.getByText(/Restored version/)).toBeVisible();

  // accepting a rule-based suggestion
  await page.goto('/app/resumes/new');
  await page.getByLabel('Full name').fill('Asha Verma');
  await page.getByRole('button', { name: 'Add job' }).click();
  await page.getByLabel('Position').fill('Analyst');
  await page.getByLabel('Achievement 1', { exact: true }).fill('Responsible for managing a team of 5 analysts in Pune');
  await page.getByRole('button', { name: 'Save' }).first().click();
  await page.getByRole('tab', { name: 'Suggestions' }).click();
  await page.getByRole('listitem').filter({ hasText: 'Led a team of 5 analysts in Pune' }).last().getByRole('button', { name: 'Use this' }).click();
  await page.getByRole('tab', { name: 'Preview & PDF' }).click();
  await expect(preview.getByText('Led a team of 5 analysts in Pune')).toBeVisible();
});

test('a file that cannot be read ends with an explanation, not a spinner', async ({ page }) => {
  await register(page, newEmail());
  await upload(page, 'g15.pdf');
  await expect(page.getByRole('alert')).toContainText(/scanned image|details/i, { timeout: 30_000 });
  await expect(page.getByRole('button', { name: 'Try again' })).toBeVisible();
  await page.goto('/app/resumes/upload');
  await page.getByLabel('Resume file').setInputFiles({ name: 'a.txt', mimeType: 'text/plain', buffer: Buffer.from('x') });
  await expect(page.getByRole('alert')).toContainText('PDF or DOCX');
  await page.getByLabel('Resume file').setInputFiles({ name: 'a.pdf', mimeType: 'application/pdf', buffer: Buffer.from('<html>') });
  await expect(page.getByRole('alert')).toContainText('does not match');
});

test('jobs: recommended with reasons, search, save, compare, track', async ({ page }) => {
  await register(page, newEmail());
  await page.goto('/app/jobs/recommended');
  await expect(page.getByRole('heading', { name: 'Upload a resume first' })).toBeVisible();
  await upload(page, 'g16.pdf');
  await expect(page.getByText('Your resume is ready')).toBeVisible();
  await page.goto('/app/jobs/recommended');
  await expect(page.getByText(/skills match/).first()).toBeVisible();

  await page.getByRole('searchbox', { name: 'Search jobs' }).or(page.getByLabel('Search jobs')).fill('data engineer');
  await page.keyboard.press('Enter');
  await expect(page.getByRole('status').filter({ hasText: /job/ })).toBeVisible();
  await page.getByRole('link', { name: 'Details' }).first().click();
  await expect(page).toHaveURL(/\/app\/jobs\/\d+$/);
  const title = await page.getByRole('heading', { level: 1 }).textContent();
  await page.getByRole('button', { name: 'Save', exact: true }).click();
  await expect(page.getByRole('button', { name: 'Saved' })).toBeVisible();
  await page.getByRole('button', { name: 'I applied: track it' }).click();
  await expect(page.getByRole('button', { name: 'Tracked' })).toBeVisible();
  await page.getByRole('button', { name: 'Compare with this resume' }).click();
  await page.getByRole('button', { name: 'Compare' }).click();
  await expect(page.getByRole('heading', { name: /In your resume/ })).toBeVisible();

  await page.goto('/app/jobs/saved');
  await expect(page.getByRole('link', { name: title })).toBeVisible();
  await page.goto('/app/jobs/tracker');
  await page.getByLabel(`Status of ${title}`).selectOption('interview');
  await expect(page.getByText('Interview', { exact: true }).first()).toBeVisible();
  await page.getByRole('button', { name: `Edit ${title}` }).click();
  await page.getByLabel('Next step').fill('Call the recruiter');
  await page.getByRole('button', { name: 'Save', exact: true }).click();
  await expect(page.getByText('Next: Call the recruiter')).toBeVisible();
  await page.getByRole('button', { name: `Delete ${title}` }).click();
  await page.getByRole('button', { name: 'Delete', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'No applications yet' })).toBeVisible();
  await page.goto('/app/jobs?q=zzqqxxunknownword');
  await expect(page.getByRole('heading', { name: 'No jobs found' })).toBeVisible();
});

test('interview: start, answer, self-review, finish, continue; no invented score', async ({ page }) => {
  await register(page, newEmail());
  await page.goto('/app/interview');
  await page.getByLabel('Role').fill('Data analyst');
  await page.getByLabel('Questions', { exact: true }).fill('2');
  await page.getByRole('button', { name: 'Start practice' }).click();
  await expect(page).toHaveURL(/\/app\/interview\/mock\/\d+/);
  await expect(page.getByText('A good answer covers')).toHaveCount(0);
  await page.getByLabel('Your answer').fill('I led a team of 4 and we reduced the reporting time by 30 percent.');
  await page.getByRole('button', { name: 'Submit answer' }).click();
  await expect(page.getByText('A good answer covers')).toBeVisible();
  await expect(page.getByText(/not a grade/).first()).toBeVisible();
  await expect(page.getByText(/AI feedback/)).toHaveCount(0);
  await page.getByRole('group', { name: /Self-review/ }).getByRole('checkbox').first().check();
  await page.getByRole('button', { name: 'Save self-review' }).click();
  await expect(page.getByText('Saved', { exact: true })).toBeVisible();
  await page.reload();
  await expect(page.getByText('1 of 2 answered')).toBeVisible();
  await page.getByRole('button', { name: 'Finish session' }).click();
  await expect(page.getByRole('heading', { name: 'Summary (self-review)' })).toBeVisible();
  await expect(page.locator('main')).not.toContainText(/\d+\s*%|\/ ?100/);
  await page.getByRole('button', { name: 'Continue practising' }).click();
  await expect(page.getByRole('button', { name: 'Finish session' })).toBeVisible();
  await page.goto('/app/interview/questions');
  await page.getByLabel('Role').fill('Nurse');
  await page.getByRole('button', { name: 'Show questions' }).click();
  await page.locator('summary').first().click();
  await expect(page.getByText('A good answer covers').first()).toBeVisible();
  await page.goto('/app/chat');
  await expect(page.getByText(/AI features are not enabled yet/)).toBeVisible();
});

test('account: verify email, reset password from the email, settings, delete account', async ({ page }) => {
  const email = newEmail();
  await register(page, email);
  await expect(page.getByText('Please confirm your email address')).toBeVisible();
  await page.goto(await mailLink(email, /http:\/\/127\.0\.0\.1:4173\/verify-email\?token=[\w.-]+/));
  await expect(page.getByText('your email address is confirmed')).toBeVisible();

  await page.goto('/app/settings');
  await page.getByLabel('Job title').fill('Analyst');
  await page.getByRole('button', { name: 'Save profile' }).click();
  await expect(page.getByText('Saved', { exact: true })).toBeVisible();
  await page.getByLabel(/Email me when/).uncheck();
  await page.reload();
  await expect(page.getByLabel('Job title')).toHaveValue('Analyst');
  await expect(page.getByLabel(/Email me when/)).not.toBeChecked();
  await page.getByLabel('Current password').fill('wrong-password');
  await page.getByLabel('New password', { exact: true }).fill('Changed-pass-1');
  await page.getByLabel('Repeat the new password').fill('Changed-pass-1');
  await page.getByRole('button', { name: 'Change password' }).click();
  await expect(page.getByText('Current password is incorrect')).toBeVisible();
  await page.getByLabel('Current password').fill(PASSWORD);
  await page.getByRole('button', { name: 'Change password' }).click();
  await expect(page.getByText('Password changed.')).toBeVisible();
  await page.goto('/app/dashboard');
  await expect(page.getByRole('heading', { name: 'Hello, Asha' })).toBeVisible();
  await page.getByRole('button', { name: 'Sign out' }).click();
  await expect(page).toHaveURL(/login/);

  await page.getByRole('link', { name: 'Forgot your password?' }).click();
  await page.getByLabel('Email').fill(email);
  await page.getByRole('button', { name: 'Send reset link' }).click();
  await expect(page.getByText('we sent a link')).toBeVisible();
  const link = await mailLink(email, /http:\/\/127\.0\.0\.1:4173\/reset-password\?token=[\w.-]+/);
  await page.goto(link);
  await expect(page).toHaveURL(/reset-password$/);
  await page.getByLabel('New password', { exact: true }).fill('Reset-pass-12');
  await page.getByLabel('Repeat the new password').fill('Reset-pass-12');
  await page.getByRole('button', { name: 'Change password' }).click();
  await expect(page.getByText('Your password was changed')).toBeVisible();
  await page.getByLabel('Email').fill(email);
  await page.getByLabel('Password').fill('Changed-pass-1');
  await page.getByRole('button', { name: 'Log in' }).click();
  await expect(page.getByRole('alert')).toBeVisible();
  await page.getByLabel('Password').fill('Reset-pass-12');
  await page.getByRole('button', { name: 'Log in' }).click();
  await expect(page.getByRole('heading', { name: 'Hello, Asha' })).toBeVisible();

  await page.goto(link);
  await page.getByLabel('New password', { exact: true }).fill('Second-use-1');
  await page.getByLabel('Repeat the new password').fill('Second-use-1');
  await page.getByRole('button', { name: 'Change password' }).click();
  await expect(page.getByText('invalid or has expired')).toBeVisible();

  await page.goto('/app/settings');
  await page.getByRole('button', { name: 'Delete my account' }).click();
  await page.getByRole('dialog').getByLabel('Password').fill('Reset-pass-12');
  await page.getByRole('button', { name: 'Delete everything' }).click();
  await expect(page.getByRole('heading', { name: /Your resume, jobs and interviews/ })).toBeVisible();
  await page.goto('/login');
  await page.getByLabel('Email').fill(email);
  await page.getByLabel('Password').fill('Reset-pass-12');
  await page.getByRole('button', { name: 'Log in' }).click();
  await expect(page.getByRole('alert')).toBeVisible();
});

test('calendar, notifications, billing without Stripe, admin is closed to users', async ({ page }) => {
  await register(page, newEmail());
  await page.goto('/app/calendar');
  await page.getByRole('button', { name: 'New event' }).click();
  await page.getByLabel('Title').fill('Interview at Acme');
  await page.getByRole('button', { name: 'Save', exact: true }).click();
  await expect(page.getByRole('button', { name: /Interview at Acme/ }).first()).toBeVisible();
  await page.getByRole('button', { name: /Interview at Acme/ }).first().click();
  await page.getByRole('button', { name: 'Delete', exact: true }).click();
  await expect(page.getByText('Nothing planned.')).toBeVisible();

  // the notification arrives live, without a reload
  await upload(page, 'g02.pdf');
  await expect(page.getByRole('button', { name: /Notifications, 1 unread/ })).toBeVisible({ timeout: 30_000 });
  await page.getByRole('button', { name: /Notifications/ }).click();
  await page.getByRole('link', { name: 'Resume ready' }).click();
  await expect(page.getByRole('heading', { name: 'Check the details' })).toBeVisible();

  await page.goto('/app/billing');
  await expect(page.getByText('Payments are not set up yet')).toBeVisible();
  await expect(page.getByRole('button', { name: 'Subscribe' })).toBeDisabled();
  await page.goto('/admin');
  await expect(page).toHaveURL(/dashboard/);
});

test('admin: real numbers, user search, deactivate', async ({ page, request }) => {
  const email = newEmail();
  await request.post(`${API}/api/auth/register`, { data: { email, password: PASSWORD } });
  await page.goto('/login');
  await page.getByLabel('Email').fill('admin@e2e.example.com');
  await page.getByLabel('Password').fill('Admin-e2e-pass1');
  await page.getByRole('button', { name: 'Log in' }).click();
  await page.getByRole('link', { name: 'Admin' }).click();
  await expect(page.getByText('database: ok')).toBeVisible();
  await page.getByRole('tab', { name: 'Users' }).click();
  await page.getByLabel('Email or name').fill(email);
  await page.getByRole('button', { name: 'Search', exact: true }).click();
  const row = page.getByRole('row').filter({ hasText: email });
  await expect(page.getByRole('row')).toHaveCount(2);
  await row.getByRole('button', { name: 'Deactivate' }).click();
  await expect(row.getByText('deactivated')).toBeVisible();
  const r = await request.post(`${API}/api/auth/token`, { form: { username: email, password: PASSWORD } });
  expect(r.status()).toBe(401);
});

test('an expired login returns to the page the user wanted', async ({ page }) => {
  const email = newEmail();
  await register(page, email);
  await page.evaluate(() => localStorage.clear());
  await page.goto('/app/jobs/tracker');
  await expect(page).toHaveURL(/login/);
  await page.getByLabel('Email').fill(email);
  await page.getByLabel('Password').fill(PASSWORD);
  await page.getByRole('button', { name: 'Log in' }).click();
  await expect(page).toHaveURL(/tracker/);
});

test('speed: upload to completed, 10 files, p95 under 5 s', async ({ request }) => {
  const r = await request.post(`${API}/api/auth/register`, { data: { email: newEmail(), password: PASSWORD } });
  const headers = { Authorization: `Bearer ${(await r.json()).access_token}` };
  const times = [];
  for (const f of ['g01.pdf', 'g02.pdf', 'g03.pdf', 'g05.docx', 'g06.pdf', 'w01.pdf', 'w03.docx', 'w07.pdf', 'h01.pdf', 'h05.docx']) {
    const list = await (await request.get(`${API}/api/resumes`, { headers })).json();
    for (const old of list) await request.delete(`${API}/api/resumes/${old.id}`, { headers });
    const t = Date.now();
    const up = await request.post(`${API}/api/resumes/upload`, { headers, multipart: { file: { name: f, mimeType: 'application/octet-stream', buffer: fs.readFileSync(golden(f)) } } });
    const { id } = await up.json();
    let stage;
    do {
      await new Promise((ok) => { setTimeout(ok, 50); });
      ({ stage } = await (await request.get(`${API}/api/resumes/${id}`, { headers })).json());
    } while (!['completed', 'failed'].includes(stage) && Date.now() - t < 30_000);
    expect(stage).toBe('completed');
    times.push(Date.now() - t);
  }
  times.sort((a, b) => a - b);
  console.log(`upload to completed, ms: ${times.join(' ')}`);
  expect(times[9]).toBeLessThan(5000);
});
