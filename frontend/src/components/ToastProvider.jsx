import { useCallback, useMemo, useRef, useState } from 'react';
import { CheckCircle, AlertCircle, Info, X } from 'lucide-react';
import { ToastContext } from './ToastContext';

const DISMISS_MS = 4000;

const KINDS = {
  success: { color: 'var(--color-action)', Icon: CheckCircle },
  error: { color: 'var(--color-accent)', Icon: AlertCircle },
  info: { color: 'var(--color-muted)', Icon: Info },
};

// Dependency-free toast system: stacked bottom-right, auto-dismiss, dismissable.
export default function ToastProvider({ children }) {
  const [toasts, setToasts] = useState([]);
  const nextId = useRef(1);
  const timers = useRef(new Map());

  const dismiss = useCallback((id) => {
    clearTimeout(timers.current.get(id));
    timers.current.delete(id);
    setToasts(t => t.filter(x => x.id !== id));
  }, []);

  const push = useCallback((kind, message) => {
    const id = nextId.current++;
    setToasts(t => [...t.slice(-4), { id, kind, message: String(message) }]);
    timers.current.set(id, setTimeout(() => dismiss(id), DISMISS_MS));
  }, [dismiss]);

  const api = useMemo(() => ({
    success: (m) => push('success', m),
    error: (m) => push('error', m),
    info: (m) => push('info', m),
  }), [push]);

  return (
    <ToastContext.Provider value={api}>
      {children}
      <div
        aria-live="polite"
        style={{ position: 'fixed', right: '1rem', bottom: '1rem', zIndex: 10000, display: 'flex', flexDirection: 'column', gap: '0.5rem', maxWidth: 'min(360px, calc(100vw - 2rem))' }}
      >
        {toasts.map(t => {
          const { color, Icon } = KINDS[t.kind];
          return (
            <div
              key={t.id}
              role={t.kind === 'error' ? 'alert' : 'status'}
              className="animate-slide-in"
              style={{ display: 'flex', alignItems: 'flex-start', gap: '0.6rem', padding: '0.75rem 0.9rem', borderRadius: 10, background: 'var(--color-tile)', border: '1px solid var(--border-color)', borderLeft: `4px solid ${color}`, boxShadow: '0 8px 24px var(--color-scrim)', fontSize: '0.9rem', color: 'var(--text-main)' }}
            >
              <Icon size={18} color={color} style={{ flexShrink: 0, marginTop: 1 }} />
              <span style={{ flex: 1, wordBreak: 'break-word' }}>{t.message}</span>
              <button
                onClick={() => dismiss(t.id)}
                aria-label="Dismiss notification"
                style={{ background: 'none', border: 'none', cursor: 'pointer', color: 'var(--text-muted)', padding: 0, display: 'flex' }}
              >
                <X size={16} />
              </button>
            </div>
          );
        })}
      </div>
    </ToastContext.Provider>
  );
}
