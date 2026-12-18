import { useEffect, useRef, useState } from "react";
import { useApp } from "../context";
import type { Brand, Colors } from "../types";
import { BlobImg, Button, Field, Spinner } from "../ui";
import { contrastRatio, errMsg, isHex, splitList } from "../util";

const COLOR_FIELDS: { key: keyof Colors; label: string; hint: string }[] = [
  { key: "primary", label: "Primary", hint: "Fills the bottom of every graphic" },
  { key: "secondary", label: "Secondary", hint: "Reserved for future templates" },
  { key: "accent", label: "Accent", hint: "Call-to-action button" },
  { key: "text", label: "Text", hint: "Headline color (auto-switches if unreadable)" },
];

export function BrandPage() {
  const { api, toast } = useApp();
  const [brand, setBrand] = useState<Brand | null>(null);
  const [banned, setBanned] = useState("");
  const [tags, setTags] = useState("");
  const [busy, setBusy] = useState(false);
  const logoInput = useRef<HTMLInputElement>(null);
  const [logoVersion, setLogoVersion] = useState(0);

  useEffect(() => {
    api
      .brand()
      .then((b) => {
        setBrand(b);
        setBanned(b.banned_words.join(", "));
        setTags(b.brand_hashtags.join(", "));
      })
      .catch((e) => toast(errMsg(e), "error"));
  }, [api, toast]);

  if (!brand) return <Spinner label="Loading brand kit" />;

  const set = <K extends keyof Brand>(k: K, v: Brand[K]) => setBrand({ ...brand, [k]: v });
  const setColor = (k: keyof Colors, v: string) => setBrand({ ...brand, colors: { ...brand.colors, [k]: v } });
  const textContrast = contrastRatio(brand.colors.text, brand.colors.primary);
  const colorsValid = COLOR_FIELDS.every((f) => isHex(brand.colors[f.key]));

  async function save() {
    if (!brand) return;
    setBusy(true);
    try {
      const saved = await api.saveBrand({ ...brand, banned_words: splitList(banned), brand_hashtags: splitList(tags).map((t) => t.replace(/^#/, "")) });
      setBrand(saved);
      toast("Brand kit saved", "success");
    } catch (e) {
      toast(errMsg(e), "error");
    } finally {
      setBusy(false);
    }
  }

  async function uploadLogo(f: File) {
    try {
      setBrand(await api.uploadLogo(f));
      setLogoVersion((v) => v + 1);
      toast("Logo updated", "success");
    } catch (e) {
      toast(errMsg(e), "error");
    }
  }

  return (
    <>
      <header className="page-head">
        <div>
          <h1>Brand kit</h1>
          <p className="muted">Voice, colors and rules applied to everything the agents write and every graphic they build.</p>
        </div>
        <Button busy={busy} disabled={!colorsValid} onClick={() => void save()}>
          Save brand kit
        </Button>
      </header>

      <div className="card pad">
        <div className="form-grid two">
          <Field label="Company name">
            <input value={brand.company_name} onChange={(e) => set("company_name", e.target.value)} />
          </Field>
          <Field label="Tagline">
            <input value={brand.tagline} onChange={(e) => set("tagline", e.target.value)} />
          </Field>
        </div>
        <Field label="Brand voice" hint="Describe how you sound. Short, concrete rules work best.">
          <textarea rows={3} value={brand.voice} onChange={(e) => set("voice", e.target.value)} />
        </Field>
        <Field label="Audience">
          <input value={brand.audience} onChange={(e) => set("audience", e.target.value)} />
        </Field>
      </div>

      <div className="card pad">
        <h3>Colors and logo</h3>
        <div className="swatches">
          {COLOR_FIELDS.map((f) => (
            <label key={f.key} className="swatch">
              <span className="label">{f.label}</span>
              <span className="row">
                <input type="color" value={isHex(brand.colors[f.key]) ? brand.colors[f.key] : "#000000"} onChange={(e) => setColor(f.key, e.target.value)} aria-label={`${f.label} color`} />
                <input value={brand.colors[f.key]} onChange={(e) => setColor(f.key, e.target.value)} className={isHex(brand.colors[f.key]) ? "" : "invalid"} />
              </span>
              <span className="hint">{f.hint}</span>
            </label>
          ))}
        </div>
        <div className="preview-strip" style={{ background: brand.colors.primary, color: brand.colors.text }}>
          <strong>Slow evenings, well lit.</strong>
          <span className="pill" style={{ background: brand.colors.accent }}>
            Shop now
          </span>
        </div>
        {textContrast < 4.5 && (
          <div className="alert warn">
            Text on primary has a contrast ratio of {textContrast.toFixed(1)}:1 (4.5:1 is the readable minimum). Graphics will switch to white or black automatically.
          </div>
        )}
        <div className="row" style={{ marginTop: 16 }}>
          {brand.logo_file ? <BlobImg key={logoVersion} path="/logo" alt="Company logo" className="logo-preview" /> : <span className="muted">No logo yet. Without one, the company name is printed on graphics.</span>}
          <Button variant="ghost" onClick={() => logoInput.current?.click()}>
            {brand.logo_file ? "Replace logo" : "Upload logo"}
          </Button>
          <input ref={logoInput} type="file" accept="image/png,image/jpeg,image/webp" hidden onChange={(e) => e.target.files?.[0] && void uploadLogo(e.target.files[0])} />
        </div>
      </div>

      <div className="card pad">
        <h3>Rules</h3>
        <div className="form-grid two">
          <Field label="Banned words" hint="Comma or line separated. Copy using any of these is rejected and rewritten.">
            <textarea rows={3} value={banned} onChange={(e) => setBanned(e.target.value)} />
          </Field>
          <Field label="Brand hashtags" hint="Used in social posts where they fit.">
            <textarea rows={3} value={tags} onChange={(e) => setTags(e.target.value)} />
          </Field>
        </div>
        <div className="form-grid two">
          <Field label="Postal address" hint="Printed in every email footer. Commercial email usually requires it.">
            <input value={brand.postal_address} onChange={(e) => set("postal_address", e.target.value)} />
          </Field>
          <Field label="Website">
            <input value={brand.website} onChange={(e) => set("website", e.target.value)} />
          </Field>
        </div>
        <Field label="Required disclaimer" hint="Added to email footers and long product descriptions.">
          <input value={brand.required_disclaimer} onChange={(e) => set("required_disclaimer", e.target.value)} />
        </Field>
      </div>
    </>
  );
}
