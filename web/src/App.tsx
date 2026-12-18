import { useMemo, useState } from "react";
import { createApi } from "./api";
import { AppProvider, useApp } from "./context";
import { ActivityPage } from "./pages/ActivityPage";
import { BrandPage } from "./pages/BrandPage";
import { GeneratePage } from "./pages/GeneratePage";
import { Login } from "./pages/Login";
import { ProductsPage } from "./pages/ProductsPage";
import { ReviewPage } from "./pages/ReviewPage";
import type { Session } from "./types";
import { Icon } from "./ui";

type Page = "products" | "generate" | "review" | "brand" | "activity";

const NAV: { id: Page; label: string; icon: "box" | "spark" | "check" | "palette" | "clock" }[] = [
  { id: "products", label: "Products", icon: "box" },
  { id: "generate", label: "Generate", icon: "spark" },
  { id: "review", label: "Review", icon: "check" },
  { id: "brand", label: "Brand", icon: "palette" },
  { id: "activity", label: "Activity", icon: "clock" },
];

// The key lives in sessionStorage only: it disappears when the tab closes.
function loadSession(): Session | null {
  try {
    const raw = sessionStorage.getItem("ma.session");
    return raw ? (JSON.parse(raw) as Session) : null;
  } catch {
    return null;
  }
}

function saveSession(s: Session | null): void {
  try {
    if (s) sessionStorage.setItem("ma.session", JSON.stringify(s));
    else sessionStorage.removeItem("ma.session");
  } catch {
    /* storage unavailable: the session simply will not survive a reload */
  }
}

export default function App() {
  const [session, setSession] = useState<Session | null>(loadSession);
  const api = useMemo(() => (session ? createApi(session) : null), [session]);

  if (!session || !api) {
    return (
      <Login
        onConnected={(s) => {
          saveSession(s);
          setSession(s);
        }}
      />
    );
  }
  return (
    <AppProvider
      api={api}
      session={session}
      logout={() => {
        saveSession(null);
        setSession(null);
      }}
    >
      <Shell />
    </AppProvider>
  );
}

function Shell() {
  const { session, logout } = useApp();
  const [page, setPage] = useState<Page>("products");
  const [generateFor, setGenerateFor] = useState<string | null>(null);

  return (
    <div className="shell">
      <aside className="sidebar">
        <div className="brand-mark">
          <span className="dot" aria-hidden="true" />
          Marketing Agents
        </div>
        <div className="company">
          <span className="muted-on-dark">Workspace</span>
          <strong>{session.companyId}</strong>
        </div>
        <nav aria-label="Main">
          {NAV.map((n) => (
            <button key={n.id} className={page === n.id ? "on" : ""} aria-current={page === n.id ? "page" : undefined} onClick={() => setPage(n.id)}>
              <Icon name={n.icon} />
              {n.label}
            </button>
          ))}
        </nav>
        <button className="logout" onClick={logout}>
          <Icon name="logout" />
          Disconnect ({session.reviewer})
        </button>
      </aside>
      <main className="content">
        {page === "products" && (
          <ProductsPage
            onGenerate={(id) => {
              setGenerateFor(id);
              setPage("generate");
            }}
          />
        )}
        {page === "generate" && <GeneratePage initialProduct={generateFor} onReview={() => setPage("review")} />}
        {page === "review" && <ReviewPage />}
        {page === "brand" && <BrandPage />}
        {page === "activity" && <ActivityPage />}
      </main>
    </div>
  );
}
