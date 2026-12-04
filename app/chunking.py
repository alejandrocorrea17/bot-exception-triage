import re


def split_title(markdown: str) -> tuple[str, str]:
    """Return (title line, rest) when the document starts with '# Title', else ('', document)."""
    text = markdown.strip()
    first, _, rest = text.partition("\n")
    if first.startswith("# "):
        return first.strip(), rest.strip()
    return "", text


def _split_long(paragraph: str, budget: int) -> list[str]:
    # A paragraph bigger than the budget is cut at line breaks, then hard-cut as a last resort
    pieces: list[str] = []
    current = ""
    for line in paragraph.splitlines():
        while len(line) > budget:
            if current:
                pieces.append(current)
                current = ""
            pieces.append(line[:budget])
            line = line[budget:]
        candidate = f"{current}\n{line}" if current else line
        if len(candidate) > budget:
            pieces.append(current)
            current = line
        else:
            current = candidate
    if current:
        pieces.append(current)
    return pieces


def chunk_markdown(markdown: str, max_chars: int) -> list[str]:
    """Split a markdown document into chunks of at most `max_chars`, cutting at paragraph boundaries.

    Each chunk repeats the document title so a chunk retrieved on its own still says what it is about.
    """
    title, body = split_title(markdown)
    header = f"{title}\n\n" if title else ""
    budget = max_chars - len(header)
    if budget < 50:
        raise ValueError(f"max_chars={max_chars} leaves no room for content after the title")

    # Headings in these runbooks sit right above their text (no blank line), so they stay attached
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", body) if p.strip()]
    pieces: list[str] = []
    for paragraph in paragraphs:
        pieces.extend(_split_long(paragraph, budget) if len(paragraph) > budget else [paragraph])

    chunks: list[str] = []
    current = ""
    for piece in pieces:
        candidate = f"{current}\n\n{piece}" if current else piece
        if len(candidate) > budget:
            chunks.append(current)
            current = piece
        else:
            current = candidate
    if current:
        chunks.append(current)
    return [header + chunk for chunk in chunks]
