import { useState, useEffect, useRef } from 'react';
import axios from 'axios';
import { MapPin, Navigation, TrendingUp, Users, X } from 'lucide-react';
import BaseMap from '../../components/BaseMap';
import { useToast } from '../../components/ToastContext';
import { isButton } from '../../components/alertText';

// Single source of truth for category colours: used by the chart bars and legend.
const ALERT_CATEGORIES = [
  { key: 'fire', label: 'Fire', color: 'var(--fire-color)' },
  { key: 'health', label: 'Healthcare', color: 'var(--health-color)' },
  { key: 'police', label: 'Police / Danger', color: 'var(--police-color)' },
];
const DEFAULT_ALERT_COLOR = 'var(--police-color)';
const getAlertColor = (category) => ALERT_CATEGORIES.find(c => c.key === category)?.color ?? DEFAULT_ALERT_COLOR;

function ChartLegend() {
  return (
    <ul aria-label="Chart legend" style={{ display: 'flex', gap: '1rem', flexWrap: 'wrap', listStyle: 'none', padding: 0, margin: '0.75rem 0 0', fontSize: '0.8rem', color: 'var(--text-muted)' }}>
      {ALERT_CATEGORIES.map(c => (
        <li key={c.key} style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
          <span aria-hidden="true" style={{ width: 10, height: 10, borderRadius: 2, background: c.color, display: 'inline-block' }} />
          {c.label}
        </li>
      ))}
    </ul>
  );
}

// Dependency-free stacked bar chart (inline SVG) of per-day alert counts.
function TrendChart({ series, getColor }) {
  if (!series) return <div style={{ color: 'var(--text-muted)', fontSize: '0.9rem' }}>Loading…</div>;
  const W = 420, H = 140, PAD_B = 18, PAD_T = 14;
  const max = Math.max(1, ...series.map(p => p.count));
  const slot = W / series.length;
  const barW = slot * 0.7;
  const plotH = H - PAD_B - PAD_T;
  return (
    <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label="Alerts per day" style={{ width: '100%', height: 'auto' }}>
      <line x1="0" x2={W} y1={H - PAD_B} y2={H - PAD_B} stroke="var(--border-color)" />
      {series.map((p, i) => {
        const x = i * slot + (slot - barW) / 2;
        let y = H - PAD_B;
        return (
          <g key={p.date}>
            <title>{`${p.date}: ${p.count} alert${p.count === 1 ? '' : 's'}`}</title>
            {Object.entries(p.by_category).map(([cat, n]) => {
              const h = (n / max) * plotH;
              y -= h;
              return <rect key={cat} x={x} y={y} width={barW} height={h} rx="2" fill={getColor(cat)} />;
            })}
            {p.count > 0 && (
              <text x={x + barW / 2} y={y - 3} textAnchor="middle" fontSize="9" fill="var(--text-muted)">{p.count}</text>
            )}
            {(i === 0 || i === series.length - 1) && (
              <text x={x + barW / 2} y={H - 4} textAnchor={i === 0 ? 'start' : 'end'} fontSize="9" fill="var(--text-muted)">
                {p.date.slice(5)}
              </text>
            )}
          </g>
        );
      })}
    </svg>
  );
}

