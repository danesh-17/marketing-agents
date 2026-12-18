import { useCallback, useEffect, useState } from "react";
import { useApp } from "../context";
import type { Channel, Product, Run } from "../types";
import { Badge, Button, Empty, Spinner } from "../ui";
import { errMsg, timeAgo } from "../util";

const CHANNELS: { id: Channel; title: string; detail: string }[] = [
  { id: "social", title: "Social posts and graphics", detail: "Instagram, LinkedIn and X posts, each with a branded image built from your own photo." },
  { id: "seo", title: "Product description and SEO", detail: "Title tag, meta description, long copy, bullets and keywords." },
  { id: "email", title: "Email campaign", detail: "Launch, benefits and reminder emails with the legal footer added for you." },
  { id: "ads", title: "Google and Meta ads", detail: "Google headlines and descriptions plus three Meta ad variants." },
];

const statusTone = (s: Run["status"]) => (s === "done" ? "ok" : s === "running" ? "info" : s === "failed" ? "bad" : "warn");

export function GeneratePage({ initialProduct, onReview }: { initialProduct: string | null; onReview: () => void }) {
  const { api, toast } = useApp();
  const [products, setProducts] = useState<Product[] | null>(null);
  const [productId, setProductId] = useState(initialProduct ?? "");
  const [channels, setChannels] = useState<Set<Channel>>(new Set(["social", "seo", "email", "ads"]));
  const [perPlatform, setPerPlatform] = useState(2);
  const [active, setActive] = useState<Run | null>(null);
  const [starting, setStarting] = useState(false);
  const [elapsed, setElapsed] = useState(0);
  const [history, setHistory] = useState<Run[]>([]);

  const loadHistory = useCallback(async () => {
    try {
      setHistory(await api.runs());
    } catch {
      /* history is a convenience */
    }
  }, [api]);

  useEffect(() => {
    api
      .products()
      .then((p) => {
        setProducts(p);
        setProductId((cur) => cur || p.find((x) => x.image_files.length > 0)?.product_id || p[0]?.product_id || "");
      })
      .catch((e) => toast(errMsg(e), "error"));
    void loadHistory();
  }, [api, toast, loadHistory]);

  const running = active?.status === "running";
  useEffect(() => {
    if (!active || active.status !== "running") return;
    const started = Date.now();
    const tick = window.setInterval(() => setElapsed(Math.floor((Date.now() - started) / 1000)), 1000);
    const poll = window.setInterval(async () => {
      try {
        const run = await api.run(active.id);
        setActive(run);
        if (run.status !== "running") void loadHistory();
      } catch (e) {
        toast(errMsg(e), "error");
      }
    }, 2500);
    return () => {
      window.clearInterval(tick);
      window.clearInterval(poll);
    };
  }, [active, api, toast, loadHistory]);

  const product = products?.find((p) => p.product_id === productId);
  const canGo = !!product && product.image_files.length > 0 && channels.size > 0 && !running && !starting;

  async function start() {
    if (!product) return;
    setStarting(true);
    setElapsed(0);
    try {
      const r = await api.startCampaign(product.product_id, [...channels], perPlatform);
      setActive({ id: r.run_id, product_id: product.product_id, status: "running", created_at: new Date().toISOString(), summary: {}, errors: [] });
    } catch (e) {
      toast(errMsg(e), "error");
    } finally {
      setStarting(false);
    }
  }

  const toggle = (c: Channel) =>
    setChannels((cur) => {
      const n = new Set(cur);
      if (n.has(c)) n.delete(c);
      else n.add(c);
      return n;
    });

  return (
    <>
      <header className="page-head">
        <div>
          <h1>Generate</h1>
          <p className="muted">Pick a product and what you need. The agents read your photos, write the copy, and check it against your brand rules.</p>
        </div>
      </header>

      {products?.length === 0 && <Empty title="Add a product first">Generation needs a product with at least one photo.</Empty>}
      {products && products.length > 0 && (
        <div className="card pad">
          <label className="field">
            <span className="label">Product</span>
            <select value={productId} onChange={(e) => setProductId(e.target.value)}>
              {products.map((p) => (
                <option key={p.product_id} value={p.product_id}>
                  {p.name} ({p.image_files.length} photos)
                </option>
              ))}
            </select>
          </label>
          {product && product.image_files.length === 0 && <div className="alert warn">This product has no photos yet. Social posts need at least one.</div>}

          <div className="channels">
            {CHANNELS.map((c) => (
              <label key={c.id} className={`channel${channels.has(c.id) ? " on" : ""}`}>
                <input type="checkbox" checked={channels.has(c.id)} onChange={() => toggle(c.id)} />
                <strong>{c.title}</strong>
                <span className="muted small">{c.detail}</span>
              </label>
            ))}
          </div>

          <div className="row between">
            <label className="row">
              <span className="label inline">Posts per platform</span>
              <select value={perPlatform} onChange={(e) => setPerPlatform(Number(e.target.value))} disabled={!channels.has("social")} style={{ width: "auto" }}>
                {[1, 2, 3].map((n) => (
                  <option key={n} value={n}>
                    {n}
                  </option>
                ))}
              </select>
            </label>
            <Button busy={starting || running} disabled={!canGo} onClick={() => void start()}>
              {running ? `Working... ${elapsed}s` : "Generate"}
            </Button>
          </div>
        </div>
      )}

      {active && (
        <div className="card pad">
          <div className="row between">
            <strong>Current run</strong>
            <Badge tone={statusTone(active.status)}>{active.status.replace(/_/g, " ")}</Badge>
          </div>
          {running && <p className="muted">Reading photos, writing copy and checking every claim. This can take a minute or two.</p>}
          {!running && (
            <>
              <p>
                {active.summary.assets ?? 0} item{active.summary.assets === 1 ? "" : "s"} are waiting for your review.
              </p>
              {active.errors.map((e) => (
                <div key={e} className="alert warn">
                  {e}
                </div>
              ))}
              <Button onClick={onReview}>Review now</Button>
            </>
          )}
        </div>
      )}

      {history.length > 0 && (
        <>
          <h3>Recent runs</h3>
          <div className="card">
            <table>
              <tbody>
                {history.slice(0, 8).map((r) => (
                  <tr key={r.id}>
                    <td>{products?.find((p) => p.product_id === r.product_id)?.name ?? r.product_id}</td>
                    <td className="muted">{timeAgo(r.created_at)}</td>
                    <td>{r.summary.assets ?? 0} items</td>
                    <td>
                      <Badge tone={statusTone(r.status)}>{r.status.replace(/_/g, " ")}</Badge>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
      {products === null && <Spinner label="Loading" />}
    </>
  );
}
