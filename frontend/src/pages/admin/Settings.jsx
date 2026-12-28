import { useState, useEffect } from 'react';
import axios from 'axios';
import { Users, Plus, ShieldCheck, ShieldOff, Settings2, Trash2, Database } from 'lucide-react';
import { useToast } from '../../components/ToastContext';
import Icon from '../../components/Icon';
import ServiceSign from '../../components/ServiceSign';
import StateNote from '../../components/StateNote';

// ── Helper ──────────────────────────────────────────────────────────────────
const ROLE_LABELS = {
  admin:            { label: 'Administrator' },
  health_responder: { label: 'Health / Medical', service: 'health' },
  fire_responder:   { label: 'Fire Responder',   service: 'fire' },
  police_responder: { label: 'Police / Security', service: 'police' },
};

function RoleBadge({ role }) {
  const cfg = ROLE_LABELS[role] || { label: role };
  return (
    <span className="sign">
      {cfg.service && <ServiceSign category={cfg.service} />}
      {cfg.label}
    </span>
  );
}

// ── Sub-sections ────────────────────────────────────────────────────────────

function AccountsSection() {
  const [users, setUsers] = useState([]);
  const [loading, setLoading] = useState(true);
  const [showModal, setShowModal] = useState(false);
  const [form, setForm] = useState({ username: '', password: '', role: 'health_responder' });
  const [creating, setCreating] = useState(false);
  const [msg, setMsg] = useState('');
  const toast = useToast();

  const fetchUsers = () => {
    axios.get('/api/admin/users').then(r => setUsers(r.data)).finally(() => setLoading(false));
  };

  useEffect(() => { fetchUsers(); }, []);

  const handleCreate = async (e) => {
    e.preventDefault();
    setCreating(true);
    try {
      await axios.post('/api/admin/users', form);
      setMsg('Account created successfully!');
      setShowModal(false);
      setForm({ username: '', password: '', role: 'health_responder' });
      fetchUsers();
    } catch (err) {
      setMsg(err.response?.data?.detail || 'Failed to create account');
    } finally { setCreating(false); }
  };

  const toggleActive = async (id) => {
    try {
      await axios.patch(`/api/admin/users/${id}`);
      fetchUsers();
    } catch (err) {
      toast.error(err.response?.data?.detail || 'Failed to update account');
    }
  };

  return (
    <section className="page">
      <div className="page-head">
        <h2><Users size={24} aria-hidden="true" /> Responder Accounts</h2>
        <button type="button" className="btn btn-primary" onClick={() => setShowModal(true)}>
          <Plus size={20} aria-hidden="true" /> New Account
        </button>
      </div>

      {msg && <div className="banner" role="status"><div className="what">{msg}</div></div>}

      {loading ? <StateNote icon="state-loading">Loading accounts…</StateNote> : (
        <div className="table-wrap" tabIndex={0} role="region" aria-label="Accounts">
          <table className="data-table">
            <thead>
              <tr>
                <th>Username</th>
                <th>Role</th>
                <th>Status</th>
                <th>Created</th>
                <th>Actions</th>
              </tr>
            </thead>
            <tbody>
              {users.map(u => (
                <tr key={u.id}>
                  <td data-label="Username"><strong>{u.username}</strong></td>
                  <td data-label="Role"><RoleBadge role={u.role} /></td>
                  <td data-label="Status">
                    <span className="sign">
                      {u.is_active ? <ShieldCheck size={20} aria-hidden="true" /> : <ShieldOff size={20} aria-hidden="true" />}
                      {u.is_active ? 'Active' : 'Inactive'}
                    </span>
                  </td>
                  <td data-label="Created">{u.created_at ? new Date(u.created_at).toLocaleDateString() : '—'}</td>
                  <td data-label="Actions">
                    {u.username !== 'admin' && (
                      <button
                        type="button"
                        onClick={() => toggleActive(u.id)}
                        className={u.is_active ? 'btn btn-danger' : 'btn btn-outline'}
                        title={u.is_active ? 'Deactivate' : 'Reactivate'}
                      >
                        {u.is_active ? <ShieldOff size={18} aria-hidden="true" /> : <ShieldCheck size={18} aria-hidden="true" />}
                        {u.is_active ? 'Deactivate' : 'Reactivate'}
                      </button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {/* Create Account Modal */}
      {showModal && (
        <div className="modal">
          <div className="card" role="dialog" aria-modal="true" aria-labelledby="new-account-title">
            <div className="modal-head">
              <h2 id="new-account-title">Create New Account</h2>
              <button type="button" className="icon-btn" aria-label="Close" onClick={() => setShowModal(false)}><Icon name="state-cancelled" /></button>
            </div>
            <form onSubmit={handleCreate} className="form">
              <div className="field">
                <label htmlFor="new-username">Username</label>
                <input id="new-username" className="input-field" required value={form.username} onChange={e => setForm({...form, username: e.target.value})} />
              </div>
              <div className="field">
                <label htmlFor="new-password">Password</label>
                <input id="new-password" className="input-field" type="password" required value={form.password} onChange={e => setForm({...form, password: e.target.value})} />
              </div>
              <div className="field">
                <label htmlFor="new-role">Role</label>
                <select id="new-role" className="input-field" value={form.role} onChange={e => setForm({...form, role: e.target.value})}>
                  <option value="health_responder">Health / Medical Responder</option>
                  <option value="fire_responder">Fire Responder</option>
                  <option value="police_responder">Police / Security Responder</option>
                  <option value="admin">Administrator</option>
                </select>
              </div>
              <button type="submit" className="btn btn-primary" disabled={creating}>
                {creating ? 'Creating…' : 'Create Account'}
              </button>
            </form>
          </div>
        </div>
      )}
    </section>
  );
}

function ConfigSection() {
  const [config, setConfig] = useState(null);
  useEffect(() => {
    axios.get('/api/admin/config').then(r => setConfig(r.data)).catch(() => {});
  }, []);

  const rows = config ? [
    ['App Version',    config.app_version],
    ['Database',       config.database_url],
    ['CORS Origins',   config.cors_origins?.join(', ')],
    ['JWT Algorithm',  config.jwt_algorithm],
    ['Environment',    config.environment],
    ['Server Time',    config.server_time_utc ? new Date(config.server_time_utc).toLocaleString() : '—'],
  ] : [];

  return (
    <section className="page">
      <h2><Database size={24} aria-hidden="true" /> Backend Configuration</h2>
      <dl className="definitions panel">
        {rows.map(([k, v]) => (
          <div key={k}>
            <dt>{k}</dt>
            <dd>{v || '—'}</dd>
          </div>
        ))}
      </dl>
    </section>
  );
}

function DangerSection() {
  const [confirm, setConfirm] = useState('');
  const [busy, setBusy] = useState(null); // 'events' | 'households' | null
  const [msg, setMsg] = useState(null); // { ok, text }
  const unlocked = confirm === 'CONFIRM';

  const run = async (action, url, label) => {
    setBusy(action);
    setMsg(null);
    try {
      const res = await axios.post(url);
      setMsg({ ok: true, text: `${label}: ${res.data.deleted_count} record(s) removed.` });
      setConfirm('');
    } catch (err) {
      setMsg({ ok: false, text: err.response?.data?.detail || 'Action failed' });
    } finally {
      setBusy(null);
    }
  };

  return (
    <section className="page">
      <h2><Trash2 size={24} aria-hidden="true" /> Danger Zone</h2>
      <p id="danger-help">
        These actions are <strong>irreversible</strong>. They are intended for system administrators managing the live database. Type <code>CONFIRM</code> to enable the buttons.
      </p>
      {msg && (
        <div className={`banner ${msg.ok ? 'is-ok' : 'is-error'}`} role="status">
          <div className="what"><Icon name={msg.ok ? 'state-accepted' : 'state-failed'} />{msg.text}</div>
        </div>
      )}
      <input
        className="input-field search" placeholder='Type "CONFIRM" to unlock' aria-label="Type CONFIRM to unlock" aria-describedby="danger-help"
        value={confirm} onChange={e => setConfirm(e.target.value)}
      />
      <div className="row">
          <button
            type="button"
            className="btn btn-danger"
            disabled={!unlocked || busy !== null}
            onClick={() => { if (window.confirm('Permanently delete ALL event logs?')) run('events', '/api/admin/reset-events', 'Event logs reset'); }}
            title="Wipe all event logs from the database"
          >
            <Trash2 size={18} aria-hidden="true" /> {busy === 'events' ? 'Resetting…' : 'Reset All Event Logs'}
          </button>
          <button
            type="button"
            className="btn btn-danger"
            disabled={!unlocked || busy !== null}
            onClick={() => { if (window.confirm('Permanently delete ALL registered households?')) run('households', '/api/admin/wipe-households', 'Households wiped'); }}
            title="Remove all registered household devices"
          >
            <Trash2 size={18} aria-hidden="true" /> {busy === 'households' ? 'Wiping…' : 'Wipe All Households'}
          </button>
      </div>
    </section>
  );
}

// ── Main Page ────────────────────────────────────────────────────────────────
const TABS = [
  { id: 'accounts', label: 'Accounts',     Icon: Users },
  { id: 'config',   label: 'Configuration', Icon: Settings2 },
  { id: 'danger',   label: 'Danger Zone',   Icon: Trash2 },
];

export default function Settings() {
  const [tab, setTab] = useState('accounts');

  return (
    <div className="page">
      <h1>System Settings</h1>
      <p className="muted">Manage responder accounts, view backend config, and perform system maintenance.</p>

      {/* Tab bar */}
      <div className="tabs">
        {TABS.map(({ id, label, Icon: TabIcon }) => (
          <button key={id} type="button" className="btn btn-outline" aria-pressed={tab === id} onClick={() => setTab(id)}>
            <TabIcon size={18} aria-hidden="true" /> {label}
          </button>
        ))}
      </div>

      <div className="card">
        {tab === 'accounts' && <AccountsSection />}
        {tab === 'config'   && <ConfigSection />}
        {tab === 'danger'   && <DangerSection />}
      </div>
    </div>
  );
}
