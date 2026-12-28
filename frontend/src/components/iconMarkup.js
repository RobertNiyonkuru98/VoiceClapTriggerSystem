// Icons come from design/icons, inlined so they take the colour of the text around them.
// They are decoration: the word always sits next to them.
const files = import.meta.glob('../../../design/icons/*.svg', { query: '?raw', import: 'default', eager: true })

const ICONS = Object.fromEntries(
  Object.entries(files).map(([path, svg]) => [
    path.slice(path.lastIndexOf('/') + 1, -4),
    svg.replace(/ role="img" aria-label="[^"]*"/, ' aria-hidden="true" focusable="false"'),
  ]),
)

export const iconMarkup = (name) => ICONS[name] || ''
