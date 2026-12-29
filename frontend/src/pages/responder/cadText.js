// Wording and time formats for the responder terminal.
import { isButton, isDoor } from '../../components/alertText';

const CATEGORY_NAMES = { fire: 'Fire', health: 'Health', police: 'Police', danger: 'Police' };

// No service of its own: every responder sees it, rings for it and may accept it.
export const isUnsorted = (category) => !category || category === 'general';

export const categoryName = (a) => (isUnsorted(a?.category) ? 'Unsorted' : CATEGORY_NAMES[a.category] || 'General');
export const whatText = (a) => `${categoryName(a)}${isButton(a) ? ' · Panic button' : ''}${isDoor(a) ? ' · Door sensor' : ''}`;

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

// Police responders serve both "police" and "danger" (button presses use "danger").
function serves(category, role) {
  const prefix = role.split('_')[0];
  return category === prefix || (prefix === 'police' && category === 'danger');
}

// also_category: the service a resident's answer brought in.
export const isForRole = (a, role) => isUnsorted(a.category) || serves(a.category, role) || serves(a.also_category, role);

// An added service accepts for itself, beside the original one, so to its console the
// incident is "waiting" until ITS unit accepts. It cannot close the incident.
export function viewFor(a, role) {
  const hasOwner = ['fire', 'health', 'police', 'danger'].includes(a.category);
  if (!hasOwner || serves(a.category, role) || !serves(a.also_category, role)) return a;
  return {
    ...a,
    added: true,
    escalated: false,
    outcome: a.also_responder_name ? 'acknowledged' : 'activated',
    responder_name: a.also_responder_name,
    responded_at: a.also_responded_at,
  };
}

const SAID = { yes: 'yes', no: 'no', fire: 'fire', medical: 'medical', danger: 'danger', no_answer: 'No answer' };

// ["Hurt: yes", "Says: fire"]; empty while nothing has been answered.
export function answerLines(a) {
  return [['Hurt', a?.answer_hurt], ['Says', a?.answer_situation]]
    .filter(([, v]) => SAID[v])
    .map(([k, v]) => `${k}: ${SAID[v]}`);
}
