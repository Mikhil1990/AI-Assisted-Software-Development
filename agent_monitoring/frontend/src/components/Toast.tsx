import { createContext, useCallback, useContext, useRef, useState } from "react";
import type { ReactNode } from "react";
import { cn } from "@/lib/utils";
import { CheckCircle2, Info, X, XCircle } from "lucide-react";

type ToastKind = "success" | "error" | "info";
type ToastItem = { id: number; kind: ToastKind; message: string };

const ToastContext = createContext<(message: string, kind?: ToastKind) => void>(() => {});

export function useToast() {
  return useContext(ToastContext);
}

const TONE: Record<ToastKind, string> = { success: "text-success", error: "text-danger", info: "text-info" };

const ICONS = {
  success: <CheckCircle2 size={16} />,
  error: <XCircle size={16} />,
  info: <Info size={16} />,
};

export function ToastProvider({ children }: { children: ReactNode }) {
  const [toasts, setToasts] = useState<ToastItem[]>([]);
  const nextId = useRef(1);

  const push = useCallback((message: string, kind: ToastKind = "success") => {
    const id = nextId.current++;
    setToasts((current) => [...current, { id, kind, message }]);
    setTimeout(() => {
      setToasts((current) => current.filter((t) => t.id !== id));
    }, 4500);
  }, []);

  function dismiss(id: number) {
    setToasts((current) => current.filter((t) => t.id !== id));
  }

  return (
    <ToastContext.Provider value={push}>
      {children}
      <div className="fixed bottom-5 right-5 z-[200] flex max-w-[360px] flex-col gap-2 max-sm:inset-x-4 max-sm:right-4 max-sm:max-w-none" role="status" aria-live="polite">
        {toasts.map((t) => (
          <div key={t.id} className="flex animate-toast-in items-start gap-2.5 rounded-md border border-border-strong bg-surface-raised px-3.5 py-2.5 text-sm shadow-2">
            <span className={cn("mt-px shrink-0", TONE[t.kind])}>{ICONS[t.kind]}</span>
            <span className="flex-1 text-fg">{t.message}</span>
            <button type="button" onClick={() => dismiss(t.id)} aria-label="Dismiss" className="grid cursor-pointer place-items-center border-0 bg-transparent p-0 text-faint hover:text-fg">
              <X size={14} />
            </button>
          </div>
        ))}
      </div>
    </ToastContext.Provider>
  );
}
