import { useState, useEffect } from 'react';
import axios from 'axios';
import { Activity, ShieldAlert, CheckCircle, MapPin, Info, Clock, Navigation, TrendingUp, Users } from 'lucide-react';
import BaseMap from '../../components/BaseMap';
import { useToast } from '../../components/ToastContext';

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

  return (
    <div className="animate-slide-in">
      <h1 style={{ marginBottom: '2rem' }}>System Overview</h1>
      
      {/* Metric Cards */}
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(240px, 1fr))', gap: '1.5rem', marginBottom: '2rem' }}>
        <div className="card" style={{ display: 'flex', alignItems: 'center', gap: '1rem' }}>
          <div style={{ padding: '1rem', background: 'rgba(239, 68, 68, 0.1)', borderRadius: '12px', color: 'var(--fire-color)' }}>
            <Activity size={28} />
          </div>
          <div>
            <div style={{ color: 'var(--text-muted)', fontSize: '0.9rem' }}>Active / Pending Alerts</div>
            <div style={{ fontSize: '1.8rem', fontWeight: 700 }}>{stats?.pending || 0}</div>
          </div>
        </div>

        <div className="card" style={{ display: 'flex', alignItems: 'center', gap: '1rem' }}>
          <div style={{ padding: '1rem', background: 'rgba(16, 185, 129, 0.1)', borderRadius: '12px', color: 'var(--health-color)' }}>
            <CheckCircle size={28} />
          </div>
          <div>
            <div style={{ color: 'var(--text-muted)', fontSize: '0.9rem' }}>Responded Events</div>
            <div style={{ fontSize: '1.8rem', fontWeight: 700 }}>{stats?.responded || 0}</div>
          </div>
        </div>

        <div className="card" style={{ display: 'flex', alignItems: 'center', gap: '1rem' }}>
          <div style={{ padding: '1rem', background: 'rgba(234, 179, 8, 0.1)', borderRadius: '12px', color: 'var(--brand-color)' }}>
            <ShieldAlert size={28} />
          </div>
          <div>
            <div style={{ color: 'var(--text-muted)', fontSize: '0.9rem' }}>Total Incidents Logged</div>
            <div style={{ fontSize: '1.8rem', fontWeight: 700 }}>{stats?.total || 0}</div>
          </div>
        </div>

        <div className="card" style={{ display: 'flex', alignItems: 'center', gap: '1rem' }}>
          <div style={{ padding: '1rem', background: 'rgba(59, 130, 246, 0.1)', borderRadius: '12px', color: 'var(--police-color)' }}>
            <Clock size={28} />
          </div>
          <div>
            <div style={{ color: 'var(--text-muted)', fontSize: '0.9rem' }}>Avg. Response Time</div>
            <div style={{ fontSize: '1.8rem', fontWeight: 700 }}>
              {stats?.avg_response_seconds != null ? `${stats.avg_response_seconds}s` : '—'}
            </div>
            <div style={{ color: 'var(--text-muted)', fontSize: '0.75rem' }}>SRS target: ≤ 8s</div>
          </div>
        </div>
      </div>

      {/* Analytics: 14-day trend + responder workload */}
      <div style={{ display: 'flex', gap: '1.5rem', flexWrap: 'wrap', marginTop: '2rem' }}>
        <div className="card" style={{ flex: '1 1 380px' }}>
          <h3 style={{ marginBottom: '1rem', display: 'flex', alignItems: 'center', gap: '0.5rem', fontSize: '1.1rem' }}>
            <TrendingUp size={18} color="var(--brand-color)" /> Alerts per Day (last {trend?.days ?? 14} days)
          </h3>
          <TrendChart series={trend?.series} getColor={getAlertColor} />
          <ChartLegend />
        </div>

        <div className="card" style={{ flex: '1 1 380px' }}>
          <h3 style={{ marginBottom: '1rem', display: 'flex', alignItems: 'center', gap: '0.5rem', fontSize: '1.1rem' }}>
            <Users size={18} color="var(--brand-color)" /> Responder Workload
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
                    <td>{fmtSecs(w.median_response_seconds)}</td>
                    <td>{fmtSecs(w.mean_response_seconds)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          ) : (
            <div style={{ color: 'var(--text-muted)', fontSize: '0.9rem' }}>
              {workload ? 'No acknowledged alerts yet.' : 'Loading…'}
            </div>
          )}
        </div>
      </div>

      {/* Global Map & Legend Layout */}
      <div style={{ display: 'flex', gap: '1.5rem', height: '400px' }}>
        
        {/* Left Panel: The Map */}
        <div className="card" style={{ padding: 0, overflow: 'hidden', flex: 2, display: 'flex', flexDirection: 'column' }}>
          <div style={{ padding: '1rem 1.5rem', borderBottom: '1px solid var(--border-color)', background: 'rgba(255,255,255,0.02)' }}>
            <h3 style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', fontSize: '1.1rem' }}>
              <MapPin size={18} color="var(--brand-color)" /> Active Incident Geolocation
            </h3>
          </div>
          <div style={{ flex: 1, position: 'relative' }}>
            <BaseMap 
              markers={activeAlerts.filter(a => a.location).map(a => ({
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
              }))}
              heatmapPoints={activeAlerts.filter(a => a.location).map(a => [a.location.lat, a.location.lng, 1.0])}
              triangulate={true}
              onMarkerClick={(m) => setSelectedIncident(activeAlerts.find(a => a.id === m.id))}
            />
          </div>
        </div>

        {/* Right Panel: Selected Details */}
        <div className="card" style={{ flex: 1, display: 'flex', flexDirection: 'column' }}>
          <h3 style={{ marginBottom: '1rem', display: 'flex', alignItems: 'center', gap: '0.5rem', fontSize: '1.1rem' }}>
            <Info size={18} color="var(--brand-color)"/> Incident Dispatch Context
          </h3>
          
          <div style={{ flex: 1, overflowY: 'auto' }}>
            {selectedIncident ? (
              <div className="animate-slide-in">
                <h4 style={{ color: getAlertColor(selectedIncident.category), textTransform: 'uppercase', marginBottom: '0.5rem' }}>
                  {selectedIncident.category} DISPATCH
                </h4>
                <div style={{ fontSize: '0.9rem', color: 'var(--text-main)', marginBottom: '0.5rem' }}>
                  <strong>Resident:</strong> {selectedIncident.location?.owner_name || 'Unknown'}
                </div>
                <div style={{ fontSize: '0.9rem', color: 'var(--text-main)', marginBottom: '0.5rem', display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: '0.5rem' }}>
                  <span><strong>Address:</strong> {selectedIncident.location?.address || 'Coordinates only'}</span>
                  {selectedIncident.location && (
                    <a
                      href={`https://www.google.com/maps/dir/?api=1&destination=${selectedIncident.location.lat},${selectedIncident.location.lng}`}
                      target="_blank" rel="noopener noreferrer"
                      style={{ display: 'flex', alignItems: 'center', gap: 4, color: 'var(--brand-color)', fontSize: '0.8rem', whiteSpace: 'nowrap' }}
                    >
                      <Navigation size={13} /> Directions
                    </a>
                  )}
                </div>
                <div style={{ fontSize: '0.9rem', color: 'var(--text-main)', marginBottom: '0.5rem' }}>
                  <strong>Phone:</strong> {selectedIncident.location?.phone || 'N/A'}
                </div>
                {selectedIncident.modifier_phrase && (
                  <div style={{ fontSize: '0.9rem', color: 'var(--text-main)', marginBottom: '0.5rem' }}>
                    <strong>Reported:</strong> "{selectedIncident.modifier_phrase}"
                  </div>
                )}
                <div style={{ fontSize: '0.85rem', color: 'var(--text-muted)', marginTop: '1rem', fontStyle: 'italic', padding: '1rem', background: 'rgba(255,255,255,0.02)', borderRadius: 8, border: '1px solid var(--border-color)' }}>
                  {selectedIncident.dispatch_text || `Emergency keyword triggered: "${selectedIncident.keyword}"`}
                </div>
              </div>
            ) : (
              <div style={{ height: '100%', display: 'flex', alignItems: 'center', justifyContent: 'center', color: 'var(--text-muted)', textAlign: 'center', fontSize: '0.9rem', padding: '1rem' }}>
                Select a marker on the map to view detailed incident context and household information.
              </div>
            )}
          </div>
        </div>

      </div>
    </div>
  );
}
