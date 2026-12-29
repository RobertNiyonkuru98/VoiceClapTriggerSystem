import { useState, useEffect, useRef } from 'react';
import axios from 'axios';
import { TrendingUp, Users } from 'lucide-react';
import Icon from '../../components/Icon';
import ServiceSign from '../../components/ServiceSign';
import StateNote from '../../components/StateNote';
import { serviceOf, SERVICE_NAMES } from '../../components/services';
import BaseMap from '../../components/BaseMap';
import { useToast } from '../../components/ToastContext';
import { isDoor, DOOR_TEXT, isButton } from '../../components/alertText';

// Each service has its own fill pattern, sign and word: never colour alone.
const ALERT_CATEGORIES = [
  { key: 'police', label: 'Police', fill: 'var(--mt-outline)' },
  { key: 'health', label: 'Health', fill: 'url(#hatch)' },
  { key: 'fire', label: 'Fire', fill: 'url(#bands)' },
  { key: 'general', label: 'Unsorted', fill: 'var(--mt-bg)' },
];
const getFill = (category) => ALERT_CATEGORIES.find(c => c.key === category)?.fill ?? 'var(--mt-bg)';

function Patterns() {
  return (
    <defs>
      <pattern id="hatch" width="6" height="6" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">
        <rect width="6" height="6" fill="var(--mt-bg)" />
        <rect width="3" height="6" fill="var(--mt-outline)" />
      </pattern>
      <pattern id="bands" width="6" height="6" patternUnits="userSpaceOnUse">
        <rect width="6" height="6" fill="var(--mt-bg)" />
        <rect width="6" height="2" fill="var(--mt-outline)" />
      </pattern>
    </defs>
  );
}

function ChartLegend() {
  return (
    <ul aria-label="Chart legend" className="legend">
      {ALERT_CATEGORIES.map(c => (
        <li key={c.key}>
          <svg width="20" height="20" aria-hidden="true"><Patterns /><rect x="1" y="1" width="18" height="18" fill={c.fill} stroke="var(--mt-outline)" strokeWidth="2" /></svg>
          {serviceOf(c.key) && <ServiceSign category={c.key} />}
          {c.label}
        </li>
      ))}
    </ul>
  );
}

