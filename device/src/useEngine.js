import { useCallback, useEffect, useReducer, useRef, useState } from 'react'
import { initialState, reduce } from './lib/reducer.js'
import { createEngineClient } from './lib/engine.js'
import { resolveWsUrl } from './lib/protocol.js'

export function useEngine() {
  const [state, dispatch] = useReducer(reduce, initialState)
  const [retryAt, setRetryAt] = useState(null)
  const clientRef = useRef(null)
  const url = resolveWsUrl(window.location.search)

  useEffect(() => {
    const client = createEngineClient({
      url,
      onFrame: (f) => dispatch(f),
      onConn: (status, info) => {
        dispatch({ type: 'ui/conn', status })
        setRetryAt(status === 'closed' ? info.retryAt : null)
        if (status === 'open') {
          client.send({ type: 'get_config' })
        }
      },
    })
    clientRef.current = client
    client.start()
    return () => client.stop()
  }, [url])

  const send = useCallback((frame) => clientRef.current?.send(frame) ?? false, [])
  const retryNow = useCallback(() => clientRef.current?.retryNow(), [])
  return { state, dispatch, send, retryNow, retryAt, url }
}
