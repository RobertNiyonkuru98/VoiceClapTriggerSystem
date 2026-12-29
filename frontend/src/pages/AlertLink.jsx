// The page behind the private link a trusted person or community first responder gets.
// No login. The token is after "#", so it is never sent to a web server with the page.
import { useCallback, useEffect, useState } from 'react';
import axios from 'axios';
import Icon from '../components/Icon';
import { clockTime } from './responder/cadText';

const POLL_MS = 10000;
const readToken = () => window.location.hash.slice(1);

const HEAD = {
  open: { cls: 'is-waiting', icon: 'state-received' },
  accepted: { cls: 'is-coming', icon: 'state-accepted' },
  closed: { cls: '', icon: 'state-closed', title: 'This alert is closed.' },
  false_alarm: { cls: '', icon: 'state-false-alarm', title: 'Marked as a false alarm.' },
};

export default function AlertLink() {
  const [token, setToken] = useState(readToken);
  const [page, setPage] = useState(null);
  const [problem, setProblem] = useState(''); // '' | 'gone' | 'busy' | 'offline'
  const [sending, setSending] = useState(false);

  const failed = useCallback((err) => {
    const status = err.response?.status;
    if (status === 404 || status === 422) {
      setPage(null);
      setProblem('gone');
    } else if (status !== 409) setProblem(status === 429 ? 'busy' : 'offline');
  }, []);

  const load = useCallback(
    () => axios.post('/api/link/view', { token })
      .then((res) => { setPage(res.data); setProblem(''); })
      .catch(failed),
    [token, failed],
  );

  useEffect(() => {
    const changed = () => { setPage(null); setProblem(''); setToken(readToken()); };
    window.addEventListener('hashchange', changed);
    return () => window.removeEventListener('hashchange', changed);
  }, []);

  useEffect(() => {
    load();
    const timer = setInterval(load, POLL_MS);
    return () => clearInterval(timer);
  }, [load]);

  const answer = async (response) => {
    setSending(true);
    try {
      setPage((await axios.post('/api/link/respond', { token, response })).data);
      setProblem('');
    } catch (err) {
      failed(err);
      load();
    } finally {
      setSending(false);
    }
  };

  const live = page && (page.status === 'open' || page.status === 'accepted');
  const head = page && (HEAD[page.status] || HEAD.closed);

  return (
    <main className="auth">
      <div className="card auth-card">
        <div className="auth-body">
          {problem === 'gone' && <h1>This link is not valid or has expired.</h1>}
          {(problem === 'offline' || problem === 'busy') && (
            <div className="banner is-lost" role="alert">
              <div className="what">
                <Icon name="state-saved-offline" />
                {problem === 'busy' ? 'Too many tries. Wait a minute.' : 'Cannot reach the server. Trying again…'}
              </div>
            </div>
          )}
          {!page && !problem && <p role="status">Loading…</p>}
          {page && (
            <>
              <div className={`banner link-head ${head.cls}`} role="status">
                <Icon name={head.icon} />
                <h1>{!live ? head.title : page.door ? `Door opened while watched: ${page.who}` : `${page.who} needs help`}</h1>
              </div>
              <p>
                {page.you}, you are told because {page.kind === 'volunteer'
                  ? 'you are a community first responder in this sector.'
                  : 'this home chose you as someone they trust.'}
              </p>
              {page.door && <p><strong>A door sensor raised this, not a person. It may not be a break-in.</strong></p>}
              <p className="muted">Alert raised at {clockTime(page.raised_at)}.</p>
              {page.status === 'accepted' && <p><strong>A responder accepted. Help is on the way.</strong></p>}
              {live && (
                <>
                  {page.address
                    ? <p className="link-address"><Icon name="place-home" />{page.address}</p>
                    : <p className="muted">The address is not shared with you.</p>}
                  <button type="button" className="btn btn-primary link-go" aria-pressed={page.response === 'going'} disabled={sending} onClick={() => answer('going')}>
                    I&apos;m going
                  </button>
                  <button type="button" className="btn btn-outline btn-lg" aria-pressed={page.response === 'cant'} disabled={sending} onClick={() => answer('cant')}>
                    I can&apos;t
                  </button>
                  <p role="status">
                    {page.response === 'going' && <strong>You said you are going. The home and the responders can see it.</strong>}
                    {page.response === 'cant' && <strong>You said you cannot go.</strong>}
                  </p>
                </>
              )}
            </>
          )}
          <p className="muted">
            This is not an official emergency service. If someone is in danger, call the emergency services.
          </p>
        </div>
      </div>
    </main>
  );
}
