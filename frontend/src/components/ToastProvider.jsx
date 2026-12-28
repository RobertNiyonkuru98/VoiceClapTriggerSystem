import { useCallback, useMemo, useRef, useState } from 'react';
import Icon from './Icon';
import { ToastContext } from './ToastContext';

const DISMISS_MS = 4000;

const KINDS = {
  success: 'state-accepted',
  error: 'state-failed',
  info: 'state-received',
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
      <div aria-live="polite" className="toasts">
        {toasts.map(t => (
          <div key={t.id} role={t.kind === 'error' ? 'alert' : 'status'} className={`toast toast-${t.kind}`}>
            <Icon name={KINDS[t.kind]} />
            <span className="toast-text">{t.message}</span>
            <button type="button" className="icon-btn" onClick={() => dismiss(t.id)} aria-label="Dismiss notification">
              <Icon name="state-cancelled" />
            </button>
          </div>
        ))}
      </div>
    </ToastContext.Provider>
  );
}
