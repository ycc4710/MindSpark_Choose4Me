"""Split the shopper's must-have box into separate must-haves.

Separators: new lines, commas, semicolons and sentence-ending periods
(English and Chinese forms). Numbers such as "1,000" and "4.5", and
abbreviations such as "U.S." are kept whole.
"""
from __future__ import annotations

import re

_SEPARATOR = re.compile(
    r"\n+"
    r"|(?<!\d)[,，]|[,，](?!\d)"          # comma, unless between digits (1,000)
    r"|[;；。！!？?]"                     # semicolons, Chinese full stop, ! and ?
    r"|(?<=[a-z0-9)\"'”])\.(?=\s|$)"      # English full stop ending a sentence (not 4.5, not U.S.)
)


def split_must_haves(text: str) -> list[str]:
    parts = (p.strip(" \t.。-–•*") for p in _SEPARATOR.split(text or ""))
    return [p for p in parts if p]
