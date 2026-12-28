import StateArt from './StateArt'

// Empty, loading and error notes: a picture and a sentence. Loading also shows the
// shape of the rows that are coming.
export default function StateNote({ icon, children }) {
  const loading = icon === 'state-loading'
  return (
    <div className={`state-note${loading ? ' is-loading' : ''}`} role="status">
      {!loading && <StateArt name={icon} />}
      <p>{children}</p>
      {loading && <div className="skeleton" aria-hidden="true"><span /><span /><span /></div>}
    </div>
  )
}
