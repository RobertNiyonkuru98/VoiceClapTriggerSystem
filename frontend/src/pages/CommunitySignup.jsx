import { useState } from 'react';
import axios from 'axios';
import { ArrowLeft } from 'lucide-react';
import AuthSign from '../components/AuthSign';
import Icon from '../components/Icon';

const FIELDS = [
  ['name', 'Name', 'text', 'name', 60],
  ['phone', 'Phone number', 'tel', 'tel', 30],
  ['sector', 'District and sector (for example: Gasabo, Remera)', 'text', 'off', 80],
];

export default function CommunitySignup() {
  const [form, setForm] = useState({ name: '', phone: '', sector: '' });
  const [agreed, setAgreed] = useState(false);
  const [done, setDone] = useState(false);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);

  const submit = async (e) => {
    e.preventDefault();
    setLoading(true);
    setError('');
    try {
      await axios.post('/api/community/signup', form);
      setDone(true);
    } catch (err) {
      const detail = err.response?.data?.detail;
      setError(Array.isArray(detail) ? detail[0].msg.replace('Value error, ', '') : detail || 'Could not send your request');
    } finally {
      setLoading(false);
    }
  };

  return (
    <main className="auth">
      <div className="card auth-card">
        <AuthSign />
        <div className="auth-body">
          <a href="/login" className="back"><ArrowLeft size={18} aria-hidden="true" /> Back to Login</a>
          <h1>Community first responder</h1>
          {done ? (
            <div className="banner is-waiting" role="status">
              <div className="what"><Icon name="state-received" />Request sent. You receive nothing until an administrator approves you.</div>
            </div>
          ) : (
            <>
              <p>A volunteer who is told about health alerts in their sector. You are not an official emergency service.</p>
              {error && <div className="banner is-error" role="alert"><div className="what"><Icon name="state-failed" />{error}</div></div>}
              <form onSubmit={submit} className="form">
                {FIELDS.map(([key, label, type, autoComplete, maxLength]) => (
                  <div className="field" key={key}>
                    <label htmlFor={key}>{label}</label>
                    <input id={key} type={type} autoComplete={autoComplete} maxLength={maxLength} required className="input-field" value={form[key]} onChange={(e) => setForm({ ...form, [key]: e.target.value })} />
                  </div>
                ))}
                <label className="row">
                  <input type="checkbox" required checked={agreed} onChange={(e) => setAgreed(e.target.checked)} />
                  <span>Keep my name and phone for this. A home I go to sees my name. I keep what I learn there private.</span>
                </label>
                <button type="submit" className="btn btn-primary btn-lg" disabled={loading}>
                  {loading ? 'Sending…' : 'Ask to join'}
                </button>
              </form>
            </>
          )}
        </div>
      </div>
    </main>
  );
}
