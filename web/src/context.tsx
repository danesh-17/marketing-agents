import { createContext, useCallback, useContext, useEffect, useRef, useState, type ReactNode } from "react";
import type { Api } from "./api";
import type { Session } from "./types";

type ToastKind = "info" | "error" | "success";
interface ToastItem {
  id: number;
  text: string;
  kind: ToastKind;
}

interface AppContextValue {
  api: Api;
  session: Session;
  toast: (text: string, kind?: ToastKind) => void;
  logout: () => void;
}

const Ctx = createContext<AppContextValue | null>(null);

export function useApp(): AppContextValue {
  const v = useContext(Ctx);
  if (!v) throw new Error("useApp must be used inside <AppProvider>");
  return v;
}

export function AppProvider({
  api,
  session,
  logout,
  children,
}: {
  api: Api;
  session: Session;
  logout: () => void;
  children: ReactNode;
}) {
  const [toasts, setToasts] = useState<ToastItem[]>([]);
  const next = useRef(1);

  const toast = useCallback((text: string, kind: ToastKind = "info") => {
    const id = next.current++;
    setToasts((t) => [...t, { id, text, kind }]);
    window.setTimeout(() => setToasts((t) => t.filter((x) => x.id !== id)), kind === "error" ? 8000 : 4000);
  }, []);

  return (
    <Ctx.Provider value={{ api, session, toast, logout }}>
      {children}
      <div className="toasts" role="status" aria-live="polite">
        {toasts.map((t) => (
          <div key={t.id} className={`toast ${t.kind}`}>
            {t.text}
          </div>
        ))}
      </div>
    </Ctx.Provider>
  );
}

/** Object URL for an authenticated image. Revoked on unmount so long sessions do not leak memory. */
export function useBlobUrl(path: string | null): string | null {
  const { api } = useApp();
  const [url, setUrl] = useState<string | null>(null);
  useEffect(() => {
    if (!path) {
      setUrl(null);
      return;
    }
    let cancelled = false;
    let created: string | null = null;
    api
      .blob(path)
      .then((b) => {
        if (cancelled) return;
        created = URL.createObjectURL(b);
        setUrl(created);
      })
      .catch(() => {
        if (!cancelled) setUrl(null);
      });
    return () => {
      cancelled = true;
      if (created) URL.revokeObjectURL(created);
    };
  }, [api, path]);
  return url;
}
