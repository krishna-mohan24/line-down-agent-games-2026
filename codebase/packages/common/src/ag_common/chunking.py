"""Split Markdown into retrieval-sized chunks.

Simple on purpose: split on headings, then pack paragraphs up to `max_chars`. Each chunk keeps the heading path it
came from, which makes search hits readable and helps the model cite the right section.
"""

from __future__ import annotations

import hashlib
import re

_HEADING = re.compile(r"^(#{1,6})\s+(.*)$")


def content_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _sections(markdown: str) -> list[tuple[str, str]]:
    """Return (heading path, body) pairs."""
    path: list[str] = []
    sections: list[tuple[str, str]] = []
    buf: list[str] = []

    def flush() -> None:
        body = "\n".join(buf).strip()
        if body:
            sections.append((" > ".join(path), body))
        buf.clear()

    for line in markdown.splitlines():
        m = _HEADING.match(line)
        if m:
            flush()
            level = len(m.group(1))
            path[:] = path[: level - 1] + [m.group(2).strip()]
            continue
        buf.append(line)
    flush()
    return sections


def chunk_markdown(markdown: str, title: str = "", max_chars: int = 2000) -> list[str]:
    """Chunk a Markdown document. Every chunk starts with its title and heading path."""
    chunks: list[str] = []
    for heading, body in _sections(markdown) or [("", markdown.strip())]:
        prefix = " > ".join(p for p in (title, heading) if p)
        prefix = f"{prefix}\n\n" if prefix else ""
        current = ""
        for para in re.split(r"\n\s*\n", body):
            para = para.strip()
            if not para:
                continue
            candidate = f"{current}\n\n{para}" if current else para
            if len(prefix) + len(candidate) <= max_chars:
                current = candidate
                continue
            if current:
                chunks.append(prefix + current)
            # a single paragraph longer than max_chars is hard-split
            while len(prefix) + len(para) > max_chars:
                cut = max_chars - len(prefix)
                chunks.append(prefix + para[:cut])
                para = para[cut:]
            current = para
        if current:
            chunks.append(prefix + current)
    return [c for c in chunks if c.strip()]
