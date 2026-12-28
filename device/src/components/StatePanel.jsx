import Icon from './Icon.jsx'

// The top of the home screen: shape, words, one line.
export default function StatePanel({ tone, icon, title, line, quiet, children }) {
  return (
    <div className={`panel panel--${tone}`}>
      <Icon name={icon} className="panel-icon" />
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
