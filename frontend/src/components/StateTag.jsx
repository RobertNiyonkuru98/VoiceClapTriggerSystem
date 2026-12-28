import Icon from './Icon'

// Desk state tags: shape, words and colour together (docs/UI-SYSTEM.md).
const STATES = {
  waiting: ['state-received', 'Waiting'],
  escalated: ['state-no-answer', 'Escalated'],
  yours: ['state-accepted', 'Yours'],
  other: ['state-accepted-other', 'Accepted'],
  closed: ['state-closed', 'Closed'],
  cancelled: ['state-cancelled', 'Cancelled'],
  false_alarm: ['state-false-alarm', 'False alarm'],
  delayed: ['state-saved-offline', 'Delayed alert'],
  test: ['state-test', 'Test'],
}

export default function StateTag({ state, children, title }) {
  const [icon, words] = STATES[state] || STATES.other
  return (
    <span className={`tag tag-${state}`} title={title}>
      <Icon name={icon} />
      {children || words}
    </span>
  )
}
