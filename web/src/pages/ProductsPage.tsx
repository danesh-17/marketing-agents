import { useCallback, useEffect, useRef, useState, type DragEvent } from "react";
import { useApp } from "../context";
import type { Product } from "../types";
import { Badge, BlobImg, Button, Empty, Field, Modal, Spinner } from "../ui";
import { errMsg, lines, slugify } from "../util";

export function ProductsPage({ onGenerate }: { onGenerate: (productId: string) => void }) {
  const { api, toast } = useApp();
  const [products, setProducts] = useState<Product[] | null>(null);
  const [editing, setEditing] = useState<Product | "new" | null>(null);

  const load = useCallback(async () => {
    try {
      setProducts(await api.products());
    } catch (e) {
      toast(errMsg(e), "error");
    }
  }, [api, toast]);
  useEffect(() => {
    void load();
  }, [load]);

  return (
    <>
      <header className="page-head">
        <div>
          <h1>Products</h1>
          <p className="muted">Add the facts and photos once. Everything else is generated from them.</p>
        </div>
        <Button onClick={() => setEditing("new")}>Add product</Button>
      </header>

      {products === null && <Spinner label="Loading products" />}
      {products?.length === 0 && (
        <Empty title="No products yet">Add a product with a short description and a few clear photos to get started.</Empty>
      )}
      <div className="grid">
        {products?.map((p) => {
          const ready = p.image_files.length > 0 && p.description.trim().length > 0;
          return (
            <article key={p.product_id} className="card product">
              <BlobImg path={p.image_files[0] ? `/products/${p.product_id}/images/${p.image_files[0]}` : null} alt={p.name} className="cover" />
              <div className="card-body">
                <div className="row between">
                  <h3>{p.name}</h3>
                  <Badge tone={ready ? "ok" : "warn"}>{ready ? "Ready" : "Needs photos"}</Badge>
                </div>
                <p className="muted small">
                  {p.product_id} · {p.image_files.length} photo{p.image_files.length === 1 ? "" : "s"}
                  {p.price && ` · ${p.price}`}
                </p>
                <div className="row">
                  <Button variant="ghost" onClick={() => setEditing(p)}>
                    Edit
                  </Button>
                  <Button disabled={!ready} onClick={() => onGenerate(p.product_id)}>
                    Generate
                  </Button>
                </div>
              </div>
            </article>
          );
        })}
      </div>

      {editing && (
        <ProductEditor
          initial={editing === "new" ? null : editing}
          onClose={() => setEditing(null)}
          onChanged={() => void load()}
        />
      )}
    </>
  );
}

