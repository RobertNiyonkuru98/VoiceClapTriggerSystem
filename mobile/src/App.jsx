import { useEffect, useMemo, useReducer, useRef, useState } from 'react'
import HomeScreen from './components/HomeScreen.jsx'
import LinkScreen from './components/LinkScreen.jsx'
import PhoneScreen from './components/PhoneScreen.jsx'
import VoiceBar from './components/VoiceBar.jsx'
import { createVoiceListener } from './lib/voice.js'
import { createApi, DEFAULT_API } from './lib/api.js'
import { createHomeEngine } from './lib/engine.js'
import { phoneInitial, phoneReduce } from './lib/state.js'
import {
  askMicrophone,
  ears,
  hush,
  openOutside,
  request,
  say,
  scanCode,
  speech,
  store,
  watchOpen,
  watchPhone,
} from './native.js'

const BASE = import.meta.env.VITE_API_URL || DEFAULT_API

export default function App() {
  const [token, setToken] = useState(undefined) // undefined = still reading storage
  const [state, dispatch] = useReducer(phoneReduce, phoneInitial)
  const [screen, setScreen] = useState('home')
  const [voiceOn, setVoiceOn] = useState(false) // off until the person turns it on
  const [voice, setVoice] = useState({ state: 'off', line: '' })
  const [open, setOpen] = useState(true)
  const [helpThrice, setHelpThrice] = useState(false) // off until the person turns it on
  const [showReadings, setShowReadings] = useState(false) // for trying it on a phone
  const [readings, setReadings] = useState({})
  const quietRef = useRef(false)
  quietRef.current = state.quiet
  const tokenRef = useRef(null)
  const engineRef = useRef(null)
  const screenRef = useRef(screen)
  screenRef.current = screen
  const api = useMemo(() => createApi({ request, base: BASE, getToken: () => tokenRef.current }), [])

  useEffect(() => {
    store.get('token').then((t) => setToken(t || null))
    store.get('voice').then((v) => setVoiceOn(v === true))
    store.get('helpThrice').then((v) => setHelpThrice(v === true))
    store.get('readings').then((v) => setShowReadings(v === true))
    return watchOpen(setOpen)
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

  // the microphone is open only while the app is on screen, voice is on and Quiet is off
  const hearing = !!token && voiceOn && open && !state.quiet
  useEffect(() => {
    if (!hearing) return undefined
    const listener = createVoiceListener({
      ears,
      speech,
      helpThrice,
      blocked: () => quietRef.current || !!engineRef.current?.counting(),
      onAlert: (heard) => engineRef.current?.voiceAlert(heard),
      onStatus: (s, line) => setVoice({ state: s, line }),
      onReading: (reading) => setReadings((all) => ({ ...all, ...reading })),
    })
    listener.start()
    return () => {
      listener.stop()
      setVoice({ state: 'off', line: '' })
      setReadings({})
    }
  }, [hearing, helpThrice])

  async function changeVoice(on) {
    if (on && !(await askMicrophone().catch(() => false))) return false
    await store.set('voice', on)
    setVoiceOn(on)
    return true
  }

  async function changeHelpThrice(on) {
    await store.set('helpThrice', on)
    setHelpThrice(on)
  }

  async function changeReadings(on) {
    await store.set('readings', on)
    setShowReadings(on)
  }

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

  const bar = voiceOn && <VoiceBar voice={voice} helpThrice={helpThrice} quiet={state.quiet} counting={counting} readings={showReadings ? readings : null} />

  if (screen === 'phone') {
    return (
      <>
        {bar}
        <PhoneScreen
          voiceOn={voiceOn}
          onVoice={changeVoice}
          helpThrice={helpThrice}
          onHelpThrice={changeHelpThrice}
          showReadings={showReadings}
          onReadings={changeReadings}
        state={state}
        base={api.base}
        onBack={() => setScreen('home')}
        onTestVoice={() => say('This is MTEAS. You can hear the phone.')}
        onUnlink={async () => {
          await engineRef.current?.forget()
          await store.set('token', null)
          await changeVoice(false)
          await changeHelpThrice(false)
          tokenRef.current = null
          dispatch({ type: 'ui/reset' })
          setScreen('home')
          setToken(null)
        }}
        />
      </>
    )
  }

  return (
    <>
      {bar}
      <HomeScreen
        state={state}
        voiceOn={voiceOn}
        helpThrice={helpThrice}
        send={send}
        onClose={() => engineRef.current?.dismiss()}
        open={openOutside}
        onSettings={() => setScreen('phone')}
      />
    </>
  )
}