// Dependency-free stacked bar chart (inline SVG) of per-day alert counts.
// Widths are percentages, so the text keeps its size on every screen.
function TrendChart({ series }) {
  if (!series) return <StateNote icon="state-loading">Loading…</StateNote>;
  const H = 160, PAD_B = 22, PAD_T = 20;
  const max = Math.max(1, ...series.map(p => p.count));
  const slot = 100 / Math.max(1, series.length);
  const plotH = H - PAD_B - PAD_T;
  return (
    <svg className="chart" height={H} role="img" aria-label="Alerts per day">
      <Patterns />
      <line x1="0" x2="100%" y1={H - PAD_B} y2={H - PAD_B} stroke="var(--mt-outline)" strokeWidth="2" />
      {series.map((p, i) => {
        const x = `${i * slot + slot * 0.15}%`;
        let y = H - PAD_B;
        return (
          <g key={p.date}>
            <title>{`${p.date}: ${p.count} alert${p.count === 1 ? '' : 's'}`}</title>
            {Object.entries(p.by_category).map(([cat, n]) => {
              const h = (n / max) * plotH;
              y -= h;
              return <rect key={cat} x={x} y={y} width={`${slot * 0.7}%`} height={h} fill={getFill(cat)} stroke="var(--mt-outline)" />;
            })}
            {p.count > 0 && <text x={`${i * slot + slot / 2}%`} y={y - 4} textAnchor="middle">{p.count}</text>}
            {(i === 0 || i === series.length - 1) && (
              <text x={i === 0 ? 0 : '100%'} y={H - 4} textAnchor={i === 0 ? 'start' : 'end'}>{p.date.slice(5)}</text>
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
    { label: 'Active / pending', value: pending, waiting: pending > 0 },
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
    <div className="page">
      <h1>Operations</h1>

      {/* Facts strip */}
      <div className="facts">
        {facts.map((f) => (
          <div key={f.label} className={`fact${f.waiting ? ' is-waiting' : ''}`}>
            <div>{f.label}</div>
            <strong>{f.value}</strong>
            {f.note && <small>{f.note}</small>}
          </div>
        ))}
      </div>

      {/* Analytics: 14-day trend + responder workload */}
      <div className="split">
        <div className="card">
          <h2><TrendingUp size={20} aria-hidden="true" /> Alerts per Day (last {trend?.days ?? 14} days)</h2>
          <TrendChart series={trend?.series} />
          <ChartLegend />
        </div>

        <div className="card">
          <h2><Users size={20} aria-hidden="true" /> Responder Workload</h2>
          {workload && workload.length > 0 ? (
            <div className="table-wrap" tabIndex={0} role="region" aria-label="Responder workload">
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
                      <td data-label="Responder">{w.responder}</td>
                      <td data-label="Acknowledged" className="num">{w.acknowledged}</td>
                      <td data-label="Resolved" className="num">{w.resolved}</td>
                      <td data-label="Median" className="num">{fmtSecs(w.median_response_seconds)}</td>
                      <td data-label="Mean" className="num">{fmtSecs(w.mean_response_seconds)}</td>
                    </tr>
                  ))}
                </tbody>
                <caption>End of · {workload.length} of {workload.length}</caption>
              </table>
            </div>
          ) : (
            <StateNote icon={workload ? 'state-empty' : 'state-loading'}>
              {workload ? 'No acknowledged alerts yet.' : 'Loading…'}
            </StateNote>
          )}
        </div>
      </div>

      {/* Framed map card; the incident context opens as a slide-over drawer */}
      <div className="panel map-card">
        <div className="map-head">
          <h2><Icon name="place-home" /> Active Incident Geolocation</h2>
          <div className="muted">Select a marker to open the incident details.</div>
        </div>
        <div className="map-body">
          <BaseMap
            markers={mapMarkers}
            heatmapPoints={mapMarkers.map(m => [m.lat, m.lng, 1.0])}
            triangulate={true}
            onMarkerClick={(m) => setSelectedIncident(activeAlerts.find(a => a.id === m.id))}
          />
          {mapMarkers.length === 0 && <div className="map-note">No active incidents with a location.</div>}
        </div>

        {selectedIncident && (
          <aside aria-label="Incident dispatch context" className="drawer">
            <div className="drawer-head">
              <div>
                <div>Incident #{selectedIncident.id}</div>
                <ServiceSign category={selectedIncident.category} />
                <h3>{serviceOf(selectedIncident.category) ? SERVICE_NAMES[serviceOf(selectedIncident.category)] : 'Unsorted'} dispatch</h3>
              </div>
              <button type="button" ref={closeRef} className="icon-btn" aria-label="Close incident details" onClick={() => setSelectedIncident(null)}>
                <Icon name="state-cancelled" />
              </button>
            </div>
            <div><strong>Resident:</strong> {selectedIncident.location?.owner_name || 'Unknown'}</div>
            <div><strong>Address:</strong> {selectedIncident.location?.address || 'Coordinates only'}</div>
            {selectedIncident.location && (
              <a
                className="btn btn-outline"
                href={`https://www.google.com/maps/dir/?api=1&destination=${selectedIncident.location.lat},${selectedIncident.location.lng}`}
                target="_blank" rel="noopener noreferrer"
              >
                <Icon name="action-route" /> Directions
              </a>
            )}
            <div><strong>Phone:</strong> {selectedIncident.location?.phone || 'N/A'}</div>
            {selectedIncident.modifier_phrase && <div><strong>Reported:</strong> "{selectedIncident.modifier_phrase}"</div>}
            <div className="quote">
              {selectedIncident.dispatch_text || (isButton(selectedIncident) ? 'Button pressed' : isDoor(selectedIncident) ? DOOR_TEXT : `Emergency keyword triggered: "${selectedIncident.keyword}"`)}
            </div>
          </aside>
        )}
      </div>
    </div>
  );
}
