import { QUESTIONS, QUIET_TEXT } from '../lib/alertText.js'
import { msg } from '../lib/protocol.js'
import Icon from './Icon.jsx'

export function QuietButton({ quiet, send }) {
  const t = quiet ? QUIET_TEXT.on : QUIET_TEXT.off
  return (
    <button type="button" className={`btn btn--quiet ${quiet ? 'btn--primary' : 'btn--outline'}`} aria-pressed={quiet} onClick={() => send(msg.quiet(!quiet))}>
      <Icon name={t.icon} className="quiet-icon" />
      <span>
        {t.label}
        <span className="btn-hint">{t.hint}</span>
      </span>
    </button>
  )
}

export function QuestionCard({ question, quiet, send }) {
  const q = question && QUESTIONS[question.q]
  if (!q) return null
  return (
    <div className="alert-card question-card" role="group" aria-labelledby="question-line">
      <p className="alert-line" id="question-line" aria-live={quiet ? 'off' : 'polite'}>
        {q.line}
      </p>
      <div className="answers">
        {q.answers.map((a) => (
          <button key={a.value} type="button" className="btn btn--outline btn--answer" onClick={() => send(msg.answer(question.q, a.value))}>
            <Icon name={a.icon} />
            {a.label}
          </button>
        ))}
      </div>
    </div>
  )
}
