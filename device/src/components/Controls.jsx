import { useId } from 'react'

export function Stepper({ label, value, min, max, step = 1, unit = '', onChange, help }) {
  const id = useId()
  const set = (v) => onChange(Math.min(max, Math.max(min, Math.round(v * 100) / 100)))
  return (
    <div className="field">
      <span className="label" id={id}>
        {label}
      </span>
      <div className="stepper" role="group" aria-labelledby={id}>
        <button type="button" className="btn btn--outline btn--square" aria-label={`Decrease ${label}`} disabled={value <= min} onClick={() => set(value - step)}>
          -
        </button>
        <output className="stepper-value mono" aria-live="polite">
          {value}
          {unit}
        </output>
        <button type="button" className="btn btn--outline btn--square" aria-label={`Increase ${label}`} disabled={value >= max} onClick={() => set(value + step)}>
          +
        </button>
      </div>
      {help && <p className="help">{help}</p>}
    </div>
  )
}

export function Slider({ label, value, min, max, step, unit = '', onChange, help }) {
  const id = useId()
  return (
    <div className="field">
      <label className="label" htmlFor={id}>
        {label} <span className="mono slider-value">{value}{unit}</span>
      </label>
      <input
        id={id}
        className="slider"
        type="range"
        min={min}
        max={max}
        step={step}
        value={value}
        onChange={(e) => onChange(Number(e.target.value))}
      />
      {help && <p className="help">{help}</p>}
    </div>
  )
}

export function TextField({ label, help, mono, ...rest }) {
  const id = useId()
  return (
    <div className="field">
      <label className="label" htmlFor={id}>
        {label}
      </label>
      <input id={id} className={`input${mono ? ' mono' : ''}`} {...rest} />
      {help && <p className="help">{help}</p>}
    </div>
  )
}
