"""Command line entry point: python -m resume_adapter"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

from . import __version__
from .jobs import load_job
from .llm import DEFAULT_MODEL, LLMError, call_claude, parse_json_object
from .pdfio import PDFError, read_pdf_text, write_pdf
from .prompts import LANGUAGES, SYSTEM_PROMPT, build_user_prompt


def adapt(job: str, resume: str, lang: str, forced_title: str | None = None,
          model: str = DEFAULT_MODEL, llm=call_claude) -> dict:
    """Return the adapted-resume result dict for one language."""
    raw = llm(SYSTEM_PROMPT, build_user_prompt(job, resume, lang, forced_title), model=model)
    result = parse_json_object(raw)
    for key in ("adapted_title", "resume"):
        if not isinstance(result.get(key), str) or not result[key].strip():
            raise LLMError(f"Model response is missing '{key}'.")
    for key in ("matched_keywords", "missing_keywords", "changes"):
        if not isinstance(result.get(key), list):
            result[key] = []
    return result


def slugify(text: str) -> str:
    return re.sub(r"[^a-zA-Z0-9]+", "-", text).strip("-").lower() or "resume"


def format_report(lang: str, result: dict) -> str:
    def block(title: str, items: list) -> str:
        body = "\n".join(f"  - {i}" for i in items) or "  - (none)"
        return f"{title}\n{body}"

    return "\n".join([
        f"[{lang}] Title: {result['adapted_title']}",
        block("Matched keywords:", result["matched_keywords"]),
        block("Missing (not in your resume, NOT added):", result["missing_keywords"]),
        block("Changes:", result["changes"]),
    ])


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="resume-adapter",
        description="Adapt your resume's title and wording to a job posting, ATS-friendly, "
                    "in English and/or Brazilian Portuguese.",
    )
    p.add_argument("--resume", "-r", required=True,
                   help="Path to your base resume (.pdf, .md or .txt)")
    p.add_argument("--job", "-j", required=True,
                   help="Job posting: file path, URL, or '-' for stdin")
    p.add_argument("--lang", "-l", choices=["en", "pt-BR", "both"], default="both",
                   help="Output language (default: both)")
    p.add_argument("--title", "-t", help="Force a specific position title instead of letting the model choose")
    p.add_argument("--format", "-f", choices=["auto", "pdf", "md", "both"], default="auto",
                   help="Output format. auto = same as the resume input (default)")
    p.add_argument("--out", "-o", default="output", help="Output directory (default: output)")
    p.add_argument("--model", default=DEFAULT_MODEL, help=f"Model name (default: {DEFAULT_MODEL})")
    p.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    return p


def main(argv: list[str] | None = None, llm=call_claude) -> int:
    args = build_parser().parse_args(argv)
    resume_path = Path(args.resume)
    try:
        if resume_path.suffix.lower() == ".pdf":
            resume = read_pdf_text(resume_path)
        else:
            resume = resume_path.read_text(encoding="utf-8")
        job = load_job(args.job)
    except (OSError, ValueError, PDFError) as e:
        print(f"Error reading input: {e}", file=sys.stderr)
        return 2
    if not job.strip():
        print("Error: the job posting is empty.", file=sys.stderr)
        return 2

    langs = list(LANGUAGES) if args.lang == "both" else [args.lang]
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    fmt = args.format
    if fmt == "auto":
        fmt = "pdf" if resume_path.suffix.lower() == ".pdf" else "md"

    for lang in langs:
        try:
            result = adapt(job, resume, lang, args.title, args.model, llm=llm)
        except LLMError as e:
            print(f"Error ({lang}): {e}", file=sys.stderr)
            return 1
        stem = out_dir / f"resume_{slugify(result['adapted_title'])}_{lang}"
        try:
            if fmt in ("md", "both"):
                stem.with_suffix(".md").write_text(result["resume"].rstrip() + "\n", encoding="utf-8")
                print(f"Wrote {stem.with_suffix('.md')}")
            if fmt in ("pdf", "both"):
                write_pdf(result["resume"], stem.with_suffix(".pdf"), title=result["adapted_title"])
                print(f"Wrote {stem.with_suffix('.pdf')}")
        except PDFError as e:
            print(f"Error ({lang}): {e}", file=sys.stderr)
            return 1
        print(format_report(lang, result))
        print()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
