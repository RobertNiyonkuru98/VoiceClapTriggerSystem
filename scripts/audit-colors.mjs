// Lists colour values written outside design/tokens.css. No dependencies.
// Report only (exit 0). Pass --strict to exit 1 when anything is found.
import { readdirSync, readFileSync, statSync, existsSync } from 'node:fs'
import { extname, join, relative } from 'node:path'
import { fileURLToPath } from 'node:url'

const root = fileURLToPath(new URL('..', import.meta.url))
const DIRS = ['frontend/src', 'frontend/index.html', 'device/src', 'device/index.html', 'gui']
const EXT = new Set(['.css', '.js', '.jsx', '.ts', '.tsx', '.html', '.svg', '.py'])

// Hex (3, 4, 6 or 8 digits), colour functions, and bare white/black/red... used as a value.
const PATTERN =
  /(?<![\w&])#(?:[0-9a-fA-F]{8}|[0-9a-fA-F]{6}|[0-9a-fA-F]{3,4})(?![\w-])|\b(?:rgba?|hsla?|oklch|oklab)\([^)]*\)|(?<=\b(?:color|background|backgroundColor|borderColor|border|fill|stroke|outline)["']?\s*[:=]\s*[^;,{}]{0,24}?)\b(?:white|black|red|green|blue|yellow|orange|gray|grey)\b(?![\w-])/g

function* files(path) {
  if (statSync(path).isDirectory()) {
    for (const name of readdirSync(path)) if (name !== 'node_modules') yield* files(join(path, name))
  } else if (EXT.has(extname(path))) yield path
}

let total = 0
const perFile = []
for (const dir of DIRS) {
  const path = join(root, dir)
  if (!existsSync(path)) continue
  for (const file of files(path)) {
    const hits = []
    readFileSync(file, 'utf8').split('\n').forEach((line, i) => {
      for (const m of line.matchAll(PATTERN)) hits.push(`  ${i + 1}: ${m[0]}`)
    })
    if (!hits.length) continue
    total += hits.length
    perFile.push([relative(root, file), hits])
  }
}

for (const [file, hits] of perFile) console.log(`${file} (${hits.length})\n${hits.join('\n')}`)
console.log(`\n${total} hard-coded colour(s) in ${perFile.length} file(s).`)
process.exit(process.argv.includes('--strict') && total ? 1 : 0)
