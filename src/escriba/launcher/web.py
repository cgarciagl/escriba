"""
Escriba — Lanzador: lectura de páginas web para `sum <url>`.

Descarga el HTML con `requests` y extrae el texto legible con `html.parser` de la
biblioteca estándar (sin dependencias nuevas): omite scripts, estilos, menús y pies,
conserva los saltos de párrafo y recorta el resultado para no exceder el contexto.
"""

from __future__ import annotations

import re
from html.parser import HTMLParser

import requests

from escriba.core.constants import APP_NAME, APP_VERSION

MAX_PAGE_BYTES = 3 * 1024 * 1024
MAX_TEXT_CHARS = 40_000

SUMMARIZE_URL_PROMPT = (
    "Resume la página web que te paso (URL, título y texto extraído). "
    "Empieza con una frase que diga de qué trata y sigue con los puntos clave en viñetas "
    "(entre 3 y 8). Si hay datos, fechas o conclusiones importantes, inclúyelos. "
    "No inventes nada que no esté en el texto."
)

_SKIP_TAGS = {"script", "style", "noscript", "template", "svg", "nav", "footer", "header", "aside", "form", "iframe"}
_BLOCK_TAGS = {
    "p", "div", "section", "article", "main", "br", "li", "ul", "ol", "tr", "table",
    "h1", "h2", "h3", "h4", "h5", "h6", "blockquote", "pre", "dd", "dt",
}


class _TextExtractor(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.title = ""
        self._skip = 0
        self._in_title = False

    def handle_starttag(self, tag, attrs):
        if tag in _SKIP_TAGS:
            self._skip += 1
        elif tag == "title":
            self._in_title = True
        elif tag in _BLOCK_TAGS:
            self.parts.append("\n")
        if tag == "li" and not self._skip:
            self.parts.append("• ")

    def handle_endtag(self, tag):
        if tag in _SKIP_TAGS and self._skip:
            self._skip -= 1
        elif tag == "title":
            self._in_title = False
        elif tag in _BLOCK_TAGS:
            self.parts.append("\n")

    def handle_data(self, data):
        if self._in_title:
            self.title += data
        elif not self._skip:
            self.parts.append(data)


def html_to_text(html: str) -> tuple[str, str]:
    """Devuelve (título, texto legible) de un documento HTML."""
    parser = _TextExtractor()
    try:
        parser.feed(html or "")
        parser.close()
    except Exception:
        pass
    raw = "".join(parser.parts)
    lines = [re.sub(r"[ \t\r\f\v ]+", " ", line).strip() for line in raw.split("\n")]
    text = re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()
    return " ".join(parser.title.split()), text


_META_CHARSET_RE = re.compile(rb"""<meta[^>]+charset\s*=\s*["']?\s*([A-Za-z0-9_.:-]+)""", re.I)


def detect_encoding(body: bytes) -> str:
    """Codificación de un cuerpo sin `charset` en la cabecera: BOM, `<meta charset>` o detección."""
    if body.startswith(b"\xef\xbb\xbf"):
        return "utf-8-sig"
    m = _META_CHARSET_RE.search(body[:4096])
    if m:
        return m.group(1).decode("ascii", "ignore")
    try:
        body.decode("utf-8")
        return "utf-8"
    except UnicodeDecodeError as exc:
        if exc.start >= len(body) - 3:  # solo un carácter cortado al recortar por tamaño
            return "utf-8"
    if len(body) < 2048:  # con poco texto la detección no es fiable: el legado más común
        return "cp1252"
    try:
        from charset_normalizer import from_bytes

        best = from_bytes(body[:200_000]).best()
        if best is not None and best.encoding:
            return best.encoding
    except Exception:
        pass
    return "cp1252"


def fetch_page_text(url: str, timeout: float = 15.0) -> tuple[str, str]:
    """Descarga `url` y devuelve (título, texto) recortado a `MAX_TEXT_CHARS`."""
    headers = {
        "User-Agent": f"Mozilla/5.0 (compatible; {APP_NAME}/{APP_VERSION})",
        "Accept": "text/html,application/xhtml+xml,text/plain;q=0.9,*/*;q=0.5",
    }
    with requests.get(url, headers=headers, timeout=timeout, stream=True) as resp:
        resp.raise_for_status()
        ctype = (resp.headers.get("Content-Type") or "").lower()
        chunks: list[bytes] = []
        size = 0
        for chunk in resp.iter_content(64 * 1024):
            chunks.append(chunk)
            size += len(chunk)
            if size >= MAX_PAGE_BYTES:
                break
        body = b"".join(chunks)
        # Nunca `resp.apparent_encoding`: en modo stream lee `resp.content`, que ya se consumió
        # (RuntimeError) o, si se cortó por tamaño, descargaría el resto sin límite.
        encoding = resp.encoding if "charset" in ctype else detect_encoding(body)
    try:
        html = body.decode(encoding or "utf-8", errors="replace")
    except LookupError:
        html = body.decode("utf-8", errors="replace")
    if "html" in ctype or "<html" in html[:2000].lower():
        title, text = html_to_text(html)
    else:
        title, text = "", html.strip()
    if len(text) > MAX_TEXT_CHARS:
        text = text[:MAX_TEXT_CHARS].rsplit(" ", 1)[0] + " …"
    return title, text
