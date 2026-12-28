/**
 * BaseMap.jsx — Shared reusable Leaflet + OpenStreetMap component for MTEAS.
 * Ported from the E-Vuze pharmacy_front BaseMap.tsx reference.
 *
 * Features:
 *  - Markers: the service sign per category, or the home diamond
 *  - Triangulation dashed polylines between all active incident markers
 *  - Heatmap layer via leaflet.heat CDN plugin
 *  - Floating legend overlay (bottom-left)
 *  - Click-to-popup: detailed card at bottom-center on marker click
 *  - Auto-fits bounds to all markers
 *  - User location dot (optional)
 */

import { useEffect, useRef, useState } from 'react';
import Icon from './Icon';
import { iconMarkup } from './iconMarkup';
import { serviceOf } from './services';

const MARKER_LABELS = {
  fire:      'Fire Emergency',
  health:    'Health Emergency',
  police:    'Police / Danger',
  household: 'Registered Household',
};

// A marker is the service sign, or the home diamond.
function buildPinHtml(type, pin) {
  const service = pin === 'home' ? null : serviceOf(type);
  return service
    ? `<div class="pin pin-sign">${iconMarkup(`service-${service}`)}</div>`
    : `<div class="pin pin-home">${iconMarkup('place-home')}</div>`;
}

// The heat layer draws on a canvas, so it needs the token values themselves.
const token = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();

// --- Leaflet CDN loader (idempotent) ----------------------------------------
let _leafletLoading = false;
let _leafletReady = false;
const _listeners = [];

function loadLeaflet() {
  if (_leafletReady) return Promise.resolve();
  return new Promise((resolve, reject) => {
    _listeners.push({ resolve, reject });
    if (_leafletLoading) return;
    _leafletLoading = true;

    const css = document.createElement('link');
    css.rel = 'stylesheet';
    css.href = 'https://unpkg.com/leaflet@1.9.4/dist/leaflet.css';
    document.head.appendChild(css);

    const js = document.createElement('script');
    js.src = 'https://unpkg.com/leaflet@1.9.4/dist/leaflet.js';
    js.onload = () => {
      const heat = document.createElement('script');
      heat.src = 'https://unpkg.com/leaflet.heat@0.2.0/dist/leaflet-heat.js';
      heat.onload = () => {
        _leafletReady = true;
        _listeners.forEach(l => l.resolve());
      };
      heat.onerror = () => {
        // Still resolve — heatmap is optional
        _leafletReady = true;
        _listeners.forEach(l => l.resolve());
      };
      document.head.appendChild(heat);
    };
    js.onerror = () => _listeners.forEach(l => l.reject(new Error('Leaflet load failed')));
    document.head.appendChild(js);
  });
}