export default function Overview() {
  const [stats, setStats] = useState(null);
  const [activeAlerts, setActiveAlerts] = useState([]);
  const [selectedIncident, setSelectedIncident] = useState(null);
  const [trend, setTrend] = useState(null);
  const [workload, setWorkload] = useState(null);
  const toast = useToast();
  const closeRef = useRef(null);

  // Move focus into the incident drawer when it opens; Escape closes it.
  useEffect(() => {
    if (!selectedIncident) return undefined;
    closeRef.current?.focus();
    const onKey = (e) => { if (e.key === 'Escape') setSelectedIncident(null); };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [selectedIncident]);

  useEffect(() => {
    let warned = false;
    const onLoadError = () => {
      if (!warned) { warned = true; toast.error('Some dashboard data failed to load'); }
    };
    // Fetch stats
    axios.get('/api/events/stats')
      .then(res => setStats(res.data))
      .catch(onLoadError);

    // Fetch active alerts for map
    axios.get('/api/events?outcome=activated&limit=50')
      .then(res => setActiveAlerts(res.data))
      .catch(onLoadError);

    axios.get('/api/admin/analytics/trend?days=14')
      .then(res => setTrend(res.data))
      .catch(onLoadError);

    axios.get('/api/admin/analytics/workload')
      .then(res => setWorkload(res.data))
      .catch(onLoadError);
  }, []); // eslint-disable-line

  const fmtSecs = (v) => (v != null ? `${v}s` : '—');
  const pending = stats?.pending || 0;

  const facts = [
    { label: 'Active / pending', value: pending, color: pending > 0 ? 'var(--color-amber)' : undefined },
    { label: 'Responded', value: stats?.responded || 0 },
    { label: 'False alarms', value: stats?.false_alarm || 0 },
    { label: 'Incidents logged', value: stats?.total || 0 },
    { label: 'Avg. response', value: fmtSecs(stats?.avg_response_seconds), note: 'SRS target ≤ 8s' },
  ];

  const mapMarkers = activeAlerts.filter(a => a.location).map(a => ({
    id: a.id,
    lat: a.location.lat,
    lng: a.location.lng,
    type: a.category,
    label: `Incident #${a.id}`,
    sublabel: a.location.owner_name,
    meta: {
      Address: a.location.address,
      Phone: a.location.phone,
      'Clap Count': a.clap_count,
      Dispatched: new Date(a.created_at).toLocaleTimeString()
    }
  }));

  return (
    <div className="animate-slide-in">
      <div className="eyebrow">Overview</div>
      <h1 style={{ margin: '4px 0 var(--space-6)' }}>Operations</h1>

      {/* Facts strip */}
      <div className="card" style={{ display: 'flex', flexWrap: 'wrap', marginBottom: 'var(--space-7)', padding: 0 }}>
        {facts.map((f, i) => (
          <div key={f.label} style={{ flex: '1 1 160px', padding: 'var(--space-6) var(--space-7)', borderLeft: i === 0 ? 'none' : '1px solid var(--color-rule)' }}>
            <div className="eyebrow">{f.label}</div>
            <div style={{ fontFamily: 'var(--font-display)', fontSize: 26, lineHeight: 1.2, color: f.color || 'var(--color-ink)' }}>{f.value}</div>
            {f.note && <div className="mono" style={{ fontSize: 10, color: 'var(--color-muted)' }}>{f.note}</div>}
          </div>
        ))}
      </div>

      {/* Analytics: 14-day trend + responder workload */}
      <div style={{ display: 'flex', gap: 'var(--space-7)', flexWrap: 'wrap', marginBottom: 'var(--space-7)' }}>
        <div className="card" style={{ flex: '1 1 380px' }}>
          <h3 style={{ marginBottom: 'var(--space-5)', display: 'flex', alignItems: 'center', gap: '0.5rem', fontSize: 19 }}>
            <TrendingUp size={18} color="var(--color-action)" /> Alerts per Day (last {trend?.days ?? 14} days)
          </h3>
          <TrendChart series={trend?.series} getColor={getAlertColor} />
          <ChartLegend />
        </div>

        <div className="card" style={{ flex: '1 1 380px' }}>
          <h3 style={{ marginBottom: 'var(--space-5)', display: 'flex', alignItems: 'center', gap: '0.5rem', fontSize: 19 }}>
            <Users size={18} color="var(--color-action)" /> Responder Workload
          </h3>
          {workload && workload.length > 0 ? (
            <table className="data-table">
              <thead>
                <tr>
                  <th>Responder</th>
                  <th>Acknowledged</th>
                  <th>Resolved</th>
                  <th>Median</th>
                  <th>Mean</th>
                </tr>
              </thead>
              <tbody>
                {workload.map(w => (
                  <tr key={w.responder}>
                    <td>{w.responder}</td>
                    <td>{w.acknowledged}</td>
                    <td>{w.resolved}</td>
                    <td className="mono">{fmtSecs(w.median_response_seconds)}</td>
                    <td className="mono">{fmtSecs(w.mean_response_seconds)}</td>
                  </tr>
                ))}
              </tbody>
              <caption style={{ captionSide: 'bottom', textAlign: 'left', paddingTop: 'var(--space-3)', fontSize: 10, color: 'var(--color-muted)' }}>
                End of · {workload.length} of {workload.length}
              </caption>
            </table>
          ) : (
            <div style={{ color: 'var(--color-muted)', fontSize: 12 }}>
              {workload ? 'No acknowledged alerts yet.' : 'Loading…'}
            </div>
          )}
        </div>
      </div>

      {/* Framed map card; the incident context opens as a slide-over drawer */}
      <div className="card" style={{ padding: 0, overflow: 'hidden', position: 'relative', height: 380, display: 'flex', flexDirection: 'column' }}>
        <div style={{ padding: 'var(--space-5) var(--space-7)', borderBottom: '1px solid var(--color-rule)', background: 'var(--color-tint)' }}>
          <h3 style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', fontSize: 19 }}>
            <MapPin size={18} color="var(--color-action)" /> Active Incident Geolocation
          </h3>
          <div style={{ fontSize: 11, color: 'var(--color-muted)', marginTop: 2 }}>Select a marker to open the incident details.</div>
        </div>
        <div style={{ flex: 1, position: 'relative' }}>
          <BaseMap
            markers={mapMarkers}
            heatmapPoints={mapMarkers.map(m => [m.lat, m.lng, 1.0])}
            triangulate={true}
            onMarkerClick={(m) => setSelectedIncident(activeAlerts.find(a => a.id === m.id))}
          />
          {mapMarkers.length === 0 && (
            <div style={{ position: 'absolute', left: 'var(--space-6)', bottom: 'var(--space-6)', zIndex: 500, padding: 'var(--space-3) var(--space-5)', background: 'var(--color-tile)', border: '1px solid var(--color-rule)', borderRadius: 'var(--radius-control)', fontSize: 11, color: 'var(--color-muted)' }}>
              No active incidents with a location.
            </div>
          )}
        </div>

        {selectedIncident && (
          <aside aria-label="Incident dispatch context" className="animate-slide-in"
            style={{ position: 'absolute', top: 0, right: 0, bottom: 0, width: 320, maxWidth: '100%', zIndex: 1000, background: 'var(--color-tile)', borderLeft: '1px solid var(--color-rule)', padding: 'var(--space-6)', overflowY: 'auto' }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', marginBottom: 'var(--space-4)' }}>
              <div>
                <div className="eyebrow">Incident #{selectedIncident.id}</div>
                <h4 style={{ color: getAlertColor(selectedIncident.category), textTransform: 'uppercase', fontSize: 19 }}>
                  {selectedIncident.category} dispatch
                </h4>
              </div>
              <button type="button" ref={closeRef} className="btn btn-outline" aria-label="Close incident details" onClick={() => setSelectedIncident(null)} style={{ padding: '4px 8px' }}>
                <X size={14} />
              </button>
            </div>
            <div style={{ fontSize: 12, marginBottom: 'var(--space-3)' }}>
              <strong>Resident:</strong> {selectedIncident.location?.owner_name || 'Unknown'}
            </div>
            <div style={{ fontSize: 12, marginBottom: 'var(--space-3)', display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: '0.5rem' }}>
              <span><strong>Address:</strong> {selectedIncident.location?.address || 'Coordinates only'}</span>
              {selectedIncident.location && (
                <a
                  href={`https://www.google.com/maps/dir/?api=1&destination=${selectedIncident.location.lat},${selectedIncident.location.lng}`}
                  target="_blank" rel="noopener noreferrer"
                  style={{ display: 'flex', alignItems: 'center', gap: 4, color: 'var(--color-action)', fontSize: 11, whiteSpace: 'nowrap' }}
                >
                  <Navigation size={13} /> Directions
                </a>
              )}
            </div>
            <div style={{ fontSize: 12, marginBottom: 'var(--space-3)' }}>
              <strong>Phone:</strong> <span className="mono">{selectedIncident.location?.phone || 'N/A'}</span>
            </div>
            {selectedIncident.modifier_phrase && (
              <div style={{ fontSize: 12, marginBottom: 'var(--space-3)' }}>
                <strong>Reported:</strong> "{selectedIncident.modifier_phrase}"
              </div>
            )}
            <div style={{ fontSize: 11, color: 'var(--color-muted)', marginTop: 'var(--space-5)', fontStyle: 'italic', padding: 'var(--space-5)', background: 'var(--color-tint)', borderRadius: 'var(--radius-control)', border: '1px solid var(--color-rule)' }}>
              {selectedIncident.dispatch_text || (isButton(selectedIncident) ? 'Button pressed' : `Emergency keyword triggered: "${selectedIncident.keyword}"`)}
            </div>
          </aside>
        )}
      </div>
    </div>
  );
}
