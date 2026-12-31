// Run against a disposable configured server with an idle, registered Captain.
const assert = require('node:assert/strict');
const handleDialogs = require('./browser.cjs').ownerPrompt();
const { chromium } = require(process.env.PLAYWRIGHT_MODULE || 'playwright');

async function main() {
  const { TEST_URL, TEST_PROMPT, TEST_WORKER, CHROMIUM_PATH } = process.env;
  assert.ok(TEST_URL && TEST_PROMPT && /^\d+$/.test(TEST_WORKER || ''), 'Set TEST_URL, TEST_PROMPT and TEST_WORKER');
  const browser = await chromium.launch({executablePath: CHROMIUM_PATH || undefined, headless: true});
  try {
    const page = await browser.newPage();
    handleDialogs(page);
    await page.goto(new URL('/#/world', TEST_URL).href);
    await page.click('#openDialogue');
    await page.waitForFunction(() => document.querySelector('#conversationPicker').value && !document.querySelector('#send').disabled);
    const workspace = await page.inputValue('#workspace');
    const repo = await page.inputValue('#repository');
    const captain = await page.inputValue('#conversationPicker');
    const url = new URL('/api/missions', TEST_URL);
    url.searchParams.set('workspace', workspace);
    async function missions() {
      const response = await page.request.get(url.href, {headers: {'X-OPW-Client': '1'}});
      assert.ok(response.ok());
      return response.json();
    }
    const existing = new Set((await missions()).map(item => item.id));
    await page.fill('#prompt', TEST_PROMPT);
    const sent = page.waitForResponse(r => r.url().endsWith('/api/session') && r.request().postDataJSON()?.action === 'send');
    await page.click('#send');
    assert.ok((await sent).ok(), 'Captain rejected the owner request');
    const deadline = Date.now() + 180000;
    while (Date.now() < deadline) {
      const rows = await missions();
      const parent = rows.find(m => !existing.has(m.id) && m.kind === 'request' && m.repo === repo && m.address === captain);
      if (parent && ['completed','failed','canceled'].includes(parent.status)) {
        assert.equal(parent.status, 'completed', parent.note);
        const worker = rows.find(m => m.parent === parent.id && m.worker === Number(TEST_WORKER));
        assert.ok(worker && worker.address !== captain && worker.address);
        assert.equal(worker.status, 'completed', worker.note);
        assert.ok(worker.note && parent.note);
        assert.ok(worker.events.some(e => e.status === 'review'));
        await page.evaluate(() => { location.hash = '/missions'; });
        await page.waitForSelector('#missionList .mission-card');
        assert.ok((await page.locator('#missionList').innerText()).includes(worker.title));
        console.log('Verified Captain report, registered worker, review history and Mission Board.');
        return;
      }
      await page.waitForTimeout(1000);
    }
    throw Error('Timed out waiting for the Captain report. Inspect pending approvals and Missions.');
  } finally {
    await browser.close();
  }
}

main().catch(error => { console.error(error); process.exitCode = 1; });
