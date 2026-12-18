"""Per-company SQLite store for runs, assets and the audit log."""

import json
import sqlite3
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

from market_agents.models import Asset, Run

SCHEMA = """
CREATE TABLE IF NOT EXISTS runs(
  id TEXT PRIMARY KEY, product_id TEXT NOT NULL, status TEXT NOT NULL, created_at TEXT NOT NULL,
  summary TEXT NOT NULL DEFAULT '{}', errors TEXT NOT NULL DEFAULT '[]');
CREATE TABLE IF NOT EXISTS assets(
  id TEXT PRIMARY KEY, run_id TEXT NOT NULL, product_id TEXT NOT NULL, kind TEXT NOT NULL, channel TEXT NOT NULL,
  content TEXT NOT NULL, graphic TEXT, status TEXT NOT NULL, flags TEXT NOT NULL DEFAULT '[]',
  version INTEGER NOT NULL DEFAULT 1, parent_id TEXT, created_at TEXT NOT NULL,
  reviewed_by TEXT, reviewed_at TEXT, review_note TEXT);
CREATE INDEX IF NOT EXISTS idx_assets_run ON assets(run_id);
CREATE INDEX IF NOT EXISTS idx_assets_status ON assets(status);
CREATE TABLE IF NOT EXISTS audit(
  id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT NOT NULL, actor TEXT NOT NULL, action TEXT NOT NULL,
  detail TEXT NOT NULL);
"""


def now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


class Db:
    def __init__(self, path: Path):
        self.path = Path(path)
        with self._conn() as c:
            c.executescript(SCHEMA)

    @contextmanager
    def _conn(self):
        conn = sqlite3.connect(self.path, timeout=30)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    # ------------------------------------------------------------- runs

    def add_run(self, run_id: str, product_id: str, status: str = "running") -> None:
        with self._conn() as c:
            c.execute("INSERT INTO runs(id, product_id, status, created_at) VALUES (?,?,?,?)",
                      (run_id, product_id, status, now()))

    def finish_run(self, run_id: str, status: str, summary: dict, errors: list[str]) -> None:
        with self._conn() as c:
            c.execute("UPDATE runs SET status=?, summary=?, errors=? WHERE id=?",
                      (status, json.dumps(summary), json.dumps(errors), run_id))

    def get_run(self, run_id: str) -> Run | None:
        with self._conn() as c:
            r = c.execute("SELECT * FROM runs WHERE id=?", (run_id,)).fetchone()
        if not r:
            return None
        return Run(id=r["id"], product_id=r["product_id"], status=r["status"], created_at=r["created_at"],
                   summary=json.loads(r["summary"]), errors=json.loads(r["errors"]))

    def list_runs(self) -> list[Run]:
        with self._conn() as c:
            rows = c.execute("SELECT id FROM runs ORDER BY created_at DESC").fetchall()
        return [r for r in (self.get_run(x["id"]) for x in rows) if r]

    # ------------------------------------------------------------- assets

    @staticmethod
    def _asset(r: sqlite3.Row) -> Asset:
        return Asset(
            id=r["id"], run_id=r["run_id"], product_id=r["product_id"], kind=r["kind"], channel=r["channel"],
            content=json.loads(r["content"]), graphic=r["graphic"], status=r["status"], flags=json.loads(r["flags"]),
            version=r["version"], parent_id=r["parent_id"], created_at=r["created_at"], reviewed_by=r["reviewed_by"],
            reviewed_at=r["reviewed_at"], review_note=r["review_note"],
        )

    def add_asset(self, a: Asset) -> None:
        with self._conn() as c:
            c.execute(
                "INSERT INTO assets(id, run_id, product_id, kind, channel, content, graphic, status, flags, version,"
                " parent_id, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                (a.id, a.run_id, a.product_id, a.kind, a.channel, json.dumps(a.content), a.graphic, a.status,
                 json.dumps(a.flags), a.version, a.parent_id, a.created_at),
            )

    def get_asset(self, asset_id: str) -> Asset | None:
        with self._conn() as c:
            r = c.execute("SELECT * FROM assets WHERE id=?", (asset_id,)).fetchone()
        return self._asset(r) if r else None

    def list_assets(self, run_id: str | None = None, status: str | None = None,
                    product_id: str | None = None) -> list[Asset]:
        q, args = "SELECT * FROM assets WHERE 1=1", []
        for col, val in (("run_id", run_id), ("status", status), ("product_id", product_id)):
            if val is not None:
                q += f" AND {col}=?"  # col comes from the fixed tuple above, never from user input
                args.append(val)
        with self._conn() as c:
            rows = c.execute(q + " ORDER BY created_at, id", args).fetchall()
        return [self._asset(r) for r in rows]

    def set_review(self, asset_id: str, status: str, reviewer: str, note: str | None) -> None:
        with self._conn() as c:
            c.execute("UPDATE assets SET status=?, reviewed_by=?, reviewed_at=?, review_note=? WHERE id=?",
                      (status, reviewer, now(), note, asset_id))

    def set_status(self, asset_id: str, status: str) -> None:
        with self._conn() as c:
            c.execute("UPDATE assets SET status=? WHERE id=?", (status, asset_id))

    # ------------------------------------------------------------- audit

    def audit(self, actor: str, action: str, detail: dict) -> None:
        with self._conn() as c:
            c.execute("INSERT INTO audit(ts, actor, action, detail) VALUES (?,?,?,?)",
                      (now(), actor, action, json.dumps(detail)))

    def list_audit(self, limit: int = 200) -> list[dict]:
        with self._conn() as c:
            rows = c.execute("SELECT ts, actor, action, detail FROM audit ORDER BY id DESC LIMIT ?",
                             (limit,)).fetchall()
        return [{"ts": r["ts"], "actor": r["actor"], "action": r["action"], "detail": json.loads(r["detail"])}
                for r in rows]

