"""Supabase storage: same behaviour as the local SQLite storage, checked against a fake REST server."""
import json
import re

import pytest

from core import storage_remote as remote
from core.schemas import Brief, MustHave, Product


class FakeSupabase:
    """Just enough of PostgREST for storage_remote: eq filters, insert, ignore-duplicates, count."""

    def __init__(self):
        self.tables = {"polls": [], "comments": [], "submissions": []}
        self.next_id = 1

    def _rows(self, table, params):
        rows = self.tables[table]
        for k, v in params.items():
            if k not in ("select", "order") and v.startswith("eq."):
                rows = [r for r in rows if str(r[k]) == v[3:]]
        return rows

    def get(self, url, headers=None, params=None, timeout=None):
        table = url.rsplit("/", 1)[-1]
        rows = self._rows(table, params or {})
        return Resp(rows, {"Content-Range": f"0-0/{len(rows)}"})

    def post(self, url, headers=None, data=None, timeout=None):
        table = url.rsplit("/", 1)[-1]
        new = json.loads(data)
        new = new if isinstance(new, list) else [new]
        out = []
        for row in new:
            if table == "submissions" and any(r == row for r in self.tables[table]):
                continue
            if table == "comments":
                row = {**row, "id": self.next_id}
                self.next_id += 1
            self.tables[table].append(row)
            out.append(row)
        return Resp(out if "return=representation" in headers.get("Prefer", "") else None)


class Resp:
    def __init__(self, body, headers=None):
        self.body, self.headers = body, headers or {}
        self.content = b"" if body is None else b"x"

    def raise_for_status(self):
        pass

    def json(self):
        return self.body


@pytest.fixture
def fake(monkeypatch):
    f = FakeSupabase()
    monkeypatch.setenv("SUPABASE_URL", "https://example.supabase.co")
    monkeypatch.setenv("SUPABASE_KEY", "sb_secret_test")
    monkeypatch.setattr(remote.requests, "get", f.get)
    monkeypatch.setattr(remote.requests, "post", f.post)
    return f


BRIEF = Brief(intended_use="winter commute", must_haves=[MustHave(id="m1", text="has a hood")])


def test_poll_round_trip_and_one_submit_per_friend(fake):
    pid = remote.create_poll(BRIEF, [Product(title="A"), Product(title="B")])
    rid = remote.result_token_for_created_poll(pid)
    assert rid and remote.poll_for_result(rid) == pid
    remote.add_comments(pid, "Amy", [(1, "support", "warmer", ["m1", "bogus"], False)], voter_id="v1")
    remote.add_comments(pid, "Amy", [(0, "support", "again")], voter_id="v1")  # duplicate submit ignored
    brief, products, comments = remote.load_products(pid)
    assert [p.title for p in products] == ["A", "B"]
    assert [(c.id, c.product_index, c.requirement_ids) for c in comments] == [("c1", 1, ["m1"])]
    assert remote.submission_count(pid) == 1
    assert remote.load_poll(pid)[1].title == "A"


def test_missing_poll_and_bad_product(fake):
    assert remote.load_products("missing") is None
    assert remote.poll_for_result("missing") is None
    pid = remote.create_poll(BRIEF, Product(title="A"))
    with pytest.raises(ValueError):
        remote.add_comments(pid, "Amy", [(3, "support", "")])


def test_secret_key_only_in_apikey_header(monkeypatch):
    monkeypatch.setenv("SUPABASE_KEY", "sb_secret_x")
    assert "Authorization" not in remote._headers()
    monkeypatch.setenv("SUPABASE_KEY", "eyJlegacy")
    assert remote._headers()["Authorization"] == "Bearer eyJlegacy"


def test_has_submitted_matches_local_storage(fake):
    pid = remote.create_poll(Brief(intended_use="x"), Product(title="A"))
    assert not remote.has_submitted(pid, "browser-1")
    remote.add_comments(pid, "Ann", [(0, "support", "")], voter_id="browser-1")
    assert remote.has_submitted(pid, "browser-1") and not remote.has_submitted(pid, "browser-2")
