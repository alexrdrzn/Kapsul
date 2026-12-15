import { createContext, useCallback, useContext, useRef, useState, type ReactNode } from "react";

interface Toast {
  id: number;
  message: string;
  kind: "ok" | "error";
  action?: { label: string; run: () => void | Promise<void> };
}

const ToastContext = createContext<(t: Omit<Toast, "id">) => void>(() => {});

/** Avisos breves abajo de la pantalla, con acción opcional (p. ej. «Deshacer»). */
export function ToastProvider({ children }: { children: ReactNode }) {
  const [toasts, setToasts] = useState<Toast[]>([]);
  const next = useRef(1);

  const show = useCallback((t: Omit<Toast, "id">) => {
    const id = next.current++;
    setToasts((all) => [...all.slice(-2), { ...t, id }]);
    setTimeout(() => setToasts((all) => all.filter((x) => x.id !== id)), t.action ? 8000 : 4000);
  }, []);

  const dismiss = (id: number) => setToasts((all) => all.filter((x) => x.id !== id));

  return (
    <ToastContext.Provider value={show}>
      {children}
      <div className="pointer-events-none fixed inset-x-0 bottom-24 z-50 flex flex-col items-center gap-2 px-4 md:bottom-6" aria-live="polite">
        {toasts.map((t) => (
          <div
            key={t.id}
            className="pointer-events-auto flex w-full max-w-md items-center gap-3 rounded-xl border border-border bg-surface-2 px-4 py-3 text-sm shadow-xl"
          >
            <span aria-hidden className="font-bold">{t.kind === "ok" ? "✓" : "✕"}</span>
            <span className="flex-1">{t.message}</span>
            {t.action && (
              <button
                className="rounded-md border border-copper px-2.5 py-1 font-bold text-copper hover:bg-copper hover:text-black"
                onClick={async () => {
                  dismiss(t.id);
                  await t.action!.run();
                }}
              >
                {t.action.label}
              </button>
            )}
          </div>
        ))}
      </div>
    </ToastContext.Provider>
  );
}

export const useToast = () => useContext(ToastContext);
