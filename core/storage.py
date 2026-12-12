"""Transactional local poll storage with separate voting and private result tokens.

SQLite serializes concurrent writers. Storage is local to one deployment and
may be reset by Streamlit Cloud. Older insecure JSON links are not accepted.
If SUPABASE_URL and SUPABASE_KEY are set (Streamlit Secrets), the same functions come from
core/storage_remote.py instead, so polls survive reboots and redeploys.
"""
from __future__ import annotations

import json
import os
import secrets
import sqlite3
from contextlib import contextmanager
from pathlib import Path

from .schemas import Brief, Comment, Product

POLLS_DIR = Path(__file__).resolve().parent.parent / "data" / "polls"


@contextmanager
def _db():
    POLLS_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(POLLS_DIR / "polls.sqlite3", timeout=30)
    try:
        conn.execute("PRAGMA busy_timeout=30000")
        conn.execute("PRAGMA foreign_keys=ON")
        conn.execute("""CREATE TABLE IF NOT EXISTS polls (
            poll_id TEXT PRIMARY KEY, result_id TEXT NOT NULL UNIQUE,
            brief TEXT NOT NULL, products TEXT NOT NULL)""")
        conn.execute("""CREATE TABLE IF NOT EXISTS comments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            poll_id TEXT NOT NULL REFERENCES polls(poll_id),
            payload TEXT NOT NULL)""")
        conn.execute("""CREATE TABLE IF NOT EXISTS submissions (
            poll_id TEXT NOT NULL REFERENCES polls(poll_id), voter_id TEXT NOT NULL,
            PRIMARY KEY(poll_id, voter_id))""")
        conn.commit()
        with conn:
            yield conn
    finally:
        conn.close()


def create_poll(brief: Brief, product: Product | list[Product]) -> str:
    products = product if isinstance(product, list) else [product]
    if not products:
        raise ValueError("A poll requires a product.")
    poll_id, result_id = secrets.token_urlsafe(24), secrets.token_urlsafe(32)
    with _db() as conn:
        conn.execute("INSERT INTO polls VALUES (?, ?, ?, ?)",
                     (poll_id, result_id, brief.model_dump_json(),
                      json.dumps([p.model_dump() for p in products], ensure_ascii=False)))
    return poll_id


def result_token_for_created_poll(poll_id: str) -> str | None:
    """Internal creator-session helper; never expose through the voting route."""
    with _db() as conn:
        row = conn.execute("SELECT result_id FROM polls WHERE poll_id=?", (poll_id,)).fetchone()
    return row[0] if row else None


def poll_for_result(result_id: str) -> str | None:
    with _db() as conn:
        row = conn.execute("SELECT poll_id FROM polls WHERE result_id=?", (result_id,)).fetchone()
    return row[0] if row else None


def load_poll(poll_id: str) -> tuple[Brief, Product, list[Comment]] | None:
    loaded = load_products(poll_id)
    if not loaded:
        return None
    brief, products, comments = loaded
    return brief, products[0], comments


def load_products(poll_id: str, *, include_comments: bool = True) -> tuple[Brief, list[Product], list[Comment]] | None:
    with _db() as conn:
        row = conn.execute("SELECT brief, products FROM polls WHERE poll_id=?", (poll_id,)).fetchone()
        if row is None:
            return None
        comments = conn.execute("SELECT id, payload FROM comments WHERE poll_id=? ORDER BY id",
                                (poll_id,)).fetchall() if include_comments else []
    return (Brief.model_validate_json(row[0]),
            [Product(**x) for x in json.loads(row[1])],
            [Comment(**{**json.loads(payload), "id": f"c{cid}"}) for cid, payload in comments])


def add_comment(poll_id: str, author: str, vote: str, text: str, product_index: int = 0, *, requirement_ids=None, over_budget=False, voter_id=None) -> None:
    add_comments(poll_id, author, [(product_index, vote, text, requirement_ids or [], over_budget)], voter_id=voter_id)


def add_comments(poll_id: str, author: str, votes: list[tuple], *, voter_id=None) -> None:
    with _db() as conn:
        row = conn.execute("SELECT products, brief FROM polls WHERE poll_id=?", (poll_id,)).fetchone()
        if row is None:
            raise ValueError("Poll not found.")
        count = len(json.loads(row[0]))
        valid_ids = {m.id for m in Brief.model_validate_json(row[1]).must_haves}
        records = []
        for entry in votes:
            product_index, vote, text = entry[:3]
            ids, over = entry[3:] if len(entry) == 5 else ([], False)
            if not 0 <= product_index < count:
                raise ValueError("Invalid product.")
            payload = Comment(id="", author=author or "friend", vote=vote, text=text,
                              product_index=product_index, requirement_ids=[x for x in ids if x in valid_ids],
                              over_budget=bool(over)).model_dump_json()
            records.append((poll_id, payload))
        if voter_id:
            claimed = conn.execute("INSERT OR IGNORE INTO submissions VALUES (?, ?)", (poll_id, voter_id))
            if claimed.rowcount == 0:
                return
        conn.executemany("INSERT INTO comments(poll_id, payload) VALUES (?, ?)", records)


def has_submitted(poll_id: str, voter_id: str) -> bool:
    with _db() as conn:
        return conn.execute("SELECT 1 FROM submissions WHERE poll_id=? AND voter_id=?",
                            (poll_id, voter_id)).fetchone() is not None


def submission_count(poll_id: str) -> int:
    with _db() as conn:
        return conn.execute("SELECT COUNT(*) FROM submissions WHERE poll_id=?", (poll_id,)).fetchone()[0]


# Persistent storage on Streamlit Cloud: same functions, stored in Supabase instead of the local disk.
if os.getenv("SUPABASE_URL") and os.getenv("SUPABASE_KEY"):
    from .storage_remote import (add_comment, add_comments, create_poll, load_poll,  # noqa: E402,F401
                                 has_submitted, load_products, poll_for_result, result_token_for_created_poll,
                                 submission_count)
