# -*- coding: utf-8 -*-
"""解释历史记录（JSONL，保存在 %APPDATA%\\XuanCiAgent\\history.jsonl）。"""
from __future__ import annotations

import json
import threading
import time
import uuid
from pathlib import Path

import config as cfgmod


def _new_id() -> str:
    return time.strftime("%Y%m%d%H%M%S") + "-" + uuid.uuid4().hex[:6]


class HistoryStore:
    def __init__(self, path: Path | None = None, max_items: int = 200,
                 enabled: bool = True):
        self.path = Path(path or (cfgmod.APP_DIR / "history.jsonl"))
        self.max_items = max(20, int(max_items or 200))
        self.enabled = bool(enabled)
        self._lock = threading.Lock()

    # ------------------------------------------------------------------ #
    def _read_all(self) -> list[dict]:
        if not self.path.exists():
            return []
        records: list[dict] = []
        try:
            with self.path.open("r", encoding="utf-8") as fh:
                for line in fh:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        rec = json.loads(line)
                    except Exception:
                        continue
                    if isinstance(rec, dict) and rec.get("id"):
                        records.append(rec)
        except Exception:
            return records
        return records

    def _write_all(self, records: list[dict]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        with tmp.open("w", encoding="utf-8") as fh:
            for rec in records:
                fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
        tmp.replace(self.path)

    # ------------------------------------------------------------------ #
    def load(self, query: str = "", limit: int | None = None) -> list[dict]:
        with self._lock:
            records = self._read_all()
        records.sort(key=lambda r: r.get("updated") or r.get("created") or 0,
                     reverse=True)
        if query:
            q = query.lower().strip()
            records = [r for r in records if q in self._record_text(r)]
        if limit:
            records = records[:limit]
        return records

    @staticmethod
    def _record_text(rec: dict) -> str:
        parts = [rec.get("selection") or "", rec.get("answer") or "",
                 rec.get("model") or ""]
        for turn in rec.get("turns") or []:
            if isinstance(turn, dict):
                parts.append(turn.get("content") or "")
        return "\n".join(parts).lower()

    def get(self, record_id: str) -> dict | None:
        for rec in self.load():
            if rec.get("id") == record_id:
                return rec
        return None

    def upsert(self, record: dict) -> str:
        """新增或更新一条记录，返回记录 id。history 关闭时仅返回 id。"""
        rec = dict(record)
        rec_id = rec.get("id") or _new_id()
        rec["id"] = rec_id
        now = time.time()
        rec.setdefault("created", now)
        rec["updated"] = now
        if not self.enabled:
            return rec_id
        with self._lock:
            records = self._read_all()
            for idx, old in enumerate(records):
                if old.get("id") == rec_id:
                    rec["created"] = old.get("created", rec.get("created", now))
                    records[idx] = rec
                    break
            else:
                records.append(rec)
            records.sort(key=lambda r: r.get("updated") or r.get("created") or 0,
                         reverse=True)
            if len(records) > self.max_items:
                records = records[:self.max_items]
            self._write_all(records)
        return rec_id

    def delete(self, record_id: str) -> None:
        with self._lock:
            records = [r for r in self._read_all() if r.get("id") != record_id]
            self._write_all(records)

    def clear(self) -> None:
        with self._lock:
            self._write_all([])

    def count(self) -> int:
        with self._lock:
            return len(self._read_all())
