// Every word of the door watch on the screen (the spoken copies are in mteas/messages.py).
export const MODE_NAMES = { sleeping: 'Sleeping', away: 'Away' }

export const DOOR_WORDS = {
  closed: { icon: 'state-accepted', text: 'Door closed' },
  open: { icon: 'state-door-open', text: 'Door open, or sensor unplugged' },
  fault: { icon: 'state-failed', text: 'Door sensor not working' },
  none: { icon: 'state-failed', text: 'No door sensor' },
}

const NOTICES = {
  restarted: 'The device restarted. The watch is still on.',
  interrupted: 'The device restarted during the door warning. No alert was sent.',
  lost: 'The watch settings were lost. The door is not watched.',
  not_saved: 'This could not be saved. A restart will lose it.',
}
export const noticeText = (n) => NOTICES[n] ?? null

// What the big plate says. Pure: unit-tested.
export function watchPanel(watch) {
  const name = MODE_NAMES[watch.mode]
  const art = watch.mode === 'away' ? 'state-watch-away' : 'state-watch-sleeping'
  const broken = watch.door === 'fault' || watch.door === 'none'
  switch (watch.state) {
    case 'arming':
      return {
        tone: 'pending',
        icon: 'state-watch-away',
        title: `Leave now: ${watch.secondsLeft ?? 0}`,
        line: 'Go out and close the door.',
      }
    case 'armed':
      if (broken) return { tone: 'failed', icon: 'state-failed', title: 'Door not watched', line: 'The door sensor is not working.' }
      if (watch.door === 'open') {
        return { tone: 'failed', icon: 'state-door-open', title: 'Door not watched yet', line: 'The door is open, or the sensor is unplugged.' }
      }
      return {
        tone: 'ready',
        icon: art,
        title: `Watching: ${name}`,
        line: watch.silent ? 'No sound if the door opens.' : 'The door is watched.',
      }
    case 'entry':
      return { tone: 'pending', icon: 'state-door-open', title: 'Door opened', line: 'Turn off the watch, or police are told.' }
    case 'alerted':
      return {
        tone: 'pending',
        icon: 'state-door-open',
        title: 'Door alert raised',
        line: 'The watch is still on. No new door alert until this one is closed.',
      }
    default:
      return { tone: 'plain', icon: 'state-watch-off', title: 'Watch is off', line: 'The door is not watched.' }
  }
}

export const WATCH = {
  title: 'Watch my home',
  sleeping: 'Sleeping',
  sleepingHint: 'You are inside. Watches the door now.',
  away: 'Away',
  awayHint: (s) => `You go out. ${s} seconds to leave.`,
  silent: 'No sound at the door',
  silentHint: 'Sleeping only: the warning and alert are on the screen only.',
  off: 'Turn off watch',
  holdHint: 'Press and hold.',
  tapHint: 'Press now.',
  pinAsk: 'PIN to turn off',
  pinNone:
    'No PIN: anyone at this screen can turn the watch off. This is the safe choice if a PIN could be forgotten, because a forgotten PIN sends police to your own door.',
  pinSet: 'A PIN is needed to turn the watch off.',
  demo: 'Demo sensor',
  limit: 'Only this door is watched. No camera. Windows are not watched.',
}
