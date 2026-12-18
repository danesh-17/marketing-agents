import { useCallback, useEffect, useMemo, useState } from "react";
import { ApiError } from "../api";
import { useApp } from "../context";
import type { Asset, AssetKind, AssetStatus, Brand } from "../types";
import { Badge, Button, Empty, Modal, Spinner } from "../ui";
import { KIND_LABEL, assetToText, errMsg, timeAgo } from "../util";
import { EmailPreview, GooglePreview, MetaPreview, SeoPreview, SocialPreview } from "./previews";

type StatusFilter = AssetStatus;
const STATUS_TABS: { id: StatusFilter; label: string }[] = [
  { id: "pending", label: "Needs review" },
  { id: "approved", label: "Approved" },
  { id: "rejected", label: "Rejected" },
  { id: "superseded", label: "Earlier versions" },
];
const KIND_FILTERS: { id: AssetKind | "all"; label: string }[] = [
  { id: "all", label: "Everything" },
  { id: "social_post", label: "Social" },
  { id: "seo", label: "SEO" },
  { id: "email", label: "Email" },
  { id: "google_ads", label: "Google ads" },
  { id: "meta_ad", label: "Meta ads" },
];
const SUGGESTIONS = ["Make it shorter", "Warmer, more personal tone", "Less salesy", "Mention the gift angle", "Simpler words"];

export function ReviewPage() {
  const { api, toast } = useApp();
  const [assets, setAssets] = useState<Asset[] | null>(null);
  const [brand, setBrand] = useState<Brand | null>(null);
  const [status, setStatus] = useState<StatusFilter>("pending");
  const [kind, setKind] = useState<AssetKind | "all">("all");
  const [bulkBusy, setBulkBusy] = useState(false);

  const load = useCallback(async () => {
    try {
      setAssets(await api.assets());
    } catch (e) {
      toast(errMsg(e), "error");
    }
  }, [api, toast]);

  useEffect(() => {
    void load();
    api.brand().then(setBrand).catch(() => undefined);
  }, [api, load]);

  const counts = useMemo(() => {
    const c: Record<StatusFilter, number> = { pending: 0, approved: 0, rejected: 0, superseded: 0 };
    for (const a of assets ?? []) c[a.status]++;
    return c;
  }, [assets]);

  const visible = (assets ?? []).filter((a) => {
    return a.status === status && (kind === "all" || a.kind === kind);
  });
  const cleanPending = (assets ?? []).filter((a) => a.status === "pending" && a.flags.length === 0);

  async function approveClean() {
    if (!window.confirm(`Approve ${cleanPending.length} items that have no flags? Skim them first: an approved item cannot be un-approved.`)) return;
    setBulkBusy(true);
    let failed = 0;
    for (const a of cleanPending) {
      try {
        await api.approve(a.id, false);
      } catch {
        failed++;
      }
    }
    setBulkBusy(false);
    toast(failed ? `${failed} could not be approved` : `Approved ${cleanPending.length} items`, failed ? "error" : "success");
    void load();
  }

  async function download() {
    try {
      const blob = await api.exportZip();
      const a = document.createElement("a");
      a.href = URL.createObjectURL(blob);
      a.download = "approved-assets.zip";
      a.click();
      URL.revokeObjectURL(a.href);
    } catch (e) {
      toast(errMsg(e), "error");
    }
  }

  return (
    <>
      <header className="page-head">
        <div>
          <h1>Review</h1>
          <p className="muted">Nothing is exported until a person approves it. Flagged items need an explicit acknowledgement.</p>
        </div>
        <div className="row">
          <Button variant="ghost" busy={bulkBusy} disabled={cleanPending.length === 0} onClick={() => void approveClean()}>
            Approve all unflagged ({cleanPending.length})
          </Button>
          <Button disabled={counts.approved === 0} onClick={() => void download()}>
            Download approved ({counts.approved})
          </Button>
        </div>
      </header>

      <div className="tabs" role="tablist">
        {STATUS_TABS.map((t) => (
          <button key={t.id} role="tab" aria-selected={status === t.id} className={status === t.id ? "on" : ""} onClick={() => setStatus(t.id)}>
            {t.label}
            <span className="count-pill">{counts[t.id]}</span>
          </button>
        ))}
      </div>
      <div className="chips filters">
        {KIND_FILTERS.map((k) => (
          <button key={k.id} className={`chip btn-chip${kind === k.id ? " on" : ""}`} onClick={() => setKind(k.id)}>
            {k.label}
          </button>
        ))}
      </div>
      {status === "superseded" && <p className="muted small">Versions that were replaced by a revision, kept for the record.</p>}

      {assets === null && <Spinner label="Loading" />}
      {assets && visible.length === 0 && (
        <Empty title={status === "pending" ? "Nothing waiting for review" : "Nothing here"}>
          {status === "pending" ? "Generate a campaign and the results will appear here." : "Try another filter."}
        </Empty>
      )}
      <div className="asset-grid">
        {visible.map((a) => (
          <AssetCard key={a.id} asset={a} company={brand?.company_name ?? ""} website={brand?.website ?? ""} onChanged={() => void load()} />
        ))}
      </div>
    </>
  );
}

function FlagList({ flags }: { flags: string[] }) {
  const tone = (f: string) => (f.startsWith("CLAIM") ? "claim" : f.startsWith("COMPLIANCE") ? "compliance" : "rule");
  return (
    <div className="flags">
      {flags.map((f) => (
        <div key={f} className={`flag ${tone(f)}`}>
          {f}
        </div>
      ))}
    </div>
  );
}

