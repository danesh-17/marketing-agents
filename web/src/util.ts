import type { Asset } from "./types";

export function errMsg(e: unknown): string {
  return e instanceof Error ? e.message : String(e);
}

export function slugify(text: string): string {
  return text
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-+|-+$/g, "")
    .slice(0, 40);
}

export const lines = (text: string): string[] =>
  text
    .split("\n")
    .map((s) => s.trim())
    .filter(Boolean);

export const splitList = (text: string): string[] =>
  text
    .split(/[\n,]/)
    .map((s) => s.trim())
    .filter(Boolean);

export function timeAgo(iso: string): string {
  const diff = Date.now() - new Date(iso).getTime();
  const m = Math.round(diff / 60000);
  if (m < 1) return "just now";
  if (m < 60) return `${m} min ago`;
  const h = Math.round(m / 60);
  if (h < 24) return `${h} h ago`;
  return new Date(iso).toLocaleDateString();
}

// ---- WCAG contrast, used on the Brand page to warn about unreadable color pairs

const HEX = /^#[0-9a-fA-F]{6}$/;
export const isHex = (v: string): boolean => HEX.test(v);

function channel(c: number): number {
  const s = c / 255;
  return s <= 0.03928 ? s / 12.92 : ((s + 0.055) / 1.055) ** 2.4;
}

function luminance(hex: string): number {
  const n = parseInt(hex.slice(1), 16);
  return 0.2126 * channel((n >> 16) & 255) + 0.7152 * channel((n >> 8) & 255) + 0.0722 * channel(n & 255);
}

export function contrastRatio(a: string, b: string): number {
  if (!isHex(a) || !isHex(b)) return 1;
  const la = luminance(a);
  const lb = luminance(b);
  return (Math.max(la, lb) + 0.05) / (Math.min(la, lb) + 0.05);
}

// ---- plain-text version of an asset for the Copy button

export function assetToText(a: Asset): string {
  switch (a.kind) {
    case "social_post": {
      const tags = a.content.hashtags.map((t) => `#${t}`).join(" ");
      return `${a.content.caption}${tags ? `\n\n${tags}` : ""}`;
    }
    case "seo":
      return [
        a.content.title_tag,
        a.content.meta_description,
        "",
        a.content.short_description,
        "",
        a.content.long_description,
        "",
        ...a.content.bullet_points.map((b) => `- ${b}`),
        "",
        `Keywords: ${a.content.keywords.join(", ")}`,
      ].join("\n");
    case "email":
      return `Subject: ${a.content.subject}\nPreview: ${a.content.preview_text}\n\n${a.content.body_text}\n\n[${a.content.cta_text}]`;
    case "google_ads":
      return `Headlines:\n${a.content.headlines.map((h) => `- ${h}`).join("\n")}\n\nDescriptions:\n${a.content.descriptions
        .map((d) => `- ${d}`)
        .join("\n")}`;
    case "meta_ad":
      return `${a.content.primary_text}\n\n${a.content.headline}\n${a.content.description}\n[${a.content.cta}]`;
  }
}

export const KIND_LABEL: Record<Asset["kind"], string> = {
  social_post: "Social post",
  seo: "SEO copy",
  email: "Email",
  google_ads: "Google ads",
  meta_ad: "Meta ad",
};
