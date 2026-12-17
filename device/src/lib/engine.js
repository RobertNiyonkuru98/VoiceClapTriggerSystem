import { backoffDelay } from './protocol.js'
import { parseFrame } from './reducer.js'

// WebSocket client with exponential backoff. `onFrame(frame)`, `onConn(status, info)`.
export function createEngineClient({ url, onFrame, onConn, WS = globalThis.WebSocket }) {
  let ws = null
  let attempt = 0
  let timer = null
  let stopped = false

  function open() {
    if (stopped) return
    onConn('connecting', { attempt })
    try {
      ws = new WS(url)
    } catch {
      schedule()
      return
    }
    ws.onopen = () => {
      attempt = 0
      onConn('open', {})
    }
    ws.onmessage = (e) => {
      const f = parseFrame(e.data)
      if (f) onFrame(f)
    }
    ws.onclose = () => {
      ws = null
      schedule()
    }
    ws.onerror = () => {} // onclose follows
  }

  function schedule() {
    if (stopped) return
    const delay = backoffDelay(attempt++)
    onConn('closed', { attempt, retryAt: Date.now() + delay })
    timer = setTimeout(open, delay)
  }

  return {
    start: open,
    send(frame) {
      if (ws && ws.readyState === 1) {
        ws.send(JSON.stringify(frame))
        return true
      }
      return false
    },
    retryNow() {
      if (ws) return
      clearTimeout(timer)
      open()
    },
    stop() {
      stopped = true
      clearTimeout(timer)
      if (ws) ws.close()
    },
  }
}