function AssetCard({ asset, company, website, onChanged }: { asset: Asset; company: string; website: string; onChanged: () => void }) {
  const { api, toast } = useApp();
  const [ack, setAck] = useState(false);
  const [busy, setBusy] = useState<"approve" | "reject" | null>(null);
  const [revising, setRevising] = useState(false);
  const [rejecting, setRejecting] = useState(false);
  const pending = asset.status === "pending";

  async function approve() {
    setBusy("approve");
    try {
      await api.approve(asset.id, ack);
      toast("Approved", "success");
      onChanged();
    } catch (e) {
      toast(e instanceof ApiError && e.code === "needs_acknowledgement" ? "Tick the box to confirm you reviewed the flags." : errMsg(e), "error");
    } finally {
      setBusy(null);
    }
  }

  async function copy() {
    try {
      await navigator.clipboard.writeText(assetToText(asset));
      toast("Copied", "success");
    } catch {
      toast("Could not access the clipboard", "error");
    }
  }

  const tone = asset.status === "approved" ? "ok" : asset.status === "rejected" ? "bad" : asset.status === "superseded" ? "neutral" : "warn";
  const label = asset.status === "pending" ? "needs review" : asset.status;

  return (
    <article className="card asset">
      <header className="asset-head">
        <div className="row">
          <strong>{KIND_LABEL[asset.kind]}</strong>
          <span className="muted small">
            {asset.channel} · v{asset.version} · {timeAgo(asset.created_at)}
          </span>
        </div>
        <Badge tone={tone}>{label}</Badge>
      </header>

      <div className="asset-body">
        {asset.kind === "social_post" && <SocialPreview c={asset.content} graphicPath={asset.graphic ? `/assets/${asset.id}/graphic` : null} company={company} />}
        {asset.kind === "seo" && <SeoPreview c={asset.content} website={website} />}
        {asset.kind === "email" && <EmailPreview c={asset.content} />}
        {asset.kind === "google_ads" && <GooglePreview c={asset.content} />}
        {asset.kind === "meta_ad" && <MetaPreview c={asset.content} />}
      </div>

      {asset.flags.length > 0 && <FlagList flags={asset.flags} />}
      {asset.reviewed_by && (
        <p className="muted small">
          {asset.status} by {asset.reviewed_by}
          {asset.review_note ? `: ${asset.review_note}` : ""}
        </p>
      )}

      <footer className="asset-actions">
        {pending && asset.flags.length > 0 && (
          <label className="row small">
            <input type="checkbox" checked={ack} onChange={(e) => setAck(e.target.checked)} />I reviewed the flags above
          </label>
        )}
        <div className="row">
          {pending && (
            <>
              <Button variant="ok" busy={busy === "approve"} disabled={asset.flags.length > 0 && !ack} onClick={() => void approve()}>
                Approve
              </Button>
              <Button variant="ghost" onClick={() => setRevising(true)}>
                Revise
              </Button>
              <Button variant="danger" onClick={() => setRejecting(true)}>
                Reject
              </Button>
            </>
          )}
          {asset.status === "rejected" && (
            <Button variant="ghost" onClick={() => setRevising(true)}>
              Revise
            </Button>
          )}
          <Button variant="ghost" onClick={() => void copy()}>
            Copy text
          </Button>
        </div>
      </footer>

      {revising && <ReviseDialog asset={asset} onClose={() => setRevising(false)} onDone={onChanged} />}
      {rejecting && <RejectDialog asset={asset} onClose={() => setRejecting(false)} onDone={onChanged} />}
    </article>
  );
}

function ReviseDialog({ asset, onClose, onDone }: { asset: Asset; onClose: () => void; onDone: () => void }) {
  const { api, toast } = useApp();
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);

  async function go() {
    setBusy(true);
    try {
      await api.revise(asset.id, text.trim());
      toast("New version created. The old one is kept under Earlier versions.", "success");
      onClose();
      onDone();
    } catch (e) {
      toast(errMsg(e), "error");
      setBusy(false);
    }
  }

  return (
    <Modal title="Revise with feedback" onClose={onClose}>
      <p className="muted">Tell the agent what to change. It rewrites this one item and re-checks it against your brand rules.</p>
      <div className="chips">
        {SUGGESTIONS.map((s) => (
          <button key={s} className="chip btn-chip" onClick={() => setText((t) => (t ? `${t}. ${s}` : s))}>
            {s}
          </button>
        ))}
      </div>
      <textarea rows={4} value={text} onChange={(e) => setText(e.target.value)} placeholder="What should change?" autoFocus />
      <div className="row end">
        <Button variant="ghost" onClick={onClose}>
          Cancel
        </Button>
        <Button busy={busy} disabled={!text.trim()} onClick={() => void go()}>
          Revise
        </Button>
      </div>
    </Modal>
  );
}

function RejectDialog({ asset, onClose, onDone }: { asset: Asset; onClose: () => void; onDone: () => void }) {
  const { api, toast } = useApp();
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);

  async function go() {
    setBusy(true);
    try {
      await api.reject(asset.id, note.trim());
      toast("Rejected", "info");
      onClose();
      onDone();
    } catch (e) {
      toast(errMsg(e), "error");
      setBusy(false);
    }
  }

  return (
    <Modal title="Reject this item" onClose={onClose}>
      <textarea rows={3} value={note} onChange={(e) => setNote(e.target.value)} placeholder="Reason (optional, saved in the audit log)" autoFocus />
      <div className="row end">
        <Button variant="ghost" onClick={onClose}>
          Cancel
        </Button>
        <Button variant="danger" busy={busy} onClick={() => void go()}>
          Reject
        </Button>
      </div>
    </Modal>
  );
}
