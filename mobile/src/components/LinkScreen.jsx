import { useState } from 'react'
import Icon from '../../../device/src/components/Icon.jsx'
import { cleanToken, linkProblem } from '../lib/link.js'

export default function LinkScreen({ api, scan, onLinked }) {
  const [token, setToken] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  async function link(raw) {
    const clean = cleanToken(raw)
    if (!clean) return setError('That does not look like a device code.')
    setError('')
    setBusy(true)
    // a sleeping free server can take a minute to wake
    const r = await api.me(clean, 75000)
    setBusy(false)
    if (r.status !== 200) return setError(linkProblem(r.status))
    onLinked(clean, r.data?.household_name ?? null)
  }

  async function onScan() {
    setError('')
    try {
      const text = await scan()
      if (text) await link(text)
    } catch (e) {
      // closing the scanner is not an error worth showing
      if (!/cancel/i.test(e?.message || '')) setError(e?.message || 'The scanner did not work. Type the code.')
    }
  }

  return (
    <main className="main link-screen">
      <h1>Link this phone to a home</h1>
      <p>Use the home&apos;s device code. An administrator can show it as text or as a QR code.</p>
      <button type="button" className="btn btn--primary" onClick={onScan} disabled={busy}>
        Scan QR code
      </button>
      <form
        onSubmit={(e) => {
          e.preventDefault()
          link(token)
        }}
      >
        <label className="label" htmlFor="token">
          Or type the code
        </label>
        <input
          id="token"
          className="input mono"
          value={token}
          onChange={(e) => setToken(e.target.value)}
          autoCapitalize="none"
          autoCorrect="off"
          autoComplete="off"
          spellCheck="false"
          placeholder="dev_..."
        />
        <button type="submit" className="btn" disabled={busy || !token.trim()}>
          {busy ? 'Checking...' : 'Link this phone'}
        </button>
      </form>
      {error && (
        <p className="err-line" role="alert">
          {error}
        </p>
      )}
      <p className="help">Server: {api.base}</p>
      <p className="help">
        <Icon name="state-not-listening" /> The phone does not listen unless you turn on voice and claps later.
      </p>
    </main>
  )
}
