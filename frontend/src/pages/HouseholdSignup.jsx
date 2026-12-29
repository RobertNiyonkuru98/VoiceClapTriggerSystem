import { useState, useEffect } from 'react';
import axios from 'axios';
import { Copy, ArrowLeft } from 'lucide-react';
import AuthSign from '../components/AuthSign';
import Icon from '../components/Icon';
import { iconMarkup } from '../components/iconMarkup';
import { MapContainer, TileLayer, Marker, useMapEvents, useMap } from 'react-leaflet';
import L from 'leaflet';
import { useToast } from '../components/ToastContext';

const HOME_PIN = L.divIcon({
  html: `<div class="pin pin-home">${iconMarkup('place-home')}</div>`,
  className: '',
  iconSize: [48, 48],
  iconAnchor: [24, 24],
});

function LocationPicker({ position, setPosition }) {
  useMapEvents({ click(e) { setPosition(e.latlng); } });
  return position === null ? null : <Marker position={position} icon={HOME_PIN} />;
}

function MapUpdater({ position }) {
  const map = useMap();
  useEffect(() => {
    if (position) map.setView([position.lat, position.lng], 15);
  }, [position, map]);
  return null;
}

export default function HouseholdSignup() {
  const [form, setForm] = useState({ owner_name: '', address: '', phone: '', sector: '' });
  const [position, setPosition] = useState(null); // {lat, lng}
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState(null);
  const toast = useToast();

  useEffect(() => {
    // Try to get browser location initially
    if ("geolocation" in navigator) {
      navigator.geolocation.getCurrentPosition(
        pos => setPosition({ lat: pos.coords.latitude, lng: pos.coords.longitude }),
        err => console.log("Geolocation error:", err)
      );
    }
  }, []);

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (!position) {
      setError("Please pick a location on the map.");
      return;
    }
    setLoading(true);
    setError('');
    
    try {
      const res = await axios.post('/api/auth/signup/household', {
        ...form,
        lat: position.lat,
        lng: position.lng
      });
      setResult(res.data);
      toast.success('Household registered');
    } catch (err) {
      const status = err.response?.status;
      if (status === 401) {
        setError('Registering a household requires an administrator. Please log in as an admin first, then try again.');
      } else if (status === 403) {
        setError('Your account is not allowed to register households. Only administrators can.');
      } else {
        setError(err.response?.data?.detail || 'Registration failed');
      }
    } finally {
      setLoading(false);
    }
  };

  if (result) {
    return (
      <main className="auth">
        <div className="card auth-card">
          <AuthSign />
          <div className="auth-body">
            <h1>Registration Successful</h1>
            <p>Household for <b>{result.owner_name}</b> has been registered.</p>
            <div className="field">
              <strong>Device Registration Token:</strong>
              <div className="row">
                <code className="token">{result.device_token}</code>
                <button type="button" className="btn btn-outline" onClick={() => navigator.clipboard.writeText(result.device_token)}>
                  <Copy size={18} aria-hidden="true" /> Copy
                </button>
              </div>
            </div>
            <p className="muted">
              Enter this token in the Settings tab of the MTEAS Desktop application to link the device to this household.
            </p>
            <a href="/login" className="btn btn-primary">Go to Dashboard</a>
          </div>
        </div>
        <div className="credit">© 2026 Tony Robert · MTEAS</div>
      </main>
    );
  }

  return (
    <main className="auth">
      <div className="card auth-card is-wide">
        <AuthSign />
        <div className="auth-body">
          <a href="/login" className="back"><ArrowLeft size={18} aria-hidden="true" /> Back to Login</a>
          <h1>Register Household Device</h1>
          {error && <div className="banner is-error" role="alert"><div className="what"><Icon name="state-failed" />{error}</div></div>}
          <form onSubmit={handleSubmit} className="form">
            <div className="pair">
            <div className="field">
              <label htmlFor="owner_name">Owner Name</label>
              <input id="owner_name" type="text" className="input-field" required value={form.owner_name} onChange={e => setForm({...form, owner_name: e.target.value})} />
            </div>
            <div className="field">
              <label htmlFor="phone">Phone Number</label>
              <input id="phone" type="text" className="input-field" required value={form.phone} onChange={e => setForm({...form, phone: e.target.value})} />
            </div>
            </div>
            <div className="field">
              <label htmlFor="address">Physical Address</label>
              <input id="address" type="text" className="input-field" required value={form.address} onChange={e => setForm({...form, address: e.target.value})} />
            </div>
            <div className="field">
              <label htmlFor="sector">District and sector (optional)</label>
              <input id="sector" type="text" className="input-field" maxLength={80} placeholder="Gasabo, Remera" value={form.sector} onChange={e => setForm({...form, sector: e.target.value})} />
            </div>
            <div className="field">
              <strong>Map Location (Click to set pin)</strong>
              <div className="picker">
                <MapContainer center={[-1.9441, 30.0619]} zoom={13} style={{ height: '100%', width: '100%' }}>
                  <TileLayer url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png" />
                  <LocationPicker position={position} setPosition={setPosition} />
                  <MapUpdater position={position} />
                </MapContainer>
              </div>
              {position && <div>Selected: {position.lat.toFixed(5)}, {position.lng.toFixed(5)}</div>}
            </div>
            <button type="submit" className="btn btn-primary btn-lg" disabled={loading}>
              {loading ? 'Registering...' : 'Register Household & Generate Token'}
            </button>
          </form>
        </div>
      </div>
      <div className="credit">© 2026 Tony Robert · MTEAS</div>
    </main>
  );
}
