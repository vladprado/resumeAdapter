"""Load a job posting from a file, stdin or a URL."""

from __future__ import annotations

import re
import sys
import urllib.error
import urllib.request
from html.parser import HTMLParser

from . import net


class _TextExtractor(HTMLParser):
    SKIP = {"script", "style", "noscript", "svg", "head"}

    def __init__(self):
        super().__init__()
        self.parts: list[str] = []
        self._skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in self.SKIP:
            self._skip += 1
        elif tag in {"br", "p", "li", "div", "h1", "h2", "h3", "h4", "tr"}:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in self.SKIP and self._skip:
            self._skip -= 1

    def handle_data(self, data):
        if not self._skip:
            self.parts.append(data)


def html_to_text(html: str) -> str:
    p = _TextExtractor()
    p.feed(html)
    text = "".join(p.parts)
    text = re.sub(r"[ \t]+", " ", text)
    return re.sub(r"\n\s*\n+", "\n\n", text).strip()


def load_job(source: str) -> str:
    if source == "-":
        return sys.stdin.read()
    if re.match(r"^https?://", source):
        req = urllib.request.Request(source, headers={"User-Agent": "resumeAdapter/0.1"})
        try:
            with net.urlopen(req, timeout=30) as resp:
                charset = resp.headers.get_content_charset() or "utf-8"
                return html_to_text(resp.read().decode(charset, "replace"))
        except urllib.error.URLError as e:
            if net.is_cert_error(e):
                raise ValueError(net.friendly_ssl_message(req)) from e
            raise ValueError(f"Could not download the job posting: {e.reason}") from e
    if source.lower().endswith(".pdf"):
        from .pdfio import read_pdf_text
        return read_pdf_text(source)
    with open(source, encoding="utf-8") as f:
        return f.read()
