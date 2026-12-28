import { useEffect, useRef, useState } from 'react';
import axios from 'axios';

// Live listening: hear the home that raised an incident you accepted. One way.
// Offered only when the server says the home allows it; an older server or
// device simply never does. Audio is played and thrown away, never kept.

const RATE = 16000;
const MAX_LAG_S = 0.6;   // drop audio rather than fall behind

const ENDED = {
  household_stopped: 'The household stopped listening.',
  quiet: 'Listening stopped: the home is in quiet mode.',
  setting_off: 'The household turned listening off.',
  time_limit: 'Listening stopped: the 5 minute limit was reached.',
  closed: 'Listening stopped: the incident is closed.',
  busy: 'Another unit is listening to this home.',
  no_answer: 'The home device did not answer.',
  not_available: 'This home cannot be listened to now.',
};
const OTHER = 'Listening stopped.';

export default function ListenPanel({ incidentId }) {
  const [available, setAvailable] = useState(false);
  const [phase, setPhase] = useState('off'); // 'off' | 'connecting' | 'live'
  const [note, setNote] = useState('');
  const [left, setLeft] = useState(0);
  const session = useRef(null);

  const close = () => {
    const s = session.current;
    session.current = null;
    if (!s) return;
    clearInterval(s.timer);
    s.ws.close();
    s.audio.close();   // also cuts anything already scheduled
  };

  const finish = (text) => {
    close();
    setPhase('off');
    setNote(text);
    setAvailable(false);
  };

  useEffect(() => close, []); // leaving the incident or the page stops it

  useEffect(() => {
    if (phase !== 'off') return undefined;
    let gone = false;
    const ask = () => axios.get(`/api/events/${incidentId}/listen`)
      .then((r) => { if (!gone) setAvailable(r.data?.available === true); })
      .catch(() => { if (!gone) setAvailable(false); });
    ask();
    const t = setInterval(ask, 3000);
    return () => { gone = true; clearInterval(t); };
  }, [incidentId, phase]);

  const listen = () => {
    const audio = new AudioContext();   // created by the click, so it may play
    const wsBase = import.meta.env.VITE_WS_URL || 'ws://localhost:8000';
    const ws = new WebSocket(`${wsBase}/ws/listen/responder`);
    ws.binaryType = 'arraybuffer';
    const s = { ws, audio, next: 0, until: 0, timer: null };
    session.current = s;
    setPhase('connecting');
    setNote('');

    ws.onopen = () => {
      ws.send(JSON.stringify({ type: 'auth', token: localStorage.getItem('token'), event_id: incidentId }));
      let beat = 0;
      s.timer = setInterval(() => {
        beat += 1;
        if (beat % 2 === 0 && ws.readyState === WebSocket.OPEN) ws.send('{"type":"alive"}');
        if (s.until) setLeft(Math.max(0, Math.round((s.until - Date.now()) / 1000)));
      }, 1000);
    };
    ws.onmessage = (event) => {
      if (session.current !== s) return;
      if (typeof event.data === 'string') {
        const data = JSON.parse(event.data);
        if (data.type === 'started') {
          s.until = Date.now() + data.max_seconds * 1000;
          setLeft(data.max_seconds);
          setPhase('live');
        } else if (data.type === 'end') {
          finish(ENDED[data.reason] || OTHER);
        }
        return;
      }
      const pcm = new Int16Array(event.data);
      if (!pcm.length || s.next - audio.currentTime > MAX_LAG_S) return;
      const buffer = audio.createBuffer(1, pcm.length, RATE);
      const out = buffer.getChannelData(0);
      for (let i = 0; i < pcm.length; i += 1) out[i] = pcm[i] / 32768;
      const source = audio.createBufferSource();
      source.buffer = buffer;
      source.connect(audio.destination);
      s.next = Math.max(s.next, audio.currentTime + 0.05);
      source.start(s.next);
      s.next += buffer.duration;
    };
    ws.onclose = () => { if (session.current === s) finish(OTHER); };
  };

  if (phase === 'off' && !available && !note) return null;
  return (
    <div className="listen" role="status">
      {phase === 'off' && available && (
        <button type="button" className="btn btn-primary" onClick={listen}>Listen</button>
      )}
      {phase === 'connecting' && <strong>Asking the home device…</strong>}
      {phase === 'live' && (
        <strong>Listening to the home · {Math.floor(left / 60)}:{String(left % 60).padStart(2, '0')} left</strong>
      )}
      {phase !== 'off' && (
        <button type="button" className="btn btn-outline" onClick={() => finish(OTHER)}>Stop listening</button>
      )}
      <span className="muted">
        {note || 'One way: you hear them, they cannot hear you. They see that you can. Not recorded.'}
      </span>
    </div>
  );
}
