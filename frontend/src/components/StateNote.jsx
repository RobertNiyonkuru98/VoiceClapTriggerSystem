import Icon from './Icon'

// Empty, loading and error notes: a shape and a sentence.
export default function StateNote({ icon, children }) {
  return (
    <div className="state-note" role="status">
      <Icon name={icon} />
      <p>{children}</p>
    </div>
  )
}