function ProductEditor({ initial, onClose, onChanged }: { initial: Product | null; onClose: () => void; onChanged: () => void }) {
  const { api, toast } = useApp();
  const [saved, setSaved] = useState<Product | null>(initial);
  const [id, setId] = useState(initial?.product_id ?? "");
  const [idTouched, setIdTouched] = useState(false);
  const [name, setName] = useState(initial?.name ?? "");
  const [category, setCategory] = useState(initial?.category ?? "");
  const [price, setPrice] = useState(initial?.price ?? "");
  const [url, setUrl] = useState(initial?.url ?? "");
  const [description, setDescription] = useState(initial?.description ?? "");
  const [features, setFeatures] = useState((initial?.features ?? []).join("\n"));
  const [claims, setClaims] = useState((initial?.approved_claims ?? []).join("\n"));
  const [notes, setNotes] = useState(initial?.notes ?? "");
  const [busy, setBusy] = useState(false);

  async function save() {
    setBusy(true);
    const body: Product = {
      product_id: saved?.product_id ?? id,
      name: name.trim(),
      category: category.trim(),
      description: description.trim(),
      features: lines(features),
      price: price.trim(),
      url: url.trim(),
      approved_claims: lines(claims),
      notes: notes.trim(),
      image_files: saved?.image_files ?? [],
    };
    try {
      const result = saved ? await api.updateProduct(body) : await api.createProduct(body);
      setSaved(result);
      onChanged();
      toast(saved ? "Product saved" : "Product created. Now add photos below.", "success");
    } catch (e) {
      toast(errMsg(e), "error");
    } finally {
      setBusy(false);
    }
  }

  const refreshPhotos = useCallback(async () => {
    if (!saved) return;
    try {
      setSaved(await api.product(saved.product_id));
      onChanged();
    } catch (e) {
      toast(errMsg(e), "error");
    }
  }, [api, saved, toast, onChanged]);

  return (
    <Modal title={saved ? `Edit ${saved.name}` : "Add product"} onClose={onClose} wide>
      <div className="form-grid">
        <Field label="Name">
          <input
            value={name}
            onChange={(e) => {
              setName(e.target.value);
              if (!saved && !idTouched) setId(slugify(e.target.value));
            }}
          />
        </Field>
        <Field label="Product id" hint={saved ? "Cannot be changed." : "Lowercase letters, digits, hyphens."}>
          <input
            value={id}
            disabled={!!saved}
            onChange={(e) => {
              setId(e.target.value);
              setIdTouched(true);
            }}
          />
        </Field>
        <Field label="Category">
          <input value={category} onChange={(e) => setCategory(e.target.value)} placeholder="Home fragrance" />
        </Field>
        <Field label="Price">
          <input value={price} onChange={(e) => setPrice(e.target.value)} placeholder="$28" />
        </Field>
      </div>
      <Field label="Description" hint="Plain facts about the product. The agents only use what is written here.">
        <textarea rows={3} value={description} onChange={(e) => setDescription(e.target.value)} />
      </Field>
      <div className="form-grid two">
        <Field label="Features" hint="One per line.">
          <textarea rows={5} value={features} onChange={(e) => setFeatures(e.target.value)} />
        </Field>
        <Field label="Approved claims" hint="One per line. Facts you can prove, such as burn time. Claims not listed here get flagged.">
          <textarea rows={5} value={claims} onChange={(e) => setClaims(e.target.value)} />
        </Field>
      </div>
      <div className="form-grid two">
        <Field label="Product page URL (optional)">
          <input value={url} onChange={(e) => setUrl(e.target.value)} />
        </Field>
        <Field label="Internal notes (optional)">
          <input value={notes} onChange={(e) => setNotes(e.target.value)} />
        </Field>
      </div>
      <div className="row end">
        <Button variant="ghost" onClick={onClose}>
          Close
        </Button>
        <Button busy={busy} disabled={!name.trim() || !description.trim() || (!saved && !id)} onClick={() => void save()}>
          {saved ? "Save changes" : "Create product"}
        </Button>
      </div>

      <hr />
      <h3>Photos</h3>
      {saved ? (
        <PhotoManager product={saved} onChanged={() => void refreshPhotos()} />
      ) : (
        <p className="muted">Create the product first, then add photos here.</p>
      )}
    </Modal>
  );
}

function PhotoManager({ product, onChanged }: { product: Product; onChanged: () => void }) {
  const { api, toast } = useApp();
  const input = useRef<HTMLInputElement>(null);
  const [over, setOver] = useState(false);
  const [busy, setBusy] = useState(false);

  async function upload(files: FileList | File[]) {
    setBusy(true);
    for (const f of Array.from(files)) {
      try {
        await api.uploadImage(product.product_id, f);
      } catch (e) {
        toast(`${f.name}: ${errMsg(e)}`, "error");
      }
    }
    setBusy(false);
    onChanged();
  }

  const onDrop = (e: DragEvent) => {
    e.preventDefault();
    setOver(false);
    void upload(e.dataTransfer.files);
  };

  return (
    <>
      <div
        className={`drop${over ? " over" : ""}`}
        onDragOver={(e) => {
          e.preventDefault();
          setOver(true);
        }}
        onDragLeave={() => setOver(false)}
        onDrop={onDrop}
        onClick={() => input.current?.click()}
        role="button"
        tabIndex={0}
        onKeyDown={(e) => (e.key === "Enter" || e.key === " ") && input.current?.click()}
      >
        {busy ? <Spinner label="Uploading" /> : <span>Drop photos here or click to choose (JPEG, PNG, WEBP)</span>}
        <input ref={input} type="file" accept="image/jpeg,image/png,image/webp" multiple hidden onChange={(e) => e.target.files && void upload(e.target.files)} />
      </div>
      <p className="hint">Location data in photos is removed on upload. Clear, well-lit shots with empty space for text work best for graphics.</p>
      <div className="thumbs">
        {product.image_files.map((name) => (
          <figure key={name} className="thumb">
            <BlobImg path={`/products/${product.product_id}/images/${name}`} alt="Product photo" />
            <button
              className="icon-btn remove"
              aria-label="Remove photo"
              onClick={async () => {
                try {
                  await api.deleteImage(product.product_id, name);
                  onChanged();
                } catch (e) {
                  toast(errMsg(e), "error");
                }
              }}
            >
              ×
            </button>
          </figure>
        ))}
      </div>
    </>
  );
}
