const { chromium, devices } = require('playwright');
(async () => {
  const [url, out] = [process.argv[2], process.argv[3]];
  const browser = await chromium.launch();
  const phone = devices['iPhone 15'] || devices['iPhone 14'] || devices['iPhone 13'];
  const ctx = await browser.newContext({ ...phone });
  const page = await ctx.newPage();
  const errors = [];
  page.on('pageerror', e => errors.push(String(e)));
  page.on('console', m => { if (m.type() === 'error') errors.push(m.text()); });
  await page.goto(url);
  await page.waitForFunction(() => document.getElementById('screen').naturalWidth > 0, null, { timeout: 8000 });
  await page.waitForTimeout(1500);
  await page.screenshot({ path: out + '/phone-1-start.png' });
  // tap in the middle of the picture
  const box = await page.locator('#screen').boundingBox();
  await page.touchscreen.tap(box.x + box.width * 0.25, box.y + box.height * 0.5);
  await page.waitForTimeout(300);
  // drag up to scroll
  await page.mouse.move(box.x + 100, box.y + box.height * 0.8);
  await page.mouse.down(); await page.mouse.move(box.x + 100, box.y + box.height * 0.2, { steps: 8 }); await page.mouse.up();
  await page.waitForTimeout(300);
  await page.click('button[data-keys="enter"]');
  // pinch with two fingers to zoom in, then tap: the click must land under the finger
  const cdp = await ctx.newCDPSession(page);
  const cx = box.x + box.width / 2, cy = box.y + box.height / 2;
  const touches = (d) => [{ x: cx - d, y: cy, id: 1 }, { x: cx + d, y: cy, id: 2 }];
  await cdp.send('Input.dispatchTouchEvent', { type: 'touchStart', touchPoints: touches(30) });
  for (let d = 40; d <= 120; d += 10) {
    await cdp.send('Input.dispatchTouchEvent', { type: 'touchMove', touchPoints: touches(d) });
  }
  await cdp.send('Input.dispatchTouchEvent', { type: 'touchEnd', touchPoints: [] });
  await page.waitForSelector('#zoom:not(.hidden)', { timeout: 3000 });
  const zoomText = await page.textContent('#zoom');
  await page.waitForTimeout(600);
  await page.screenshot({ path: out + '/phone-1b-zoomed.png' });
  const tapAt = { x: box.x + box.width * 0.3, y: box.y + box.height * 0.4 };
  const zoomedTap = await page.evaluate(({ x, y }) => {
    const r = document.getElementById('screen').getBoundingClientRect();
    return { x: (x - r.left) / r.width, y: (y - r.top) / r.height };
  }, tapAt);
  await page.touchscreen.tap(tapAt.x, tapAt.y);
  await page.waitForTimeout(300);
  await page.click('#zoom');
  await page.waitForTimeout(200);
  const zoomGone = await page.$eval('#zoom', (e) => e.classList.contains('hidden'));
  // shortcut keys and the computer's clipboard
  await page.click('button[data-keys="mod+c"]');
  await page.click('#clipBtn');
  await page.waitForSelector('#clipSheet:not(.hidden)', { timeout: 3000 });
  const clip = await page.inputValue('#clipText');
  await page.screenshot({ path: out + '/phone-1c-clipboard.png' });
  await page.click('#clipClose');
  // trackpad: dragging moves the mouse from where it was; a tap clicks there
  await page.click('#padBtn');
  const b2 = await page.locator('#screen').boundingBox();
  await page.mouse.move(b2.x + b2.width * 0.5, b2.y + b2.height * 0.5);
  await page.mouse.down();
  await page.mouse.move(b2.x + b2.width * 0.6, b2.y + b2.height * 0.5, { steps: 6 });
  await page.mouse.up();
  await page.waitForTimeout(500);
  await page.touchscreen.tap(b2.x + 20, b2.y + 20);
  await page.waitForTimeout(300);
  await page.click('#padBtn');
  await page.fill('#ask', 'close calculator');
  await page.click('#send');
  await page.waitForSelector('.allow', { timeout: 5000 });
  await page.screenshot({ path: out + '/phone-2-asking.png' });
  await page.click('.allow');
  await page.waitForSelector('.bubble:not(.you)', { timeout: 5000 });
  await page.waitForTimeout(400);
  await page.screenshot({ path: out + '/phone-3-reply.png' });
  await page.click('#bigBtn'); await page.waitForTimeout(500);
  await page.screenshot({ path: out + '/phone-4-big.png' });
  // a phone without the key
  const stranger = await (await browser.newContext({ ...phone })).newPage();
  await stranger.goto(url.split('?')[0]);
  await stranger.waitForTimeout(800);
  await stranger.screenshot({ path: out + '/phone-5-unpaired.png' });
  console.log(JSON.stringify({ errors, zoomText, zoomedTap, zoomGone, clip }));
  await browser.close();
})();
