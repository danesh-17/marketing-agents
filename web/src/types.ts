export type Channel = "social" | "seo" | "email" | "ads";
export type Platform = "instagram" | "linkedin" | "x";
export type AssetStatus = "pending" | "approved" | "rejected" | "superseded";
export type RunStatus = "running" | "done" | "done_with_errors" | "failed";

export interface Colors {
  primary: string;
  secondary: string;
  accent: string;
  text: string;
}

export interface Brand {
  company_name: string;
  tagline: string;
  voice: string;
  audience: string;
  colors: Colors;
  banned_words: string[];
  brand_hashtags: string[];
  website: string;
  postal_address: string;
  required_disclaimer: string;
  logo_file: string | null;
  font_file: string | null;
  language: string;
}

export interface Product {
  product_id: string;
  name: string;
  category: string;
  description: string;
  features: string[];
  price: string;
  url: string;
  approved_claims: string[];
  notes: string;
  image_files: string[];
}

export interface SocialContent {
  type: "social_post";
  platform: Platform;
  image_file: string;
  headline: string;
  caption: string;
  hashtags: string[];
  cta: string;
  alt_text: string;
}
export interface SeoContent {
  type: "seo";
  title_tag: string;
  meta_description: string;
  short_description: string;
  long_description: string;
  bullet_points: string[];
  keywords: string[];
}
export interface EmailContent {
  type: "email";
  kind: "launch" | "benefits" | "reminder";
  subject: string;
  preview_text: string;
  body_text: string;
  cta_text: string;
}
export interface GoogleContent {
  type: "google_ads";
  headlines: string[];
  descriptions: string[];
}
export interface MetaContent {
  type: "meta_ad";
  primary_text: string;
  headline: string;
  description: string;
  cta: string;
}

interface AssetBase {
  id: string;
  run_id: string;
  product_id: string;
  channel: string;
  graphic: string | null;
  status: AssetStatus;
  flags: string[];
  version: number;
  parent_id: string | null;
  created_at: string;
  reviewed_by: string | null;
  reviewed_at: string | null;
  review_note: string | null;
}

export type Asset = AssetBase &
  (
    | { kind: "social_post"; content: SocialContent }
    | { kind: "seo"; content: SeoContent }
    | { kind: "email"; content: EmailContent }
    | { kind: "google_ads"; content: GoogleContent }
    | { kind: "meta_ad"; content: MetaContent }
  );
export type AssetKind = Asset["kind"];

export interface Run {
  id: string;
  product_id: string;
  status: RunStatus;
  created_at: string;
  summary: { assets?: number; images_analyzed?: number; attempts?: Record<string, number> };
  errors: string[];
}

export interface AuditEntry {
  ts: string;
  actor: string;
  action: string;
  detail: Record<string, unknown>;
}

export interface Session {
  companyId: string;
  apiKey: string;
  reviewer: string;
}
