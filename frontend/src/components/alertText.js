// Shared wording for alerts, so a button press never shows as a spoken keyword.
export const isButton = (a) => a?.keyword === 'button';

// Raised by the home's door sensor while it was watched ("door:sleeping" or "door:away").
export const isDoor = (a) => !!a?.keyword?.startsWith('door:');
export const DOOR_TEXT = 'Door opened while watched';
export const doorNote = (a) =>
  `A door sensor, not a person: less certain than a HELP press. The household ${a.keyword === 'door:away' ? 'said it was away' : 'was sleeping'}.`;

export function triggerText(a) {
  if (isDoor(a)) return DOOR_TEXT;
  if (isButton(a)) return 'Button pressed';
  return `"${a.keyword}" · ${a.clap_count} clap${a.clap_count === 1 ? '' : 's'}`;
}

export const outcomeLabel = (outcome) => (outcome || '').replace('_', ' ').toUpperCase();
