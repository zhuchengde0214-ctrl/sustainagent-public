"""
Semantic Chunking — split parsed-PDF markdown into retrieval-friendly chunks.

Strategy
--------
1. Split the document by ``## Page N`` boundaries.
2. Within each page, extract three kinds of chunks in order:

   * **json**  — every fenced ````` ```json ... ``` ````` block is one chunk
   * **table** — every ``### Table ...`` section (heading + rows) is one chunk.
   * **text**  — remaining paragraphs grouped by heading, sub-chunked at ~MAX_TOKENS.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field, asdict
from typing import List

MAX_TOKENS = 300


@dataclass
class Chunk:
    """One retrieval unit."""
    filename: str
    page: int
    chunk_type: str          # "json" | "table" | "text"
    heading: str
    content: str
    token_count: int = 0

    def __post_init__(self):
        self.token_count = _count_tokens(self.content)

    def to_dict(self) -> dict:
        return asdict(self)


def chunk_markdown(markdown: str, filename: str) -> List[Chunk]:
    """Split *markdown* (output of run_pipeline) into semantic chunks."""
    pages = _split_pages(markdown)
    chunks: List[Chunk] = []

    for page_num, page_text in pages:
        remaining = page_text
        remaining, json_chunks = _extract_json_blocks(remaining, filename, page_num)
        chunks.extend(json_chunks)
        remaining, table_chunks = _extract_table_sections(remaining, filename, page_num)
        chunks.extend(table_chunks)
        text_chunks = _chunk_text(remaining, filename, page_num)
        chunks.extend(text_chunks)

    return chunks


# -- internal helpers --

def _count_tokens(text: str) -> int:
    return len(text.split())


def _split_pages(markdown: str) -> list[tuple[int, str]]:
    parts = re.split(r"(?=^## Page \d+)", markdown, flags=re.MULTILINE)
    pages: list[tuple[int, str]] = []
    for part in parts:
        m = re.match(r"^## Page (\d+)", part)
        if m:
            pages.append((int(m.group(1)), part.strip()))
        elif part.strip():
            pages.append((0, part.strip()))
    return pages


_JSON_BLOCK_RE = re.compile(
    r"(?P<pre>.*?)"
    r"```json\s*\n(?P<json>.*?)```",
    re.DOTALL,
)


def _extract_json_blocks(
    text: str, filename: str, page: int
) -> tuple[str, list[Chunk]]:
    chunks: list[Chunk] = []
    for m in re.finditer(
        r"(#{2,4}\s+[^\n]+)?\s*\*\*Structured Graph Data:\*\*\s*\n\s*```json\s*\n(.*?)```",
        text,
        re.DOTALL,
    ):
        heading = (m.group(1) or "").strip().lstrip("#").strip()
        json_body = m.group(2).strip()
        content = f"```json\n{json_body}\n```"
        if heading:
            content = f"{heading}\n\n{content}"
        chunks.append(Chunk(
            filename=filename, page=page, chunk_type="json",
            heading=heading or "Flowchart", content=content,
        ))
    cleaned = re.sub(
        r"(#{2,4}\s+[^\n]+\s*\n\s*!\[.*?\]\(.*?\)\s*\n)?\s*\*\*Structured Graph Data:\*\*\s*\n\s*```json\s*\n.*?```",
        "", text, flags=re.DOTALL,
    )
    cleaned = re.sub(r"###\s+Flowcharts on Page \d+\s*\n?", "", cleaned)
    return cleaned.strip(), chunks


_TABLE_SECTION_RE = re.compile(
    r"(?P<section>###\s+Table\s+.+?)(?=\n###\s|\n##\s|\Z)",
    re.DOTALL,
)


def _extract_table_sections(
    text: str, filename: str, page: int
) -> tuple[str, list[Chunk]]:
    chunks: list[Chunk] = []
    for m in _TABLE_SECTION_RE.finditer(text):
        section = m.group("section").strip()
        first_line = section.split("\n", 1)[0]
        heading = first_line.lstrip("#").strip()
        chunks.append(Chunk(
            filename=filename, page=page, chunk_type="table",
            heading=heading, content=section,
        ))
    cleaned = _TABLE_SECTION_RE.sub("", text).strip()
    return cleaned, chunks


def _chunk_text(text: str, filename: str, page: int) -> list[Chunk]:
    if not text.strip():
        return []
    sections = _split_by_headings(text)
    chunks: list[Chunk] = []
    for heading, body in sections:
        body = body.strip()
        if not body:
            continue
        for sc in _sub_chunk(body, MAX_TOKENS):
            chunks.append(Chunk(
                filename=filename, page=page, chunk_type="text",
                heading=heading, content=sc,
            ))
    return chunks


def _split_by_headings(text: str) -> list[tuple[str, str]]:
    lines = text.split("\n")
    sections: list[tuple[str, list[str]]] = []
    current_heading = ""
    current_lines: list[str] = []
    for line in lines:
        if re.match(r"^#{1,4}\s+", line):
            if current_lines:
                sections.append((current_heading, "\n".join(current_lines)))
            current_heading = line.lstrip("#").strip()
            current_lines = []
        else:
            current_lines.append(line)
    if current_lines:
        sections.append((current_heading, "\n".join(current_lines)))
    return sections


def _sub_chunk(text: str, max_tokens: int) -> list[str]:
    paragraphs = re.split(r"\n{2,}", text)
    result: list[str] = []
    buffer: list[str] = []
    buf_tokens = 0
    for para in paragraphs:
        para = para.strip()
        if not para:
            continue
        ptokens = _count_tokens(para)
        if buf_tokens + ptokens > max_tokens and buffer:
            result.append("\n\n".join(buffer))
            buffer = []
            buf_tokens = 0
        buffer.append(para)
        buf_tokens += ptokens
    if buffer:
        result.append("\n\n".join(buffer))
    return result
