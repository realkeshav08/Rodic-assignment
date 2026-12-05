// Optional browser smoke test. npm install; npm run test:ui (Chrome required).
const { chromium } = require('playwright-core');

async function main() {
  const browser = await chromium.launch({
    headless: true,
    executablePath: process.env.CHROME_PATH || 'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe',
  });
  try {
    const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
    const errors = [];
    page.on('pageerror', error => errors.push(error.message));
    await page.goto(process.env.APP_URL || 'http://localhost:8000', { waitUntil: 'networkidle' });
    await page.locator('[data-user="engineer1"]').click();
    await page.locator('#workspace:not(.hidden)').waitFor();
    await page.locator('#question').fill('What does clause 4.12.3 say about density testing frequency?');
    await page.locator('#ask-form button[type="submit"]').click();
    const citation = page.locator('.message.assistant .inline-citation').first();
    await citation.waitFor({ timeout: 90000 });
    if (!(await page.locator('#reference-title').textContent()).includes('Sources in this answer')) throw new Error('Reference rail did not update to retrieved evidence');
    if (!(await page.locator('#reference-content .reference-row').count())) throw new Error('Reference rail has no clickable sources');
    await citation.click();
    await page.locator('#viewer:not(.hidden) #page-image').waitFor();
    if (!(await page.locator('#highlights .highlight').count())) throw new Error('Cited passage had no page highlights');
    if (!(await page.locator('#workspace').evaluate((element) => element.inert))) throw new Error('Background remains keyboard-accessible while viewer is open');
    await page.keyboard.press('Shift+Tab');
    if (!(await page.locator('#original-pdf').evaluate((element) => element === document.activeElement))) throw new Error('Dialog focus did not wrap');
    await page.keyboard.press('Escape');
    if (await page.locator('#workspace').evaluate((element) => element.inert)) throw new Error('Background remains inert after closing viewer');
    await page.locator('.message.assistant .rating-button').last().click();
    await page.locator('.message.assistant .feedback-entry textarea').waitFor();
    await page.locator('.message.assistant .feedback-entry button[type="button"]').click();
    if (process.env.UI_SMOKE_SCREENSHOT) await page.screenshot({path: process.env.UI_SMOKE_SCREENSHOT, fullPage:true});
    await page.locator('[data-view="library"]').click();
    await page.locator('#docs-list .doc-row').first().waitFor();
    if (errors.length) throw new Error('Browser errors: ' + errors.join('; '));
    console.log('UI smoke passed: login, streaming answer, inline citation, page highlight, document library');
  } finally {
    await browser.close();
  }
}
main().catch(error => { console.error(error); process.exitCode=1; });
