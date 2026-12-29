import { useEffect, useRef, useState } from 'react'

// A button that can also (or only) be held. A short press is an ordinary click,
// never delayed. Holding for `holdMs` calls `onHold`. Letting go, or sliding
// off, stops the clock.
export default function HoldButton({ onPress, onHold, holdMs = 2000, className, children }) {
  const [holding, setHolding] = useState(false)
  const timer = useRef(null)
  const held = useRef(false)
  const latest = useRef(onHold)
  latest.current = onHold

  const stop = () => {
    clearTimeout(timer.current)
    setHolding(false)
  }
  useEffect(() => () => clearTimeout(timer.current), [])

  const start = () => {
    stop()
    held.current = false
    if (!onHold) return
    setHolding(true)
    timer.current = setTimeout(() => {
      held.current = true
      setHolding(false)
      latest.current?.()
    }, holdMs)
  }
  // with no short press, the keyboard has to hold too
  const holdKey = (e) => !onPress && (e.key === 'Enter' || e.key === ' ')

  return (
    <button
      type="button"
      className={`${className} hold`}
      data-holding={holding || undefined}
      style={{ '--hold-ms': `${holdMs}ms` }}
      onPointerDown={(e) => e.button === 0 && start()}
      onPointerUp={stop}
      onPointerLeave={stop}
      onPointerCancel={stop}
      onBlur={stop}
      onContextMenu={(e) => e.preventDefault()}
      onKeyDown={(e) => {
        if (!holdKey(e)) return
        e.preventDefault()
        if (!e.repeat) start()
      }}
      onKeyUp={(e) => holdKey(e) && stop()}
      onClick={() => {
        if (held.current) held.current = false // the hold already did its work
        else onPress?.()
      }}
    >
      {children}
    </button>
  )
}
