import type { Asset, AuditEntry, Brand, Channel, Product, Run, Session } from "./types";

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
    public code?: string,
  ) {
    super(message);
  }
}

function formatDetail(detail: unknown): string {
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    return detail
      .map((d: { loc?: unknown[]; msg?: string }) => `${(d.loc ?? []).slice(1).join(".")}: ${d.msg ?? "invalid"}`)
      .join("; ");
  }
  return "Request failed";
}

export function createApi(s: Session) {
  const base = `/c/${encodeURIComponent(s.companyId)}`;

  async function raw(path: string, init: RequestInit = {}): Promise<Response> {
    const headers = new Headers(init.headers);
    headers.set("X-API-Key", s.apiKey);
    if (init.body && !(init.body instanceof FormData) && !headers.has("Content-Type")) {
      headers.set("Content-Type", "application/json");
    }
    const res = await fetch(base + path, { ...init, headers });
    if (!res.ok) {
      let message = res.statusText || `HTTP ${res.status}`;
      let code: string | undefined;
      try {
        const body = (await res.json()) as { detail?: unknown; code?: string };
        message = formatDetail(body.detail);
        code = body.code;
      } catch {
        /* body was not JSON */
      }
      throw new ApiError(res.status, message, code);
    }
    return res;
  }

  const json = async <T>(path: string, init?: RequestInit): Promise<T> => (await raw(path, init)).json() as Promise<T>;
  const post = <T>(path: string, body: unknown) => json<T>(path, { method: "POST", body: JSON.stringify(body) });
  const file = (f: File) => {
    const fd = new FormData();
    fd.append("file", f);
    return fd;
  };

  return {
    brand: () => json<Brand>("/brand"),
    saveBrand: (b: Brand) => json<Brand>("/brand", { method: "PUT", body: JSON.stringify(b) }),
    uploadLogo: (f: File) => json<Brand>("/logo", { method: "PUT", body: file(f) }),

    products: () => json<Product[]>("/products"),
    product: (id: string) => json<Product>(`/products/${id}`),
    createProduct: (p: Product) => post<Product>("/products", p),
    updateProduct: (p: Product) => json<Product>(`/products/${p.product_id}`, { method: "PUT", body: JSON.stringify(p) }),
    uploadImage: (id: string, f: File) => json<{ image_file: string }>(`/products/${id}/images`, { method: "POST", body: file(f) }),
    deleteImage: async (id: string, name: string) => {
      await raw(`/products/${id}/images/${name}`, { method: "DELETE" });
    },

    startCampaign: (id: string, channels: Channel[], postsPerPlatform?: number) =>
      post<{ run_id: string; status: string }>(`/products/${id}/campaigns`, {
        channels,
        posts_per_platform: postsPerPlatform ?? null,
      }),
    run: (id: string) => json<Run>(`/runs/${id}`),
    runs: () => json<Run[]>("/runs"),

    assets: () => json<Asset[]>("/assets"),
    approve: (id: string, acknowledgeFlags: boolean) =>
      post<Asset>(`/assets/${id}/approve`, { reviewer: s.reviewer, acknowledge_flags: acknowledgeFlags }),
    reject: (id: string, note: string) => post<Asset>(`/assets/${id}/reject`, { reviewer: s.reviewer, note }),
    revise: (id: string, feedback: string) => post<Asset>(`/assets/${id}/revise`, { reviewer: s.reviewer, feedback }),

    audit: () => json<AuditEntry[]>("/audit"),
    blob: async (path: string) => (await raw(path)).blob(),
    exportZip: async (runId?: string) => (await raw(`/export${runId ? `?run_id=${runId}` : ""}`)).blob(),
  };
}

export type Api = ReturnType<typeof createApi>;
