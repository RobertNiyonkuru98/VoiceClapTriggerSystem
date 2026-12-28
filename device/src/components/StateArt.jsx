// The picture of a state (design/art), for people who do not read. Decoration only:
// the words next to it say the same.
const files = import.meta.glob('../../../design/art/*.svg', { query: '?raw', import: 'default', eager: true })

const ART = Object.fromEntries(Object.entries(files).map(([path, svg]) => [path.slice(path.lastIndexOf('/') + 1, -4), svg]))

export default function StateArt({ name }) {
  return <div className="art" data-art={name} aria-hidden="true" dangerouslySetInnerHTML={{ __html: ART[name] || '' }} />
}
