# People around the home (FR 15)

Trusted people and community first responders are told about an alert with a private link.
Neither is a responder, and nothing may suggest official help is coming because of them.

## How it works
- **Trusted people.** Added and removed only on the home device (People tab), with the household's
  device token. Name, phone, relation, and whether they may see the address. At most 5. They are
  told about every alert, at the same time as the responders.
- **Community first responders.** Ask to join at `/signup/community` with name, phone and sector.
  They receive nothing until an administrator approves them (admin > Community), and can be
  suspended or removed. They are told about health alerts (also a "medical" answer) of homes whose
  sector matches theirs. The household sets its sector on the People tab (or signup / admin edit).
- **The message.** A simulated SMS with a link `<web app>/a#<token>`. No address, category or phone
  number is in the text.
- **The page.** Who needs help, the address only if allowed, "I'm going" and "I can't". No login.
  It refreshes every 10 s and shows closed or false alarm.
- **Who sees the answer.** The home (screen; "going" is also spoken) and the responders of that alert.

## SMS is simulated
`backend/sms.py` has the provider interface and one fake provider. It keeps the last 200 messages in
memory and logs only the last three digits of the number. Nothing is sent and no number is called.
The home screen says so. A real provider is not built and needs, first: a data-protection review,
consent from each trusted person, delivery failure handling, and a send limit per household.

| Setting | Default | |
|---|---|---|
| `MTEAS_APP_URL` | `http://localhost:5173` (production: the Vercel address) | web app used in links |
| `MTEAS_LINK_MINUTES` | 120 | how long a link works |
| `MTEAS_SMS_OUTBOX` | on outside production, off in production | admin view of the messages |
| `MTEAS_RL_PEOPLE` / `_LINK` / `_LINK_RESPOND` | 30 / 60 / 20 per minute per address | rate limits |

## Security
- Tokens are 256 random bits. The database holds only their SHA-256.
- The token is after `#`, so the browser does not send it to the web server; the page sends it in a
  request body. It does not appear in access logs.
- One link opens one person's view of one alert. It cannot list alerts, hear the home or sign in.
- Unknown, expired, removed and suspended links get the same "not found" answer.
- Removing a trusted person or suspending a volunteer stops their links at once.
- After the alert closes, the page no longer shows the name or address, and answers are refused.
- The outbox holds working links. It is for administrators only and off in production.

## Privacy
| Stored | Why | Removed |
|---|---|---|
| Trusted person: name, phone, relation, address permission | to message them | when the household removes them, or the household is deleted |
| Volunteer: name, phone, sector, status | approval and matching | when an administrator removes them |
| Link: token hash, expiry, going / cannot, time | the page and the answer | with the alert, the person or the household |
| Household: sector, "volunteers may see the address" (off by default) | matching and permission | with the household |

Who sees what:
- A trusted person sees the household name, and the address only if ticked for them.
- A volunteer sees the household name, and the address only if the household allows volunteers to.
  The household sees the volunteer's name; the volunteer agrees to this when asking to join.
- Responders see the names and answers of those who answered, not their phone numbers.
- Administrators see volunteers' phone numbers, and in a demo the outbox.

## Known limits
- Trusted people have not confirmed that they agreed, and get no notice when removed.
- A volunteer's identity and phone number are checked only by the administrator who approves them.
- Sector is free text; "Gasabo, Remera" and "gasabo remera" match, a spelling mistake does not.
- A forwarded link works for whoever opens it until it expires.
- Expired link rows and volunteer records have no automatic retention period.
- The outbox and the rate limits are in one server's memory.
- If the server stops between saving an alert and messaging, the messages are not retried.
- Not tested with real people, phones or networks.
