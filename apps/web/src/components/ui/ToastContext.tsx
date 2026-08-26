import { createContext, useCallback, useContext, useMemo, useState, type ReactNode } from "react";

import { Toast } from "./Feedback";

type ToastItem = { id: number; kind: "success" | "error"; message: string };
type ToastContextValue = { notify: (kind: ToastItem["kind"], message: string) => void };
const ToastContext = createContext<ToastContextValue | null>(null);

export function ToastProvider({ children }: { children: ReactNode }) {
  const [items, setItems] = useState<ToastItem[]>([]);
  const notify = useCallback((kind: ToastItem["kind"], message: string) => {
    const id = Date.now() + Math.random();
    setItems((current) => [...current.slice(-2), { id, kind, message }]);
    window.setTimeout(() => setItems((current) => current.filter((item) => item.id !== id)), 4200);
  }, []);
  const value = useMemo(() => ({ notify }), [notify]);
  return <ToastContext.Provider value={value}>{children}<div className="toastStack">{items.map((item) => <Toast key={item.id} {...item} onDismiss={() => setItems((current) => current.filter((entry) => entry.id !== item.id))} />)}</div></ToastContext.Provider>;
}

export function useToast() {
  const context = useContext(ToastContext);
  if (!context) throw new Error("useToast must be used inside ToastProvider");
  return context;
}
