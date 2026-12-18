import { useState, type FormEvent } from "react";
import { createApi } from "../api";
import type { Session } from "../types";
import { errMsg } from "../util";
import { Button, Field } from "../ui";

export function Login({ onConnected }: { onConnected: (s: Session) => void }) {
  const [companyId, setCompanyId] = useState(() => {
    try {
      return localStorage.getItem("ma.company") ?? "";
    } catch {
      return "";
    }
  });
  const [apiKey, setApiKey] = useState("");
  const [reviewer, setReviewer] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError("");
    const session: Session = { companyId: companyId.trim(), apiKey: apiKey.trim(), reviewer: reviewer.trim() || "reviewer" };
    try {
      await createApi(session).brand();
      try {
        localStorage.setItem("ma.company", session.companyId);
      } catch {
        /* optional convenience only */
      }
      onConnected(session);
    } catch (err) {
      setError(errMsg(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="login">
      <form className="login-card" onSubmit={submit}>
        <div className="brand-mark dark">
          <span className="dot" aria-hidden="true" />
          Marketing Agents
        </div>
        <h1>Connect to your workspace</h1>
        <p className="muted">Add your product photos and facts. We write the posts, listings, emails and ads, and nothing goes out until you approve it.</p>
        <Field label="Company id">
          <input value={companyId} onChange={(e) => setCompanyId(e.target.value)} placeholder="lumen-oak" autoComplete="off" required />
        </Field>
        <Field label="API key" hint="Shown once when the company was created.">
          <input value={apiKey} onChange={(e) => setApiKey(e.target.value)} type="password" autoComplete="off" required />
        </Field>
        <Field label="Your name" hint="Recorded in the audit log next to every approval.">
          <input value={reviewer} onChange={(e) => setReviewer(e.target.value)} placeholder="Dana" autoComplete="off" />
        </Field>
        {error && (
          <div className="alert bad" role="alert">
            {error}
          </div>
        )}
        <Button type="submit" busy={busy}>
          Connect
        </Button>
      </form>
    </div>
  );
}
