"""Grammar and spelling checks for English (US) and Brazilian Portuguese.

Two layers, both reporting only (they never rewrite your text):

1. Built-in offline checks: repeated words, double spaces, spacing around
   punctuation, unbalanced brackets and quotes. No network, no cost.
2. Optional LanguageTool (opt-in): real grammar/spelling rules for en-US and
   pt-BR through the free public API. It sends your resume text to
   languagetool.org, so it only runs when you ask for it.
"""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field

from . import net

LT_URL = "https://api.languagetool.org/v2/check"
LT_LANG = {"en": "en-US", "pt-BR": "pt-BR"}
LT_CHUNK = 15000  # public API allows 20k chars per request


class GrammarError(RuntimeError):
    pass


@dataclass
class Issue:
    source: str                # "basic" or "languagetool"
    message: str
    context: str
    suggestions: list[str] = field(default_factory=list)
    line: int | None = None


# Words that are legitimately repeated (e.g. "had had", "that that", "rock 'n' roll")
_ALLOWED_REPEATS = {"had", "that", "ha", "bye", "no", "so", "very", "blah"}


def _line_of(text: str, pos: int) -> int:
    return text.count("\n", 0, pos) + 1


def _context(text: str, start: int, end: int, pad: int = 30) -> str:
    """The text around a match, never crossing into other lines."""
    line_start = text.rfind("\n", 0, start) + 1
    line_end = text.find("\n", end)
    if line_end == -1:
        line_end = len(text)
    return text[max(line_start, start - pad):min(line_end, end + pad)].strip()


def basic_checks(text: str, lang: str = "en") -> list[Issue]:
    issues: list[Issue] = []

    def add(m: re.Match, message: str, suggestion: str | None = None):
        issues.append(Issue(
            "basic", message, _context(text, m.start(), m.end()),
            [suggestion] if suggestion is not None else [], _line_of(text, m.start()),
        ))

    # repeated words: "the the", "de de"
    for m in re.finditer(r"\b([^\W\d_]{2,})[ \t]+\1\b", text, re.I | re.U):
        if m.group(1).lower() in _ALLOWED_REPEATS:
            continue
        add(m, f"Repeated word: '{m.group(1)}'", m.group(1))

    # double spaces inside a line (ignore Markdown indentation at line start)
    for m in re.finditer(r"(?<=\S)  +(?=\S)", text):
        add(m, "More than one space in a row", " ")

    # space before , . ; : ! ?  (skip "word :" in Markdown tables/URLs is unlikely in resumes)
    for m in re.finditer(r"(?<=[^\W_])[ \t]+(?:[,;]|[.!?](?=\s|$))", text, re.U):
        add(m, "Space before punctuation", m.group(0).strip())

    # missing space after comma/semicolon between letters: "Python,SQL"
    for m in re.finditer(r"(?<=[^\W\d_])[,;](?=[^\W\d_])", text, re.U):
        add(m, "Missing space after punctuation", m.group(0) + " ")

    # unbalanced brackets / quotes, line by line
    for i, line in enumerate(text.splitlines(), 1):
        for o, c in ("()", "[]"):
            if line.count(o) != line.count(c):
                issues.append(Issue("basic", f"Unbalanced '{o}{c}' on this line",
                                    line.strip()[:80], [], i))
        if line.count('"') % 2:
            issues.append(Issue("basic", "Unbalanced double quotes on this line",
                                line.strip()[:80], [], i))

    issues.sort(key=lambda x: x.line or 0)
    return issues


def _default_post(url: str, data: dict, timeout: int = 30) -> dict:
    body = urllib.parse.urlencode(data).encode("utf-8")
    req = urllib.request.Request(url, data=body, headers={
        "Content-Type": "application/x-www-form-urlencoded",
        "Accept": "application/json",
    })
    try:
        with net.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        raise GrammarError(
            f"LanguageTool returned HTTP {e.code}. The free API is rate limited; "
            "wait a minute and try again."
        ) from e
    except urllib.error.URLError as e:
        if net.is_cert_error(e):
            raise GrammarError(net.friendly_ssl_message(req)) from e
        raise GrammarError(f"Could not reach LanguageTool: {e.reason}") from e


def _chunks(text: str, size: int = LT_CHUNK):
    """Yield (offset, chunk) splitting on line boundaries."""
    start = 0
    while start < len(text):
        end = min(start + size, len(text))
        if end < len(text):
            nl = text.rfind("\n", start, end)
            if nl > start:
                end = nl + 1
        yield start, text[start:end]
        start = end


def languagetool_check(text: str, lang: str, post=_default_post) -> list[Issue]:
    if lang not in LT_LANG:
        raise GrammarError(f"Unsupported language '{lang}'.")
    issues: list[Issue] = []
    for offset, chunk in _chunks(text):
        data = post(LT_URL, {"text": chunk, "language": LT_LANG[lang]})
        for m in data.get("matches", []):
            start = offset + m["offset"]
            end = start + m["length"]
            issues.append(Issue(
                "languagetool",
                m.get("message", "Possible error"),
                _context(text, start, end),
                [r["value"] for r in m.get("replacements", [])[:3]],
                _line_of(text, start),
            ))
    return issues


def check_text(text: str, lang: str, online: bool = False, post=_default_post) -> list[Issue]:
    plain = strip_markdown(text)
    issues = basic_checks(plain, lang)
    if online:
        lt = languagetool_check(plain, lang, post=post)
        # avoid reporting the same spot twice
        seen = {(i.line, i.context) for i in issues}
        issues += [i for i in lt if (i.line, i.context) not in seen]
    issues.sort(key=lambda x: x.line or 0)
    return issues


def strip_markdown(text: str) -> str:
    """Remove Markdown markers but keep the line structure, so line numbers match."""
    out = []
    for line in text.splitlines():
        line = re.sub(r"^\s*#{1,6}\s+", "", line)
        line = re.sub(r"^\s*[-*\u2022]\s+", "", line)
        line = re.sub(r"\*\*(.+?)\*\*", r"\1", line)
        line = re.sub(r"(?<!\*)\*(?!\s)(.+?)(?<!\s)\*(?!\*)", r"\1", line)
        out.append(line)
    return "\n".join(out)


def format_issues(issues: list[Issue], lang: str, online: bool) -> str:
    mode = "basic + LanguageTool" if online else "basic checks only"
    if not issues:
        return f"[{lang}] Grammar check ({mode}): no issues found."
    lines = [f"[{lang}] Grammar check ({mode}): {len(issues)} possible issue(s)"]
    for i in issues:
        where = f"line {i.line}" if i.line else "-"
        sug = f"  -> {', '.join(repr(s) for s in i.suggestions)}" if i.suggestions else ""
        lines.append(f"  - {where}: {i.message}{sug}")
        lines.append(f"      \"{i.context}\"")
    if not online:
        lines.append("  Tip: add --online-grammar for a full grammar/spelling check "
                     "(sends the text to languagetool.org).")
    return "\n".join(lines)
