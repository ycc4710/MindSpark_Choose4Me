"""Persistent poll storage in Supabase (Postgres), used when SUPABASE_URL and SUPABASE_KEY are set.

Same functions as core/storage.py, so the app does not change. Polls, votes and the private
results link survive app reboots and redeploys on Streamlit Community Cloud.

Talks to Supabase's REST API with `requests` (already in requirements.txt): no new dependency.
Use the project's SECRET key (sb_secret_... or the legacy service_role key). It stays in
Streamlit Secrets, never in the repo or the browser. Create the tables with docs/supabase_setup.sql.
"""
from __future__ import annotations

import json
import os
import secrets

import requests

from .schemas import Brief, Comment, Product

TIMEOUT = 20


def _base() -> str:
    return os.environ["SUPABASE_URL"].strip().rstrip("/") + "/rest/v1"


def _headers(extra: dict | None = None) -> dict:
    key = os.environ["SUPABASE_KEY"].strip()
    h = {"apikey": key, "Content-Type": "application/json"}
    if not key.startswith("sb_"):  # legacy JWT keys also go in Authorization
        h["Authorization"] = f"Bearer {key}"
    return {**h, **(extra or {})}


def _get(table: str, params: dict) -> list[dict]:
    r = requests.get(f"{_base()}/{table}", headers=_headers(), params=params, timeout=TIMEOUT)
    r.raise_for_status()
    return r.json()


def _insert(table: str, rows, prefer: str = "return=minimal") -> list[dict]:
    r = requests.post(f"{_base()}/{table}", headers=_headers({"Prefer": prefer}),
                      data=json.dumps(rows, ensure_ascii=False), timeout=TIMEOUT)
    r.raise_for_status()
    return r.json() if r.content else []


def create_poll(brief: Brief, product: Product | list[Product]) -> str:
    products = product if isinstance(product, list) else [product]
    if not products:
        raise ValueError("A poll requires a product.")
    poll_id, result_id = secrets.token_urlsafe(24), secrets.token_urlsafe(32)
    _insert("polls", {"poll_id": poll_id, "result_id": result_id,
                      "brief": brief.model_dump_json(),
                      "products": json.dumps([p.model_dump() for p in products], ensure_ascii=False)})
    return poll_id


def result_token_for_created_poll(poll_id: str) -> str | None:
    rows = _get("polls", {"select": "result_id", "poll_id": f"eq.{poll_id}"})
    return rows[0]["result_id"] if rows else None


def poll_for_result(result_id: str) -> str | None:
    rows = _get("polls", {"select": "poll_id", "result_id": f"eq.{result_id}"})
    return rows[0]["poll_id"] if rows else None


def load_poll(poll_id: str):
    loaded = load_products(poll_id)
    if not loaded:
        return None
    brief, products, comments = loaded
    return brief, products[0], comments


def load_products(poll_id: str, *, include_comments: bool = True):
    rows = _get("polls", {"select": "brief,products", "poll_id": f"eq.{poll_id}"})
    if not rows:
        return None
    comments = _get("comments", {"select": "id,payload", "poll_id": f"eq.{poll_id}",
                                 "order": "id.asc"}) if include_comments else []
    return (Brief.model_validate_json(rows[0]["brief"]),
            [Product(**x) for x in json.loads(rows[0]["products"])],
            [Comment(**{**json.loads(c["payload"]), "id": f"c{c['id']}"}) for c in comments])


def add_comment(poll_id: str, author: str, vote: str, text: str, product_index: int = 0, *,
                requirement_ids=None, over_budget=False, voter_id=None) -> None:
    add_comments(poll_id, author, [(product_index, vote, text, requirement_ids or [], over_budget)],
                 voter_id=voter_id)


def add_comments(poll_id: str, author: str, votes: list[tuple], *, voter_id=None) -> None:
    rows = _get("polls", {"select": "brief,products", "poll_id": f"eq.{poll_id}"})
    if not rows:
        raise ValueError("Poll not found.")
    count = len(json.loads(rows[0]["products"]))
    valid_ids = {m.id for m in Brief.model_validate_json(rows[0]["brief"]).must_haves}
    records = []
    for entry in votes:
        product_index, vote, text = entry[:3]
        ids, over = entry[3:] if len(entry) == 5 else ([], False)
        if not 0 <= product_index < count:
            raise ValueError("Invalid product.")
        payload = Comment(id="", author=author or "friend", vote=vote, text=text,
                          product_index=product_index, requirement_ids=[x for x in ids if x in valid_ids],
                          over_budget=bool(over)).model_dump_json()
        records.append({"poll_id": poll_id, "payload": payload})
    if voter_id:
        # The primary key (poll_id, voter_id) makes a second submit from the same friend a no-op.
        claimed = _insert("submissions", {"poll_id": poll_id, "voter_id": voter_id},
                          prefer="resolution=ignore-duplicates,return=representation")
        if not claimed:
            return
    _insert("comments", records)


def has_submitted(poll_id: str, voter_id: str) -> bool:
    return bool(_get("submissions", {"select": "voter_id", "poll_id": f"eq.{poll_id}", "voter_id": f"eq.{voter_id}"}))


def submission_count(poll_id: str) -> int:
    r = requests.get(f"{_base()}/submissions", headers=_headers({"Prefer": "count=exact", "Range": "0-0"}),
                     params={"select": "voter_id", "poll_id": f"eq.{poll_id}"}, timeout=TIMEOUT)
    r.raise_for_status()
    total = r.headers.get("Content-Range", "*/0").rsplit("/", 1)[-1]
    return int(total) if total.isdigit() else len(r.json())