// ---------------------------------------------------------------------------
export default function BaseMap({
  markers = [],           // [{ id, lat, lng, type, label, sublabel, meta }]
  triangulate = false,    // draw dashed lines between all markers
  heatmapPoints = [],     // [[lat, lng, intensity], ...]
  userLocation = null,    // [lat, lng]
  centerLat = null,
  centerLng = null,
  zoom = 13,
  height = '100%',
  onMarkerClick = null,
  legend = true,          // false hides the count badge and legend (small maps)
  pin = 'service',        // 'home' marks the house instead of the service
}) {
  const containerRef = useRef(null);
  const mapRef       = useRef(null);
  const markersRef   = useRef([]);
  const linesRef     = useRef([]);
  const heatRef      = useRef(null);
  const userDotRef   = useRef(null);
  const [ready, setReady]       = useState(false);
  const [error, setError]       = useState(false);
  const [popup, setPopup]       = useState(null); // clicked marker

  // --- Init map on mount ---------------------------------------------------
  useEffect(() => {
    let mounted = true;
    loadLeaflet()
      .then(() => {
        if (!mounted || !containerRef.current || mapRef.current) return;
        const L = window.L;

        const lat = centerLat ?? markers.find(m => m.lat)?.lat ?? -1.9441;
        const lng = centerLng ?? markers.find(m => m.lng)?.lng ?? 30.0619;

        const map = L.map(containerRef.current, {
          center: [lat, lng],
          zoom,
          zoomControl: false,
          scrollWheelZoom: true,
        });

        L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Light_Gray_Base/MapServer/tile/{z}/{y}/{x}', {
          attribution: 'Tiles © Esri — Esri, DeLorme, NAVTEQ',
          maxZoom: 16,
        }).addTo(map);

        L.control.zoom({ position: 'bottomright' }).addTo(map);

        mapRef.current = map;
        if (mounted) setReady(true);
      })
      .catch(() => { if (mounted) setError(true); });

    return () => {
      mounted = false;
      if (mapRef.current) { mapRef.current.remove(); mapRef.current = null; }
    };
  }, []); // eslint-disable-line

  // --- Re-render markers/lines/heatmap whenever data changes ---------------
  useEffect(() => {
    if (!ready || !mapRef.current) return;
    const L   = window.L;
    const map = mapRef.current;

    // Clear previous
    markersRef.current.forEach(m => m.remove());
    linesRef.current.forEach(l => l.remove());
    if (heatRef.current) { map.removeLayer(heatRef.current); heatRef.current = null; }
    if (userDotRef.current) { userDotRef.current.remove(); userDotRef.current = null; }
    markersRef.current = [];
    linesRef.current   = [];

    const valid = markers.filter(m => typeof m.lat === 'number' && typeof m.lng === 'number');

    // Offset markers that share the same coordinates so both are visible
    const posCount = {};
    const spread = valid.map(m => {
      const key = `${m.lat.toFixed(5)},${m.lng.toFixed(5)}`;
      posCount[key] = (posCount[key] || 0) + 1;
      const n = posCount[key];
      return n > 1
        ? { ...m, lat: m.lat + (n - 1) * 0.00015, lng: m.lng + (n - 1) * 0.00015 }
        : m;
    });

    // Add markers
    spread.forEach(m => {
      const icon  = L.divIcon({
        html: buildPinHtml(m.type, pin),
        className: '',
        iconSize: [48, 48],
        iconAnchor: [24, 24],
      });
      const lm = L.marker([m.lat, m.lng], { icon, title: m.label || 'Map marker' })
        .addTo(map)
        .on('click', () => { setPopup(m); onMarkerClick?.(m); });
      markersRef.current.push(lm);
    });

    // Triangulation lines
    if (triangulate && spread.length >= 2) {
      for (let i = 0; i < spread.length; i++) {
        for (let j = i + 1; j < spread.length; j++) {
          const line = L.polyline(
            [[spread[i].lat, spread[i].lng], [spread[j].lat, spread[j].lng]],
            { className: 'map-line', weight: 2, dashArray: '6 6' }
          ).addTo(map);
          linesRef.current.push(line);
        }
      }
    }

    // Heatmap
    if (heatmapPoints.length > 0 && window.L?.heatLayer) {
      heatRef.current = window.L.heatLayer(heatmapPoints, {
        radius: 30, blur: 20, maxZoom: 14,
        gradient: { 0.2: token('--mt-blue'), 0.6: token('--mt-muted'), 1.0: token('--mt-ink') },
      }).addTo(map);
    }

    // User location dot
    if (userLocation) {
      userDotRef.current = L.marker(userLocation, {
        icon: L.divIcon({ html: '<div class="pin-you"></div>', className: '', iconSize: [20, 20], iconAnchor: [10, 10] }),
        zIndexOffset: 1000,
      }).addTo(map).bindTooltip('You', { permanent: false, direction: 'top', offset: [0, -12] });
    }

    // Fit bounds — guard against zero-area bounds (all markers at same coords)
    if (spread.length > 1) {
      try {
        const bounds = window.L.latLngBounds(spread.map(m => [m.lat, m.lng]));
        const diagonal = bounds.isValid()
          ? bounds.getNorthEast().distanceTo(bounds.getSouthWest())
          : 0;
        if (diagonal > 50) {
          map.fitBounds(bounds, { padding: [60, 60] });
        } else {
          map.setView([spread[0].lat, spread[0].lng], zoom);
        }
      } catch { /* ignore */ }
    } else if (spread.length === 1) {
      map.setView([spread[0].lat, spread[0].lng], zoom);
    }

    map.invalidateSize();
  }, [ready, markers, triangulate, heatmapPoints, userLocation]); // eslint-disable-line

  if (error) {
    return (
      <div className="map-fill" style={{ height }}>
        <Icon name="state-failed" /> Map could not be loaded. Check your connection.
      </div>
    );
  }

  // Visible marker types for legend
  const visibleTypes = [...new Set(markers.map(m => serviceOf(m.type)))].filter(Boolean);

  return (
    <div style={{ position: 'relative', height, width: '100%' }}>
      {/* Map container */}
      <div ref={containerRef} style={{ width: '100%', height: '100%' }} />

      {/* Loading overlay */}
      {!ready && !error && (
        <div className="map-fill" style={{ position: 'absolute', inset: 0, zIndex: 5 }}>Loading map…</div>
      )}

      {/* Incident count badge */}
      {legend && ready && markers.length > 0 && (
        <div className="map-count">
          {markers.length} {markers.length === 1 ? 'Location' : 'Locations'}
        </div>
      )}

      {/* Legend */}
      {legend && ready && visibleTypes.length > 0 && (
        <div className="map-legend">
          <strong>Legend</strong>
          {visibleTypes.map(type => (
            <span key={type} className="sign">
              <Icon name={`service-${type}`} />
              {MARKER_LABELS[type]}
            </span>
          ))}
          {triangulate && markers.length >= 2 && <div>Dashed line: triangulation</div>}
        </div>
      )}

      {/* Click-to-popup overlay */}
      {popup && (
        <div className="card map-popup">
          <div className="drawer-head">
            <div>
              <strong>{popup.label}</strong>
              <div>{MARKER_LABELS[serviceOf(popup.type) || popup.type] || popup.type}</div>
            </div>
            <button type="button" className="icon-btn" onClick={() => setPopup(null)} aria-label="Close popup">
              <Icon name="state-cancelled" />
            </button>
          </div>
          {popup.sublabel && <div className="muted">{popup.sublabel}</div>}
          {popup.meta && Object.entries(popup.meta).map(([k, v]) => (
            <div key={k}><span className="muted">{k}:</span> {String(v)}</div>
          ))}
        </div>
      )}
    </div>
  );
}
