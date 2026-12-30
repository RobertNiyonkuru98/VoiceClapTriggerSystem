import { useState, useEffect } from 'react';
import axios from 'axios';
import { PlusCircle, Pencil, QrCode, Trash2 } from 'lucide-react';
import QRCode from 'qrcode';
import DeviceState from '../../components/DeviceState';
import Icon from '../../components/Icon';
import StateNote from '../../components/StateNote';
import { useNavigate } from 'react-router-dom';
import Pagination from '../../components/Pagination';
import usePagination from '../../components/usePagination';
import { useToast } from '../../components/ToastContext';

function EditHouseholdModal({ household, onClose, onSaved }) {
  const [form, setForm] = useState({
    owner_name: household.owner_name,
    address: household.address,
    phone: household.phone,
    sector: household.sector || '',
  });
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');

  const handleSave = async (e) => {
    e.preventDefault();
    setSaving(true);
    setError('');
    try {
      await axios.patch(`/api/admin/households/${household.id}`, form);
      onSaved();
    } catch (err) {
      setError(err.response?.data?.detail || 'Failed to save changes');
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="modal">
      <div className="card" role="dialog" aria-modal="true" aria-labelledby="edit-title">
        <div className="modal-head">
          <h2 id="edit-title">Edit Household</h2>
          <button type="button" className="icon-btn" aria-label="Close" onClick={onClose}><Icon name="state-cancelled" /></button>
        </div>
        <form onSubmit={handleSave} className="form">
          {error && <div className="banner is-error" role="alert"><div className="what"><Icon name="state-failed" />{error}</div></div>}
          <div className="field">
            <label htmlFor="edit-owner_name">Owner Name</label>
            <input id="edit-owner_name" className="input-field" required value={form.owner_name} onChange={e => setForm({ ...form, owner_name: e.target.value })} />
          </div>
          <div className="field">
            <label htmlFor="edit-address">Address</label>
            <input id="edit-address" className="input-field" required value={form.address} onChange={e => setForm({ ...form, address: e.target.value })} />
          </div>
          <div className="field">
            <label htmlFor="edit-phone">Phone Number</label>
            <input id="edit-phone" className="input-field" required value={form.phone} onChange={e => setForm({ ...form, phone: e.target.value })} />
          </div>
          <div className="field">
            <label htmlFor="edit-sector">District and sector</label>
            <input id="edit-sector" className="input-field" maxLength={80} value={form.sector} onChange={e => setForm({ ...form, sector: e.target.value })} />
          </div>
          <button type="submit" className="btn btn-primary" disabled={saving}>
            {saving ? 'Saving…' : 'Save Changes'}
          </button>
        </form>
      </div>
    </div>
  );
}

// For linking the phone app (mobile/). Drawn here in the browser: the code is sent nowhere.
function DeviceCodeModal({ household, onClose }) {
  const [svg, setSvg] = useState('');

  useEffect(() => {
    QRCode.toString(household.device_token, { type: 'svg', margin: 4 }).then(setSvg).catch(() => setSvg(''));
  }, [household.device_token]);

  return (
    <div className="modal">
      <div className="card" role="dialog" aria-modal="true" aria-labelledby="code-title">
        <div className="modal-head">
          <h2 id="code-title">Device code for {household.owner_name}</h2>
          <button type="button" className="icon-btn" aria-label="Close" onClick={onClose}><Icon name="state-cancelled" /></button>
        </div>
        {svg && <img alt="QR code of the device code" style={{ width: '100%' }} src={`data:image/svg+xml,${encodeURIComponent(svg)}`} />}
        <p className="muted">Scan it with the MTEAS Home app. Anyone who has this code can send alerts for this home.</p>
      </div>
    </div>
  );
}

export default function Households() {
  const [households, setHouseholds] = useState([]);
  const [loading, setLoading] = useState(true);
  const [editing, setEditing] = useState(null);
  const [deletingId, setDeletingId] = useState(null);
  const [showing, setShowing] = useState(null);
  const navigate = useNavigate();
  const toast = useToast();
  const { pageItems, paginationProps } = usePagination(households);

  const fetchHouseholds = () => {
    axios.get('/api/admin/households')
      .then(res => setHouseholds(res.data))
      .catch(() => setHouseholds([]))
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    fetchHouseholds();
    const t = setInterval(fetchHouseholds, 30000);   // keep device status fresh
    return () => clearInterval(t);
  }, []);

  const ago = (s) => (s == null ? 'never seen' : s < 90 ? `${s}s ago` : s < 5400 ? `${Math.round(s / 60)} min ago` : `${Math.round(s / 3600)} h ago`);
  const online = households.filter(h => h.status === 'online').length;
  const onBattery = households.filter(h => h.power === 'battery' || h.power === 'battery_low').length;

  const handleDelete = async (id) => {
    if (!window.confirm('Remove this household? Its past events will be kept but unlinked.')) return;
    setDeletingId(id);
    try {
      await axios.delete(`/api/admin/households/${id}`);
      toast.success('Household removed');
      fetchHouseholds();
    } catch (err) {
      toast.error(err.response?.data?.detail || 'Failed to delete household');
    } finally {
      setDeletingId(null);
    }
  };

  const note = loading ? 'Loading households...' : households.length === 0 ? 'No households registered yet.' : null;

  return (
    <div className="page">
      <div className="page-head">
        <div>
          <h1>Registered Households</h1>
          {households.length > 0 && <p className="muted">{online} of {households.length} devices online{onBattery > 0 && `, ${onBattery} on battery`}</p>}
        </div>
        <button type="button" className="btn btn-primary" onClick={() => navigate('/signup/household')}>
          <PlusCircle size={20} aria-hidden="true" /> Add New Household
        </button>
      </div>

      <div className="panel">
        {note ? (
          <>
            <StateNote icon={loading ? 'state-loading' : 'state-empty'}>{note}</StateNote>
            {!loading && (
              <div className="state-note">
                <button type="button" className="btn btn-outline" onClick={() => navigate('/signup/household')}>Register First Device</button>
              </div>
            )}
          </>
        ) : (
          <div className="table-wrap" tabIndex={0} role="region" aria-label="Households">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Owner Name</th>
                  <th>Physical Address</th>
                  <th>Phone Number</th>
                  <th>Map Coordinates</th>
                  <th>Device Token</th>
                  <th>Status</th>
                  <th>Actions</th>
                </tr>
              </thead>
              <tbody>
                {pageItems.map(h => (
                  <tr key={h.id}>
                    <td data-label="Owner Name"><strong>{h.owner_name}</strong></td>
                    <td data-label="Physical Address">{h.address}{h.sector && <div className="muted">{h.sector}</div>}</td>
                    <td data-label="Phone Number" className="num">{h.phone}</td>
                    <td data-label="Map Coordinates" className="num">{h.lat.toFixed(4)}, {h.lng.toFixed(4)}</td>
                    <td data-label="Device Token"><code>{h.device_token}</code></td>
                    <td data-label="Status">
                      <span className={`conn ${h.status === 'online' ? '' : 'conn-down'}`}>
                        <Icon name={h.status === 'online' ? 'link-online' : 'state-saved-offline'} />
                        {h.status === 'online' ? 'Online' : h.status === 'never' ? 'Never seen' : 'Device silent'}
                      </span>
                      {h.seconds_since_seen != null && <div className="muted">{ago(h.seconds_since_seen)}</div>}
                      {h.power && h.power !== 'mains' && <div><DeviceState device={{ power: h.power }} /></div>}
                    </td>
                    <td data-label="Actions">
                      <div className="row">
                        <button type="button" className="btn btn-outline" onClick={() => setShowing(h)} title="Show QR code">
                          <QrCode size={18} aria-hidden="true" /> QR
                        </button>
                        <button type="button" className="btn btn-outline" onClick={() => setEditing(h)} title="Edit">
                          <Pencil size={18} aria-hidden="true" /> Edit
                        </button>
                        <button type="button" className="btn btn-danger" onClick={() => handleDelete(h.id)} disabled={deletingId === h.id} title="Delete">
                          <Trash2 size={18} aria-hidden="true" /> Delete
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        <Pagination {...paginationProps} />
      </div>

      {showing && <DeviceCodeModal household={showing} onClose={() => setShowing(null)} />}

      {editing && (
        <EditHouseholdModal
          household={editing}
          onClose={() => setEditing(null)}
          onSaved={() => { setEditing(null); toast.success('Household updated'); fetchHouseholds(); }}
        />
      )}
    </div>
  );
}
