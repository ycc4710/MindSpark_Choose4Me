"""QR code for the friend link, made locally (the link never goes to a third-party service)."""
from __future__ import annotations

import io

import segno


def qr_png(url: str, scale: int = 8) -> bytes:
    """Black-on-white PNG of `url` with the standard quiet zone."""
    buf = io.BytesIO()
    segno.make(url, error="m").save(buf, kind="png", scale=scale, border=4, dark="#16161d", light="#ffffff")
    return buf.getvalue()
