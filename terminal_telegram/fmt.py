"""Markdown -> Telegram entities with table flattening and plain-text fallback."""
from __future__ import annotations

import asyncio
import re

LIMIT = 4000
_SEP = re.compile(r"^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$")
_FIELDS = ("type", "offset", "length", "url", "language", "custom_emoji_id")


def _cells(line: str) -> list[str]:
    return [c.strip() for c in line.strip().strip("|").split("|")]


def flatten_tables(md: str) -> str:
    """Convert Markdown tables into bullet lists because Telegram has no native tables."""
    lines, out, i = md.split("\n"), [], 0
    while i < len(lines):
        if "|" in lines[i] and i + 1 < len(lines) and _SEP.match(lines[i + 1]):
            head = _cells(lines[i])
            i += 2
            while i < len(lines) and lines[i].strip() and "|" in lines[i]:
                row = _cells(lines[i])
                i += 1
                if any(row):
                    block = [f"• **{row[0]}**" if row[0] else "•"]
                    block += [f"  {h}: {c}" if h else f"  {c}" for h, c in zip(head[1:], row[1:]) if c]
                    out.append("\n".join(block))
            out.append("")
            continue
        out.append(lines[i])
        i += 1
    return "\n".join(out)


def plain_segments(text: str, limit: int = LIMIT) -> list[tuple[str, list[dict]]]:
    return [(text[i : i + limit], []) for i in range(0, max(len(text), 1), limit)]


def segments(text: str) -> list[tuple[str, list[dict]]]:
    """Return list of (text, entities) chunks ready for sendMessage, each <= 4096 chars."""
    text = flatten_tables(text)
    try:
        import telegramify_markdown as tgmd  # type: ignore

        parts = asyncio.run(
            tgmd.telegramify(text, max_message_length=LIMIT, min_file_lines=0, render_mermaid=False)
        )
        out: list[tuple[str, list[dict]]] = []
        for p in parts:
            if isinstance(p, tgmd.Text):
                ents = []
                for e in p.entities:
                    d = e.to_dict()
                    ents.append({k: d[k] for k in _FIELDS if d.get(k) is not None})
                out.append((p.text, ents))
        if out:
            return out
    except Exception:
        pass
    return plain_segments(text)
