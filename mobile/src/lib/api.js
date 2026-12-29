// The backend calls a home device makes. `request` is CapacitorHttp.request (native HTTP,
// so no browser CORS applies) or a fake in the tests. Status 0 means "no answer at all".
export const DEFAULT_API = 'https://mteas-backend.onrender.com'

export function createApi({ request, base, getToken }) {
  const root = base.replace(/\/+$/, '')

  async function call(method, path, { body, auth, timeout = 10000 } = {}) {
    const headers = {}
    if (body !== undefined) headers['Content-Type'] = 'application/json'
    if (auth) headers['X-Device-Token'] = auth
    try {
      const r = await request({
        method,
        url: root + path,
        headers,
        ...(body !== undefined ? { data: body } : {}),
        connectTimeout: timeout,
        readTimeout: timeout,
      })
      let data = r.data
      if (typeof data === 'string') {
        try {
          data = JSON.parse(data)
        } catch {
          data = null
        }
      }
      return { status: r.status, data }
    } catch {
      return { status: 0, data: null }
    }
  }

  return {
    base: root,
    // the token is added here at send time, so the saved queue never holds it
    dispatch: (payload) => call('POST', '/api/dispatch', { body: { ...payload, device_id: getToken() } }),
    heartbeat: () => call('POST', '/api/devices/heartbeat', { body: { device_id: getToken() } }),
    me: (token = getToken(), timeout) => call('GET', '/api/devices/me', { auth: token, timeout }),
    alertStatus: (id) => call('GET', `/api/devices/alerts/${id}`, { auth: getToken() }),
    answer: (id, question, answer) =>
      call('POST', `/api/devices/alerts/${id}/answers`, { body: { question, answer }, auth: getToken() }),
    falseAlarm: (id) => call('POST', `/api/devices/alerts/${id}/false-alarm`, { auth: getToken() }),
  }
}
