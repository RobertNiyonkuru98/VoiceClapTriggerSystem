// Simple line icons: each has its own shape, so it reads without colour or words.
const ICONS = {
  send: 'M6 24h32M26 12l12 12-12 12',
  nolink: 'M8 20q16-14 32 0M15 29q9-8 18 0M24 37v1M8 8l32 32',
  warn: 'M24 6l20 36H4zM24 19v10M24 35v1',
  inbox: 'M6 26l7-16h22l7 16v14H6zM6 26h11l3 6h8l3-6h11',
  clock: 'M24 5a19 19 0 1 0 .1 0M24 13v12l8 5',
  check: 'M8 26l11 11 21-24',
  closed: 'M10 22h28v20H10zM16 22v-7a8 8 0 0 1 16 0v7',
  cross: 'M11 11l26 26M37 11L11 37',
  flame: 'M24 5c2 10 14 13 14 25a14 13 0 0 1-28 0c0-7 4-10 6-14 1 4 3 6 5 6 3-5 1-11 3-17z',
  medical: 'M18 7h12v11h11v12H30v11H18V30H7V18h11z',
  mute: 'M7 19h8l11-9v28l-11-9H7zM31 18l12 12M43 18L31 30',
}

export default function Icon({ name, className = 'alert-icon' }) {
  return (
    <svg viewBox="0 0 48 48" className={className} aria-hidden="true">
      <path d={ICONS[name]} />
    </svg>
  )
}
