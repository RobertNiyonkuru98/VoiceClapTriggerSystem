import StateArt from './StateArt.jsx'

// The top of the home screen: shape, words, one line.
export default function StatePanel({ tone, icon, title, line, quiet, children }) {
  return (
    <div className={`panel panel--${tone}`}>
      <StateArt name={icon} />
      <h1 id="state-word" className="state-word">
        {title}
      </h1>
      {line && <p className="panel-line">{line}</p>}
      {children}
      <div className="sr-only" aria-live={quiet ? 'off' : 'polite'}>
        {`${title}. ${line || ''}`}
      </div>
    </div>
  )
}
