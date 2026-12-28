// WCAG contrast check for design/tokens.css. No dependencies. Exit 1 on any failure.
import { readFileSync } from 'node:fs'

const css = readFileSync(new URL('../design/tokens.css', import.meta.url), 'utf8').replace(/\/\*[\s\S]*?\*\//g, '')

function block(selector) {
  const start = css.indexOf(selector + ' {')
  if (start < 0) throw new Error(`missing block ${selector}`)
  const body = css.slice(css.indexOf('{', start) + 1, css.indexOf('}', start))
  return Object.fromEntries([...body.matchAll(/(--[\w-]+)\s*:\s*([^;]+);/g)].map((m) => [m[1], m[2].trim()]))
}

function resolve(vars, name) {
  let v = vars[`--mt-${name}`]
  while (v?.startsWith('var(')) v = vars[v.slice(4, -1).trim()]
  if (!/^#[0-9a-f]{6}$/i.test(v ?? '')) throw new Error(`--mt-${name} is not a 6-digit hex colour: ${v}`)
  return v
}

const lum = (hex) => {
  const [r, g, b] = [1, 3, 5].map((i) => {
    const c = parseInt(hex.slice(i, i + 2), 16) / 255
    return c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4
  })
  return 0.2126 * r + 0.7152 * g + 0.0722 * b
}
const ratio = (a, b) => {
  const [hi, lo] = [lum(a), lum(b)].sort((x, y) => y - x)
  return (hi + 0.05) / (lo + 0.05)
}

// [foreground, background, minimum]. 4.5 = text, 3 = key shapes and outlines.
const PAIRS = [
  ['text', 'bg', 4.5], ['text', 'fill', 4.5], ['text-muted', 'bg', 4.5], ['text-muted', 'fill', 4.5],
  ['text', 'page', 4.5], ['text-muted', 'page', 4.5], ['outline', 'page', 3], ['focus', 'page', 3],
  ['on-ready', 'ready-bg', 4.5], ['on-action', 'action-bg', 4.5], ['on-help', 'help-bg', 4.5],
  ['on-stop', 'stop-bg', 4.5], ['on-waiting', 'waiting-bg', 4.5], ['on-escalated', 'escalated-bg', 4.5],
  ['on-coming', 'coming-bg', 4.5], ['outline', 'bg', 3], ['focus', 'bg', 3],
]

const day = block(':root')
const themes = { day, night: { ...day, ...block(":root[data-mt-theme='night']") } }
let failed = 0
for (const [theme, vars] of Object.entries(themes)) {
  for (const [fg, bg, min] of PAIRS) {
    const r = ratio(resolve(vars, fg), resolve(vars, bg))
    const ok = r >= min
    if (!ok) failed++
    console.log(`${ok ? 'PASS' : 'FAIL'} ${theme.padEnd(5)} ${fg} on ${bg}: ${r.toFixed(2)} (needs ${min})`)
  }
}
console.log(failed ? `${failed} pair(s) failed` : 'All pairs pass')
process.exit(failed ? 1 : 0)
