import { useState } from 'react';
import axios from 'axios';
import { LogIn } from 'lucide-react';
import AuthSign from '../components/AuthSign';
import Icon from '../components/Icon';

export default function Login({ setUser }) {
  const [form, setForm] = useState({ username: '', password: '' });
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setLoading(true);
    setError('');
    
    try {
      const formData = new URLSearchParams();
      formData.append('username', form.username);
      formData.append('password', form.password);
      
      const res = await axios.post('/api/auth/login', formData);
      localStorage.setItem('token', res.data.access_token);
      axios.defaults.headers.common['Authorization'] = `Bearer ${res.data.access_token}`;
      
      setUser(res.data);
    } catch (err) {
      setError(err.response ? err.response.data?.detail || 'Login failed'
        : 'Cannot reach the server. Check the connection and try again.');
    } finally {
      setLoading(false);
    }
  };

  return (
    <main className="auth">
      <div className="card auth-card">
        <AuthSign />
        <div className="auth-body">
          <h1>Responder / Admin Login</h1>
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
            <button type="submit" className="btn btn-primary btn-lg" disabled={loading}>
              <LogIn size={20} aria-hidden="true" /> {loading ? 'Logging in...' : 'Sign In'}
            </button>
          </form>
          <div className="auth-foot">Need an account? <a href="/signup">Sign up here</a></div>
        </div>
      </div>
      <div className="credit">© 2026 Tony Robert · MTEAS</div>
    </main>
  );
}
