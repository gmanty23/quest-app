import { createContext, useCallback, useContext, useMemo, useRef, useState, type ReactNode } from "react";

interface ToastItem {
  id: number;
  text: string;
  actionLabel?: string;
  onAction?: () => void;
}
interface ToastApi {
  show: (t: { text: string; actionLabel?: string; onAction?: () => void; ms?: number }) => void;
}

const ToastContext = createContext<ToastApi>({ show: () => {} });
export const useToast = () => useContext(ToastContext);

export function ToastProvider({ children }: { children: ReactNode }) {
  const [items, setItems] = useState<ToastItem[]>([]);
  const next = useRef(1);
  const dismiss = useCallback((id: number) => setItems((xs) => xs.filter((x) => x.id !== id)), []);
  const show = useCallback<ToastApi["show"]>(
    ({ ms = 6000, ...t }) => {
      const id = next.current++;
      setItems((xs) => [...xs.slice(-2), { id, ...t }]);
      window.setTimeout(() => dismiss(id), ms);
    },
    [dismiss],
  );
  const api = useMemo(() => ({ show }), [show]);
  return (
    <ToastContext.Provider value={api}>
      {children}
      <div className="pointer-events-none absolute inset-x-4 top-3 z-50 flex flex-col gap-2" role="status" aria-live="polite">
        {items.map((t) => (
          <div key={t.id} className="glass shadow-soft pointer-events-auto flex items-center justify-between gap-3 rounded-2xl border border-border/60 px-4 py-3 text-sm">
            <span>{t.text}</span>
            {t.actionLabel && (
              <button
                type="button"
                className="shrink-0 font-semibold text-primary"
                onClick={() => {
                  t.onAction?.();
                  dismiss(t.id);
                }}
              >
                {t.actionLabel}
              </button>
            )}
          </div>
        ))}
      </div>
    </ToastContext.Provider>
  );
}
