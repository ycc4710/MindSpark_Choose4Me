"""One vote per browser: a random voter id kept in the friend's browser storage.

Refreshing or reopening the poll link keeps the same id, so the database's
one-submission-per-(poll, voter) rule holds. Another browser or a private window
still gets a new id; no login and no personal data are needed.
"""
from __future__ import annotations

import streamlit as st

_JS = """
export default function({data, setStateValue}) {
  const KEY = 'c4m_voter_id';
  const make = () => (crypto.randomUUID ? crypto.randomUUID() : Math.random().toString(36).slice(2) + Date.now().toString(36));
  let id = null;
  try { id = localStorage.getItem(KEY); if (!id) { id = make(); localStorage.setItem(KEY, id); } }
  catch (_) { id = id || make(); }  // storage blocked: fall back to a one-off id
  if (data.current !== id) setStateValue('id', id);
}
"""
_voter = st.components.v2.component("c4m_voter_id", html="<span></span>", css=":host{display:none}", js=_JS)


def browser_voter_id() -> str | None:
    """The friend's browser id, or None on the very first run (the page reruns once it arrives)."""
    current = st.session_state.get("_browser_voter_id")
    result = _voter(key="c4m_voter_id", data={"current": current}, default={"id": current},
                    height=0, on_id_change=lambda: None)
    vid = getattr(result, "id", None) or current
    if vid:
        st.session_state["_browser_voter_id"] = vid
    return vid
