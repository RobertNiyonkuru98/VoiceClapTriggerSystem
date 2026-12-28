// Wording and time formats for the responder terminal.
import { isButton } from '../../components/alertText';

const CATEGORY_NAMES = { fire: 'Fire', health: 'Medical', police: 'Police', danger: 'Police' };

export const categoryName = (a) => CATEGORY_NAMES[a?.category] || 'General';
export const whatText = (a) => `${categoryName(a)}${isButton(a) ? ' · Panic button' : ''}`;

export function duration(fromIso, toMs) {
  const s = Math.max(0, Math.floor((toMs - new Date(fromIso).getTime()) / 1000));
  if (!Number.isFinite(s)) return '—';
  const pad = (n) => String(n).padStart(2, '0');
  if (s < 60) return `${s}s`;
  if (s < 3600) return `${Math.floor(s / 60)}m ${pad(s % 60)}s`;
  if (s < 86400) return `${Math.floor(s / 3600)}h ${pad(Math.floor(s / 60) % 60)}m`;
  return `${Math.floor(s / 86400)}d ${Math.floor(s / 3600) % 24}h`;
}

export function clockTime(iso) {
  if (!iso) return '';
  const d = new Date(iso);
  const time = d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' });
  return d.toDateString() === new Date().toDateString()
    ? time
    : `${d.toLocaleDateString([], { day: 'numeric', month: 'short' })} ${time}`;
}
