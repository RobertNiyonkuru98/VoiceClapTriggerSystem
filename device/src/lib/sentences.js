// Turn an event frame into a human sentence. Never prints raw objects.

const CATEGORY = { health: 'Health', fire: 'Fire', police: 'Police' }
const pretty = (c) =>
  typeof c === 'string' && c ? CATEGORY[c.toLowerCase()] || c[0].toUpperCase() + c.slice(1) : null
const isNum = (v) => typeof v === 'number' && Number.isFinite(v)
const pick = (d, ...keys) => {
  for (const k of keys) if (d && d[k] !== undefined && d[k] !== null && typeof d[k] !== 'object') return d[k]
  return null
}

export function eventSentence(ev) {
  const d = ev.data || {}
  switch (ev.kind) {
    case 'keyword': {
      const p = pick(d, 'phrase', 'keyword')
      return p ? `Keyword heard: "${p}"` : 'Keyword heard'
    }
    case 'clap': {
      const n = pick(d, 'count', 'claps')
      const r = pick(d, 'required')
      if (isNum(n) && isNum(r)) return `${n} of ${r} claps heard`
      if (isNum(n)) return n === 1 ? '1 clap heard' : `${n} claps heard`
      return ev.text || 'Clap heard'
    }
    case 'modifier': {
      const c = pretty(pick(d, 'category'))
      if (c) return `Category chosen: ${c}`
      const p = pick(d, 'phrase')
      return p ? `Modifier heard: "${p}"` : 'Modifier heard'
    }
    case 'heard': {
      const t = pick(d, 'text')
      const m = d.matched === true
      if (!t) return 'Heard something'
      if (d.stage === 'modifier') return m ? `Heard "${t}" - category recognised` : `Heard "${t}" - not a category`
      return m ? `Heard "${t}" - keyword matched` : `Heard "${t}" - not the keyword`
    }
    case 'activation': {
      if (d.practice) return d.over ? 'Practice: nothing was sent' : 'Practice: countdown started'
      const s = pick(d, 'countdown', 'seconds')
      return isNum(s) ? `Countdown started - alert in ${s} seconds` : 'Countdown started'
    }
    case 'watch':
      return ev.text
    case 'cancelled':
      if (d.practice) return 'Practice: stopped, nothing was sent'
      return 'Cancelled - no one was alerted'
    case 'sent': {
      const c = pretty(pick(d, 'category'))
      return c ? `Alert sent (${c})` : 'Alert sent'
    }
    case 'error':
      return ev.text ? `Problem: ${ev.text}` : 'Something went wrong'
    default:
      return ev.text || 'Event'
  }
}

export function formatTime(ts) {
  const d = new Date(ts * 1000)
  const p = (n) => String(n).padStart(2, '0')
  return `${p(d.getHours())}:${p(d.getMinutes())}:${p(d.getSeconds())}`
}
