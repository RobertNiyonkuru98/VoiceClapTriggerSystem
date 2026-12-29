// The device token, typed or scanned. Never log or show it.
const TOKEN = /^[A-Za-z0-9_-]{6,200}$/

export function cleanToken(raw) {
  const t = String(raw ?? '').trim()
  return TOKEN.test(t) ? t : null
}

// Why a /api/devices/me check did not work, in words.
export function linkProblem(status) {
  if (status === 401) return 'The server does not know this code. Check it and try again.'
  if (status === 429) return 'Too many tries. Wait a minute and try again.'
  if (status === 0) return 'Cannot reach the server. Check the internet connection and try again.'
  return `The server answered with an error (${status}). Try again in a minute.`
}
