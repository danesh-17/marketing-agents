import { useEffect, useState } from "react";
import { useApp } from "../context";
import type { AuditEntry } from "../types";
import { Empty, Spinner } from "../ui";
import { errMsg } from "../util";

export function ActivityPage() {
  const { api, toast } = useApp();
  const [rows, setRows] = useState<AuditEntry[] | null>(null);
  useEffect(() => {
    api.audit().then(setRows).catch((e) => toast(errMsg(e), "error"));
  }, [api, toast]);

  return (
    <>
      <header className="page-head">
        <div>
          <h1>Activity</h1>
          <p className="muted">Every approval, rejection, revision and export is recorded here.</p>
        </div>
      </header>
      {rows === null && <Spinner label="Loading" />}
      {rows?.length === 0 && <Empty title="Nothing yet" />}
      {rows && rows.length > 0 && (
        <div className="card">
          <table>
            <thead>
              <tr>
                <th>When</th>
                <th>Who</th>
                <th>What</th>
                <th>Details</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((r, i) => (
                <tr key={`${r.ts}-${i}`}>
                  <td className="nowrap">{new Date(r.ts).toLocaleString()}</td>
                  <td>{r.actor}</td>
                  <td>{r.action.replace(/_/g, " ")}</td>
                  <td className="muted small mono">{JSON.stringify(r.detail).slice(0, 140)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </>
  );
}
