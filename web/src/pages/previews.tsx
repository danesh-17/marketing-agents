import type { EmailContent, GoogleContent, MetaContent, SeoContent, SocialContent } from "../types";
import { BlobImg } from "../ui";

const PLATFORM_NAME = { instagram: "Instagram", linkedin: "LinkedIn", x: "X" } as const;
const X_LIMIT = 280;

export function SocialPreview({ c, graphicPath, company }: { c: SocialContent; graphicPath: string | null; company: string }) {
  const tags = c.hashtags.map((t) => `#${t}`).join(" ");
  const total = c.caption.length + (tags ? tags.length + 2 : 0);
  return (
    <div className={`social ${c.platform}`}>
      <div className="social-head">
        <span className="avatar" aria-hidden="true">
          {company.slice(0, 1).toUpperCase()}
        </span>
        <div>
          <strong>{company}</strong>
          <div className="muted small">{PLATFORM_NAME[c.platform]} preview</div>
        </div>
      </div>
      {graphicPath ? <BlobImg path={graphicPath} alt={c.alt_text} className="graphic" /> : <div className="alert warn">No graphic was created for this post.</div>}
      <p className="caption">{c.caption}</p>
      {tags && <p className="tags">{tags}</p>}
      <div className="muted small">
        {c.platform === "x" ? (
          <span className={total > X_LIMIT ? "over" : ""}>
            {total}/{X_LIMIT} characters
          </span>
        ) : (
          <span>{total} characters</span>
        )}
        {" · "}Headline: “{c.headline}” · Button: “{c.cta}”
      </div>
      <details className="small">
        <summary>Alt text</summary>
        {c.alt_text}
      </details>
    </div>
  );
}

export function SeoPreview({ c, website }: { c: SeoContent; website: string }) {
  const host = website.replace(/^https?:\/\//, "") || "yourstore.com";
  return (
    <div>
      <div className="serp">
        <div className="serp-url">{host}</div>
        <div className="serp-title">{c.title_tag}</div>
        <div className="serp-desc">{c.meta_description}</div>
        <div className="muted small">
          Title {c.title_tag.length}/60 · Description {c.meta_description.length}/160
        </div>
      </div>
      <h4>Short description</h4>
      <p>{c.short_description}</p>
      <h4>Long description</h4>
      <p className="prewrap">{c.long_description}</p>
      <h4>Highlights</h4>
      <ul>
        {c.bullet_points.map((b) => (
          <li key={b}>{b}</li>
        ))}
      </ul>
      <div className="chips">
        {c.keywords.map((k) => (
          <span key={k} className="chip">
            {k}
          </span>
        ))}
      </div>
    </div>
  );
}

export function EmailPreview({ c }: { c: EmailContent }) {
  return (
    <div className="email">
      <div className="inbox-row">
        <strong>{c.subject}</strong>
        <span className="muted"> — {c.preview_text}</span>
      </div>
      <div className="muted small">
        {c.kind} email · subject {c.subject.length}/60
      </div>
      <pre className="mail-body">{c.body_text}</pre>
      <span className="pill-btn">{c.cta_text}</span>
    </div>
  );
}

function Counted({ text, max }: { text: string; max: number }) {
  return (
    <li>
      {text}
      <span className={`count${text.length > max ? " over" : ""}`}>
        {text.length}/{max}
      </span>
    </li>
  );
}

export function GooglePreview({ c }: { c: GoogleContent }) {
  return (
    <div>
      <h4>Headlines ({c.headlines.length})</h4>
      <ul className="counted">
        {c.headlines.map((h) => (
          <Counted key={h} text={h} max={30} />
        ))}
      </ul>
      <h4>Descriptions ({c.descriptions.length})</h4>
      <ul className="counted">
        {c.descriptions.map((d) => (
          <Counted key={d} text={d} max={90} />
        ))}
      </ul>
    </div>
  );
}

export function MetaPreview({ c }: { c: MetaContent }) {
  return (
    <div className="meta-ad">
      <p>{c.primary_text}</p>
      <div className="meta-card">
        <div>
          <strong>{c.headline}</strong>
          <div className="muted small">{c.description}</div>
        </div>
        <span className="pill-btn">{c.cta.replace(/_/g, " ")}</span>
      </div>
      <div className="muted small">
        Primary {c.primary_text.length}/125 · Headline {c.headline.length}/40
      </div>
    </div>
  );
}
