// Everything that touches the phone. Kept in one place; the rest is plain JavaScript.
import { CapacitorHttp, registerPlugin } from '@capacitor/core'
import { Preferences } from '@capacitor/preferences'
import { Network } from '@capacitor/network'
import { Device } from '@capacitor/device'
import { App } from '@capacitor/app'
import { TextToSpeech, QueueStrategy } from '@capacitor-community/text-to-speech'
import { BarcodeScanner, BarcodeFormat } from '@capacitor-mlkit/barcode-scanning'
import { createSpeech } from './lib/speech.js'

export const request = (options) => CapacitorHttp.request(options)

// App-private storage. Android backup is off (AndroidManifest), so the token stays on this phone.
export const store = {
  async get(key) {
    const { value } = await Preferences.get({ key })
    try {
      return value ? JSON.parse(value) : null
    } catch {
      return null
    }
  },
  set: (key, value) =>
    value === null || value === undefined ? Preferences.remove({ key }) : Preferences.set({ key, value: JSON.stringify(value) }),
}

// The phone's own text-to-speech. A phone without a voice stays silent; the screen says it all.
export const speech = createSpeech({
  speak: (text, interrupt) =>
    TextToSpeech.speak({
      text,
      lang: 'en-US',
      queueStrategy: interrupt ? QueueStrategy.Flush : QueueStrategy.Add,
    }),
  stop: () => TextToSpeech.stop().catch(() => {}),
})
export const say = speech.say
export const hush = speech.hush

// The microphone and the offline recogniser (EarsPlugin.java). Only loudness numbers and
// recognised words come back: the audio itself never leaves the native code.
const Ears = registerPlugin('Ears')
let captures = 0
export const ears = {
  open: () => Ears.open(),
  // `until` sees the recording as it is made and may end it early
  async capture({ until, ...options }) {
    if (!until) return Ears.capture(options)
    const id = ++captures
    let done = false
    const watch = await Ears.addListener('progress', (progress) => {
      if (done || progress.id !== id || !until(progress)) return
      done = true
      Ears.finish({ id }).catch(() => {})
    })
    try {
      return await Ears.capture({ ...options, id })
    } finally {
      watch.remove()
    }
  },
  close: () => Ears.close(),
}
export async function askMicrophone() {
  const { microphone } = await Ears.requestPermissions()
  return microphone === 'granted'
}

// Opens the dialler or message app, filled in. Call only from a button the person tapped.
export const openOutside = (url) => {
  window.location.href = url
}

export async function scanCode() {
  const { available } = await BarcodeScanner.isGoogleBarcodeScannerModuleAvailable()
  if (!available) {
    await BarcodeScanner.installGoogleBarcodeScannerModule()
    throw new Error('The scanner is being downloaded. Try again in a minute, or type the code.')
  }
  const { barcodes } = await BarcodeScanner.scan({ formats: [BarcodeFormat.QrCode] })
  return barcodes[0]?.rawValue ?? ''
}

// "The app is open" for the microphone: false once it is no longer on screen.
export function watchOpen(onChange) {
  const handle = App.addListener('appStateChange', (s) => onChange(s.isActive))
  return () => handle.then((x) => x.remove())
}

export function watchPhone({ onBattery, onOnline, onWake, onBack }) {
  const readBattery = () =>
    Device.getBatteryInfo()
      .then((b) => onBattery({ level: b.batteryLevel, charging: b.isCharging }))
      .catch(() => {})
  readBattery()
  const timer = setInterval(readBattery, 30000)
  Network.getStatus().then((s) => onOnline(s.connected))
  const handles = [
    Network.addListener('networkStatusChange', (s) => onOnline(s.connected)),
    App.addListener('appStateChange', (s) => {
      if (s.isActive) {
        readBattery()
        onWake()
      }
    }),
    // Back never closes the app: it goes home, then to the background.
    App.addListener('backButton', () => onBack() || App.minimizeApp()),
  ]
  return () => {
    clearInterval(timer)
    handles.forEach((h) => h.then((x) => x.remove()))
  }
}
