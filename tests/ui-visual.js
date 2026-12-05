// Visual and responsive QA against the running app. Optional screenshots go to a temp prefix.
const { chromium } = require('playwright-core');

async function run() {
  const browser = await chromium.launch({
    headless: true,
    executablePath: process.env.CHROME_PATH || 'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe',
  });
  const base = process.env.APP_URL || 'http://localhost:8000';
  const prefix = process.env.UI_SCREENSHOT_PREFIX;
  const errors = [];
  const save = async (page, name) => {
    if (prefix) await page.screenshot({ path: `${prefix}-${name}.png`, fullPage: true });
  };
  try {
    const desktop = await browser.newPage({ viewport: { width: 1920, height: 900 } });
    desktop.on('pageerror', (error) => errors.push(error.message));
    await desktop.goto(base, { waitUntil: 'networkidle' });
    await save(desktop, 'login');
    await desktop.locator('[data-user="engineer1"]').click();
    await desktop.locator('#workspace:not(.hidden)').waitFor();
    await desktop.locator('#reference-content .reference-row').first().waitFor();
    if (!(await desktop.locator('.reference-panel').isVisible())) throw new Error('Desktop source rail is hidden');
    if ((await desktop.locator('#reference-content').textContent()).includes('Package 2 Site Meeting Minutes')) throw new Error('Reference rail included a restricted document');
    await desktop.locator('#as-on').fill('2025-02-01');
    if ((await desktop.locator('#reference-content').textContent()).includes('Circular 07')) throw new Error('Reference rail ignored the as-on date');
    await desktop.locator('#as-on').fill('');
    await save(desktop, 'chat');
    await desktop.locator('[data-view="library"]').click();
    await desktop.locator('#docs-list .doc-row').first().waitFor();
    await save(desktop, 'library');
    const total = await desktop.locator('#docs-list .doc-row').count();
    if (total < 10) throw new Error(`Expected engineer library, found ${total} documents`);
    await desktop.locator('#doc-search').fill('Circular 07');
    if (await desktop.locator('#docs-list .doc-row').count() !== 1) throw new Error('Search did not narrow the list');
    await desktop.locator('#doc-category').selectOption('circular');
    if (await desktop.locator('#docs-list .doc-row').count() !== 1) throw new Error('Category filter did not apply');
    await desktop.locator('#doc-search').fill('');
    await desktop.locator('#doc-sort').selectOption('title-asc');
    const titles = await desktop.locator('#docs-list .name-cell').allTextContents();
    if (titles.join('|') !== [...titles].sort((a, b) => a.localeCompare(b)).join('|')) throw new Error('Name sorting did not apply');
    await desktop.locator('#logout').click();
    await desktop.locator('#login:not(.hidden)').waitFor();
    await desktop.locator('[data-user="admin"]').click();
    await desktop.locator('[data-view="upload"]').click();
    await desktop.locator('#upload-list .doc-row').first().waitFor();
    await save(desktop, 'upload');
    await desktop.locator('#document-type').selectOption('circular');
    if (!(await desktop.locator('#amends-id').isVisible())) throw new Error('Circular amendment fields not visible');
    await desktop.locator('[data-view="feedback"]').click();
    await save(desktop, 'feedback');

    const mobile = await browser.newPage({ viewport: { width: 390, height: 844 } });
    mobile.on('pageerror', (error) => errors.push(error.message));
    await mobile.goto(base, { waitUntil: 'networkidle' });
    await mobile.locator('[data-user="engineer1"]').click();
    await mobile.locator('#workspace:not(.hidden)').waitFor();
    if (await mobile.locator('.reference-panel').isVisible()) throw new Error('Source rail should not occupy mobile width');
    await save(mobile, 'mobile-chat');
    await mobile.locator('[data-view="library"]').click();
    await mobile.locator('#docs-list .doc-row').first().waitFor();
    await save(mobile, 'mobile-library');
    for (const page of [desktop, mobile]) {
      const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
      if (overflow > 1) throw new Error(`Horizontal page overflow: ${overflow}px`);
    }
    if (errors.length) throw new Error(`Browser errors: ${errors.join('; ')}`);
    console.log('Visual QA passed: login, chat, library controls, upload, feedback, mobile layout, no page overflow');
  } finally {
    await browser.close();
  }
}
run().catch((error) => { console.error(error); process.exitCode = 1; });
