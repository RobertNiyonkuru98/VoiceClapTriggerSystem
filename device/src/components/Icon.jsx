// Icons come from design/icons, inlined so they take the colour of the text around them.
// They are decoration: the word always sits next to them.
const files = import.meta.glob('../../../design/icons/*.svg', { query: '?raw', import: 'default', eager: true })

const ICONS = Object.fromEntries(
  Object.entries(files).map(([path, svg]) => [
    path.slice(path.lastIndexOf('/') + 1, -4),
    svg.replace(/ role="img" aria-label="[^"]*"/, ' aria-hidden="true" focusable="false"'),
  ]),
)
// not part of the shared set
ICONS.mute =
  '<svg viewBox="0 0 48 48" aria-hidden="true" focusable="false"><path fill="none" stroke="currentColor" stroke-width="4" stroke-linecap="round" stroke-linejoin="round" d="M7 19h8l11-9v28l-11-9H7zM31 18l12 12M43 18L31 30"/></svg>'

export default function Icon({ name, className = '' }) {
  return <span className={`icon ${className}`} data-icon={name} dangerouslySetInnerHTML={{ __html: ICONS[name] || '' }} />
}
