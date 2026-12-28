// Starts the INSTALLED app and drives it over WebView2's debugging port (CI only).
// Screens, routing, alarm, map and permissions are real; the backend's answers are
// faked, so this proves nothing about a real login.
import assert from 'node:assert/strict';
import { execSync, spawn } from 'node:child_process';
import { mkdirSync } from 'node:fs';
import path from 'node:path';
import { chromium } from 'playwright-core';

const APP = 'http://tauri.localhost';
const API = (process.env.VITE_API_URL || 'https://mteas-backend.onrender.com').replace(/\/+$/, '');
const WS = (process.env.VITE_WS_URL || API.replace(/^http/, 'ws')).replace(/\/+$/, '');
const out = path.resolve('smoke-out');
mkdirSync(out, { recursive: true });

const app = spawn(path.join(process.env.LOCALAPPDATA, 'MTEAS', 'MTEAS.exe'), [], {
  env: { ...process.env, WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS: '--remote-debugging-port=9222' },
  stdio: 'inherit',
});

async function connect() {
  for (let i = 0; i < 60; i += 1) {
    try {
      const browser = await chromium.connectOverCDP('http://127.0.0.1:9222');
      const page = browser.contexts()[0].pages()[0];
      if (page) return page;
      await browser.close();
    } catch { /* not listening yet */ }
    await new Promise((r) => setTimeout(r, 1000));
  }
  // Say why: did the app exit, and what was WebView2 started with?
  console.error(`app exit code: ${app.exitCode}`);
  console.error(execSync('powershell -NoProfile -Command "Get-CimInstance Win32_Process | Where-Object Name -match \'MTEAS|msedgewebview2\' | ForEach-Object CommandLine"').toString());
  throw new Error('the app never opened its debugging port');
}

const step = (text) => console.log(`ok - ${text}`);
let page;
try {
  page = await connect();
  page.setDefaultTimeout(30000);
  await page.getByRole('heading', { name: 'Responder / Admin Login' }).waitFor();
  assert.equal(await page.evaluate(() => location.origin), APP);
  step(`the installed app opens on the login page at ${APP}`);

  // Before anything is faked: the CSP must let the live feed reach the backend.
  const socket = await page.evaluate((url) => new Promise((resolve) => {
    const blocked = [];
    document.addEventListener('securitypolicyviolation', (e) => blocked.push(e.blockedURI));
    const ws = new WebSocket(url);
    const done = (state) => setTimeout(() => resolve({ state, blocked }), 200);
    ws.onopen = () => { done('open'); ws.close(); };
    ws.onerror = () => done('error');
    setTimeout(() => done('timeout'), 60000);
  }), `${WS}/ws/responder`);
  assert.deepEqual(socket.blocked, []);
  step(`the CSP allows the WebSocket to ${WS} (${socket.state})`);

  const problems = [];
  page.on('pageerror', (e) => problems.push(`page error: ${e.message}`));
  page.on('console', (m) => { if (/CSPVIOLATION|Content Security Policy/.test(m.text())) problems.push(m.text()); });
  await page.addInitScript(() => {
    document.addEventListener('securitypolicyviolation', (e) => console.error(`CSPVIOLATION ${e.violatedDirective} ${e.blockedURI}`));
    window.__plays = [];
    const play = HTMLMediaElement.prototype.play;
    HTMLMediaElement.prototype.play = function patched() {
      const promise = play.call(this);
      promise.then(() => window.__plays.push('playing'), (e) => window.__plays.push(String(e)));
      return promise;
    };
  });

  const user = { username: 'smoke', role: 'health_responder' };
  const now = new Date().toISOString();
  const alert = {
    id: 1, category: 'health', outcome: 'activated', keyword: 'help', clap_count: 3,
    created_at: now, timestamp: now,
    location: { lat: -1.9441, lng: 30.0619, address: 'Test address', owner_name: 'Test home', phone: '000' },
  };
  await page.route(`${API}/**`, (route) => {
    const { pathname } = new URL(route.request().url());
    const body = pathname.endsWith('/api/auth/login') ? { ...user, access_token: 'smoke-token' }
      : pathname.endsWith('/api/auth/me') ? user
        : pathname.endsWith('/api/events') ? [alert] : [];
    return route.fulfill({
      json: body,
      headers: {
        'access-control-allow-origin': APP,
        'access-control-allow-credentials': 'true',
        'access-control-allow-headers': 'authorization,content-type',
      },
    });
  });
  await page.routeWebSocket(`${WS}/ws/responder`, (ws) => {
    ws.onMessage(() => ws.send(JSON.stringify({ type: 'auth_ok', role: user.role })));
  });

  await page.reload();
  await page.getByLabel('Username').fill('smoke');
  await page.getByLabel('Password').fill('not-a-real-password');
  await page.getByRole('button', { name: 'Sign In' }).click();
  await page.waitForURL(`${APP}/responder`);
  step('login leads to the responder console');

  // A reload forgets the click above, so the alarm has to start with no user gesture.
  await page.reload();
  await page.waitForFunction(() => window.__plays?.length > 0, null, { polling: 500 });
  assert.equal((await page.evaluate(() => window.__plays))[0], 'playing');
  assert.equal(new URL(page.url()).pathname, '/responder');
  step('the session survives a reload and the alarm plays without a click');

  assert.equal(await page.evaluate(() => Notification.permission), 'granted');
  await page.locator('.leaflet-tile-loaded').first().waitFor();
  assert.equal(await page.evaluate(() => typeof window.L.heatLayer), 'function');
  await page.screenshot({ path: path.join(out, 'responder.png') });
  step('the packed Leaflet draws the map with real tiles');

  await page.goto(`${APP}/signup/household`);
  await page.getByRole('heading', { name: 'Register Household Device' }).waitFor();
  await page.locator('.leaflet-tile-loaded').first().waitFor();
  await page.screenshot({ path: path.join(out, 'household.png') });
  step('a deep link loads the app, and the OpenStreetMap tiles load');
  assert.deepEqual(problems, []);
  step('no page errors and nothing blocked by the CSP');

  const invoke = (cmd, args) => page.evaluate(
    ([c, a]) => window.__TAURI_INTERNALS__.invoke(c, a).then(() => 'allowed', (e) => `refused: ${e}`),
    [cmd, args],
  );
  assert.equal(await invoke('plugin:notification|notify', { options: { title: 'MTEAS smoke test' } }), 'allowed');
  assert.match(await invoke('plugin:opener|open_url', { url: 'https://example.com/' }), /^refused/);
  assert.match(await invoke('plugin:window|set_title', { value: 'x' }), /^refused/);
  step('the page may notify; other links and window commands are refused');

  assert.equal(await page.evaluate(() => fetch('https://example.com/').then(() => 'reached', () => 'blocked')), 'blocked');
  step('the CSP blocks other hosts');
} catch (error) {
  await page?.screenshot({ path: path.join(out, 'failure.png') }).catch(() => {});
  console.error(error);
  process.exitCode = 1;
} finally {
  app.kill();
  process.exit();
}
