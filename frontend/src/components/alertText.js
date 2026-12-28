// Shared wording for alerts, so a button press never shows as a spoken keyword.
export const isButton = (a) => a?.keyword === 'button';

export function triggerText(a) {
  if (isButton(a)) return 'Button pressed';
  return `"${a.keyword}" · ${a.clap_count} clap${a.clap_count === 1 ? '' : 's'}`;
}

export const outcomeLabel = (outcome) => (outcome || '').replace('_', ' ').toUpperCase();
