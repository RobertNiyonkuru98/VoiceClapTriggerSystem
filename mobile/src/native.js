// Everything that touches the phone. Kept in one place; the rest is plain JavaScript.
import { CapacitorHttp } from '@capacitor/core'
import { Preferences } from '@capacitor/preferences'
import { Network } from '@capacitor/network'
import { Device } from '@capacitor/device'
import { App } from '@capacitor/app'
import { TextToSpeech, QueueStrategy } from '@capacitor-community/text-to-speech'
import { BarcodeScanner, BarcodeFormat } from '@capacitor-mlkit/barcode-scanning'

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
export function say(text, interrupt = true) {
  TextToSpeech.speak({
    text,
    lang: 'en-US',
    queueStrategy: interrupt ? QueueStrategy.Flush : QueueStrategy.Add,
  }).catch(() => {})
}
export const hush = () => TextToSpeech.stop().catch(() => {})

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
