import { useState } from 'react';
import axios from 'axios';
import { UserPlus, ArrowLeft } from 'lucide-react';
import AuthSign from '../components/AuthSign';
import Icon from '../components/Icon';
import { useNavigate } from 'react-router-dom';
import { useToast } from '../components/ToastContext';

export default function Signup() {
  const navigate = useNavigate();
  const toast = useToast();
  const [form, setForm] = useState({ username: '', password: '', role: 'health_responder' });
  const [error, setError] = useState('');
  const [pending, setPending] = useState(false);
  const [loading, setLoading] = useState(false);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setLoading(true);
    setError('');
    
    try {
      const res = await axios.post('/api/auth/signup/responder', form);
      if (res.data?.status === 'pending') setPending(true);
      else {
        toast.success('Account created. You can now sign in.');
        navigate('/login');
      }
    } catch (err) {
      setError(err.response?.data?.detail || 'Signup failed');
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
          <h1>Responder Signup</h1>
          {pending && <div className="banner is-waiting" role="status"><div className="what"><Icon name="state-received" />Account created. An administrator must approve it before you can sign in.</div></div>}
          {error && <div className="banner is-error" role="alert"><div className="what"><Icon name="state-failed" />{error}</div></div>}
          <form onSubmit={handleSubmit} className="form">
            <div className="field">
              <label htmlFor="username">Username</label>
              <input id="username" type="text" className="input-field" required value={form.username} onChange={e => setForm({...form, username: e.target.value})} />
            </div>
            <div className="field">
              <label htmlFor="password">Password</label>
              <input id="password" type="password" className="input-field" required value={form.password} onChange={e => setForm({...form, password: e.target.value})} />
            </div>
            <div className="field">
              <label htmlFor="role">Role</label>
              <select id="role" className="input-field" value={form.role} onChange={e => setForm({...form, role: e.target.value})}>
                <option value="health_responder">Healthcare Responder</option>
                <option value="fire_responder">Fire Responder</option>
                <option value="police_responder">Police / Danger Responder</option>
              </select>
            </div>
            <button type="submit" className="btn btn-primary btn-lg" disabled={loading}>
              <UserPlus size={20} aria-hidden="true" /> {loading ? 'Creating...' : 'Create Account'}
            </button>
          </form>
          <div className="auth-foot">
            Registering a household IoT device? <br />
            <a href="/signup/household">Device Registration Form</a>
            <br />
            Volunteering near your home? <br />
            <a href="/signup/community">Community first responder</a>
          </div>
        </div>
      </div>
      <div className="credit">© 2026 Tony Robert · MTEAS</div>
    </main>
  );
}
