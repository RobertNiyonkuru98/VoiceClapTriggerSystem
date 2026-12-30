// Starts the real stack on 127.0.0.1: backend, headless node, both web apps.
// See docs/TESTING.md. Needs a local PostgreSQL database (E2E_DATABASE_URL).
import { mkdirSync, rmSync } from 'node:fs'
import { defineConfig } from '@playwright/test'
import { API, APP, DEVICE_WS_PORT, DEVICE, TOKEN } from './stack.js'

const db = process.env.E2E_DATABASE_URL || 'postgresql+asyncpg://mteas:mteas@127.0.0.1:5432/mteas_e2e'
if (!['127.0.0.1', 'localhost'].includes(new URL(db).hostname)) {
  throw new Error('E2E_DATABASE_URL must point at this machine')
}
const python = `"${process.env.E2E_PYTHON || 'python'}"`
const port = (url) => new URL(url).port

// workers re-read this file: only the main process clears the node's state
if (!process.env.TEST_WORKER_INDEX) rmSync('.run', { recursive: true, force: true })
mkdirSync('.run', { recursive: true })

const server = (extra) => ({ timeout: 180_000, reuseExistingServer: false, stdout: 'pipe', stderr: 'pipe', ...extra })
const web = (dir, url) =>
  server({
    command: `npx vite build --outDir ../e2e/.run/${dir} --emptyOutDir && npx vite preview --outDir ../e2e/.run/${dir} --host 127.0.0.1 --port ${port(url)} --strictPort`,
    cwd: `../${dir}`,
    url,
  })

export default defineConfig({
  testDir: 'tests',
  workers: 1, // one household, one node
  timeout: 90_000,
  expect: { timeout: 20_000 },
  forbidOnly: !!process.env.CI,
  reporter: [['list'], ['html', { open: 'never' }]],
  use: {
    screenshot: 'only-on-failure',
    trace: 'retain-on-failure',
    launchOptions: { args: ['--autoplay-policy=no-user-gesture-required'] },
  },
  webServer: [
    server({
      command: `${python} -m uvicorn backend.main:app --host 127.0.0.1 --port ${port(API)}`,
      cwd: '..',
      url: `${API}/`,
      env: {
        ENV: 'development',
        DATABASE_URL: db,
        PYTHON_DOTENV_DISABLED: '1',
        PYTHONUNBUFFERED: '1',
        MTEAS_CORS_ORIGINS: APP,
        MTEAS_APP_URL: APP, // where the links in the simulated messages point
        MTEAS_ESCALATE_SECONDS: '3600',
        MTEAS_RL_LOGIN: '0',
        MTEAS_RL_DISPATCH: '0',
        MTEAS_RL_LISTEN: '0',
      },
    }),
    server({
      command:
        `${python} e2e/fake_node.py --simulate --no-gpio --no-voice --countdown 5 --entry-delay 10 --watch-state e2e/.run/watch.json` +
        ` --ui-port ${DEVICE_WS_PORT} --backend-url ${API} --device-token ${TOKEN}` +
        ' --contacts-file e2e/.run/contacts.json --config e2e/.run/config.json --spool e2e/.run/spool.jsonl --log-file e2e/.run/events.log',
      cwd: '..',
      port: DEVICE_WS_PORT,
      env: { PYTHON_DOTENV_DISABLED: '1', PYTHONUNBUFFERED: '1' },
    }),
    { ...web('frontend', APP), env: { VITE_API_URL: API, VITE_WS_URL: API.replace('http', 'ws') } },
    web('device', DEVICE),
  ],
})
