// Client -> server frame builders (the only place frames are shaped).
export const msg = {
  cancel: () => ({ type: 'cancel' }),
  // no service = the plain HELP button. silent: no sound for this alert.
  // real: "this is not practice" (leaves practice mode and sends)
  button: (service, { silent, real } = {}) => ({
    type: 'button',
    ...(service ? { service } : {}),
    ...(silent ? { silent: true } : {}),
    ...(real ? { real: true } : {}),
  }),
  practice: (on) => ({ type: 'practice', on }),
  falseAlarm: () => ({ type: 'false_alarm' }),
  answer: (q, answer) => ({ type: 'answer', q, answer }),
  quiet: (on) => ({ type: 'quiet', on }),
  stopListening: () => ({ type: 'stop_listening' }),
  // "the sign is on screen": the engine sends no audio without it
  listeningShown: (session) => ({ type: 'listening_shown', session }),
  start: () => ({ type: 'start' }),
  stop: () => ({ type: 'stop' }),
  simulate: () => ({ type: 'simulate' }),
  injectKeyword: (phrase) => ({ type: 'inject_keyword', phrase }),
  injectClaps: (count) => ({ type: 'inject_claps', count }),
  injectModifier: (phrase) => ({ type: 'inject_modifier', phrase }),
  watchArm: (mode, silent) => ({ type: 'watch_arm', mode, ...(silent ? { silent: true } : {}) }),
  watchDisarm: (pin) => ({ type: 'watch_disarm', ...(pin ? { pin } : {}) }),
  watchPin: (pin, old) => ({ type: 'watch_pin', pin, ...(old ? { old } : {}) }),
  simDoor: (door) => ({ type: 'sim_door', door }),
  people: () => ({ type: 'people' }),
  addPerson: (person) => ({ type: 'people_add', person }),
  removePerson: (id) => ({ type: 'people_remove', id }),
  peopleSettings: (settings) => ({ type: 'people_settings', ...settings }),
  simPower: (state) => ({ type: 'sim_power', state }),
  simNetwork: (cut) => ({ type: 'sim_network', cut }),
  getConfig: () => ({ type: 'get_config' }),
  setConfig: (config) => ({ type: 'set_config', config }),
  listMics: () => ({ type: 'list_mics' }),
  calibrate: () => ({ type: 'calibrate' }),
  linkCheck: (backend_url, device_token) => ({ type: 'link_check', backend_url, device_token }),
  testAlert: () => ({ type: 'test_alert' }),
}

export const DEFAULT_WS = 'ws://127.0.0.1:8770/ws'

// ?ws= override; only ws:// or wss:// accepted.
export function resolveWsUrl(search) {
  const v = new URLSearchParams(search).get('ws')
  return v && /^wss?:\/\//i.test(v) ? v : DEFAULT_WS
}

export function backoffDelay(attempt) {
  return Math.min(15000, 1000 * 2 ** Math.min(attempt, 4))
}
