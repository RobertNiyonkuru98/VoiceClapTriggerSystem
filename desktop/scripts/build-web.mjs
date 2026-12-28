// Builds ../frontend for the desktop app. The web app's source is not touched:
// this script only changes the copy it writes to desktop/web.
//
//   VITE_API_URL  backend (default: the public Render backend)
//   VITE_WS_URL   WebSocket base (default: derived from VITE_API_URL)
//
// It also writes src-tauri/tauri.build.conf.json, whose CSP names exactly those hosts.
import { execSync } from 'node:child_process';
import { cpSync, mkdirSync, readFileSync, readdirSync, writeFileSync } from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const desktop = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const web = path.join(desktop, 'web');

const parse = (name, value, protocols) => {
  const url = new URL(value);
  if (!protocols.includes(url.protocol)) throw new Error(`${name} must start with ${protocols.join(' or ')}`);
  if (url.username || url.password || url.search || url.hash) throw new Error(`${name} must be a plain address`);
  return url;
};
const api = parse('VITE_API_URL', process.env.VITE_API_URL || 'https://mteas-backend.onrender.com', ['https:', 'http:']);
const ws = parse('VITE_WS_URL', process.env.VITE_WS_URL || api.href.replace(/^http/, 'ws'), ['wss:', 'ws:']);
const trim = (url) => url.href.replace(/\/+$/, '');

execSync(`npm run build -- --outDir "${web}" --emptyOutDir`, {
  cwd: path.join(desktop, '..', 'frontend'),
  stdio: 'inherit',
  env: { ...process.env, VITE_API_URL: trim(api), VITE_WS_URL: trim(ws) },
});

// BaseMap.jsx loads Leaflet from unpkg.com at run time. The desktop app runs no remote
// scripts, so the same versions are packed inside it and the addresses point there.
const vendor = path.join(web, 'vendor');
const modules = path.join(desktop, 'node_modules');
mkdirSync(vendor, { recursive: true });
for (const file of ['leaflet.js', 'leaflet.css', 'images']) {
  cpSync(path.join(modules, 'leaflet', 'dist', file), path.join(vendor, file), { recursive: true });
}
cpSync(path.join(modules, 'leaflet.heat', 'dist', 'leaflet-heat.js'), path.join(vendor, 'leaflet-heat.js'));

const swaps = {
  'https://unpkg.com/leaflet@1.9.4/dist/': '/vendor/',
  'https://unpkg.com/leaflet.heat@0.2.0/dist/': '/vendor/',
};
const found = new Set();
for (const name of readdirSync(path.join(web, 'assets')).filter((f) => f.endsWith('.js'))) {
  const file = path.join(web, 'assets', name);
  let code = readFileSync(file, 'utf8');
  for (const [from, to] of Object.entries(swaps)) {
    if (!code.includes(from)) continue;
    found.add(from);
    code = code.replaceAll(from, to);
  }
  if (code.includes('unpkg.com/leaflet')) throw new Error(`${name} still loads a script from unpkg.com`);
  writeFileSync(file, code);
}
if (found.size !== Object.keys(swaps).length) {
  throw new Error('The Leaflet addresses in BaseMap.jsx changed; update desktop/scripts/build-web.mjs');
}

const csp = [
  "default-src 'self'",
  "script-src 'self'",
  "style-src 'self' 'unsafe-inline'",
  "img-src 'self' data: blob: https://server.arcgisonline.com https://*.tile.openstreetmap.org",
  "media-src 'self' data:", // the alarm tone is a data: URI
  "font-src 'self' data:",
  `connect-src 'self' ipc: http://ipc.localhost ${api.origin} ${ws.origin}`,
  "object-src 'none'",
  "base-uri 'self'",
  "form-action 'self'",
  "frame-ancestors 'none'",
].join('; ');

writeFileSync(
  path.join(desktop, 'src-tauri', 'tauri.build.conf.json'),
  `${JSON.stringify({ app: { security: { csp } } }, null, 2)}\n`,
);
console.log(`Backend ${trim(api)}, live feed ${trim(ws)}\nCSP: ${csp}`);
