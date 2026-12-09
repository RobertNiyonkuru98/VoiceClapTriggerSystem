import { createContext, useContext } from 'react';

export const ToastContext = createContext(null);

// useToast() -> { success(msg), error(msg), info(msg) }
// Falls back to no-ops outside a provider so components never crash.
const NOOP = { success: () => {}, error: () => {}, info: () => {} };

export function useToast() {
  return useContext(ToastContext) || NOOP;
}
