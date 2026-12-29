import { useEffect, useMemo, useReducer, useRef, useState } from 'react'
import HomeScreen from './components/HomeScreen.jsx'
import LinkScreen from './components/LinkScreen.jsx'
import PhoneScreen from './components/PhoneScreen.jsx'
import { createApi, DEFAULT_API } from './lib/api.js'
import { createHomeEngine } from './lib/engine.js'
import { phoneInitial, phoneReduce } from './lib/state.js'
import { hush, openOutside, request, say, scanCode, store, watchPhone } from './native.js'

const BASE = import.meta.env.VITE_API_URL || DEFAULT_API

export default function App() {
  const [token, setToken] = useState(undefined) // undefined = still reading storage
  const [state, dispatch] = useReducer(phoneReduce, phoneInitial)
  const [screen, setScreen] = useState('home')
  const tokenRef = useRef(null)
  const engineRef = useRef(null)
  const screenRef = useRef(screen)
  screenRef.current = screen
  const api = useMemo(() => createApi({ request, base: BASE, getToken: () => tokenRef.current }), [])

  useEffect(() => {
    store.get('token').then((t) => setToken(t || null))
  }, [])

  useEffect(() => {
    if (!token) return undefined
    tokenRef.current = token
    const engine = createHomeEngine({ api, store, say, hush, emit: dispatch })
    engineRef.current = engine
    let unwatch = null
    let gone = false
    engine.start().then(() => {
      if (gone) return
      unwatch = watchPhone({
        onBattery: engine.setBattery,
        onOnline: engine.setOnline,
        onWake: engine.wake,
        onBack: () => {
          if (screenRef.current === 'home') return false
          setScreen('home')
          return true
        },
      })
    })
    return () => {
      gone = true
      unwatch?.()
      engine.dispose()
    }
  }, [token, api])

  const counting = state.engine.state === 'countdown'
  const asking = state.question?.q
  useEffect(() => {
    if (counting || asking) setScreen('home')
    window.scrollTo(0, 0)
  }, [counting, asking, state.alert?.status])

  if (token === undefined) return null
  if (!token) {
    return (
      <LinkScreen
        api={api}
        scan={scanCode}
        onLinked={async (t, household) => {
          await store.set('household', household)
          await store.set('token', t)
          setToken(t)
        }}
      />
    )
  }

  const send = (frame) => engineRef.current?.send(frame)

  if (screen === 'phone') {
    return (
      <PhoneScreen
        state={state}
        base={api.base}
        onBack={() => setScreen('home')}
        onTestVoice={() => say('This is MTEAS. You can hear the phone.')}
        onUnlink={async () => {
          await engineRef.current?.forget()
          await store.set('token', null)
          tokenRef.current = null
          dispatch({ type: 'ui/reset' })
          setScreen('home')
          setToken(null)
        }}
      />
    )
  }

  return (
    <HomeScreen
      state={state}
      send={send}
      onClose={() => engineRef.current?.dismiss()}
      open={openOutside}
      onSettings={() => setScreen('phone')}
    />
  )
}
