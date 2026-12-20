"""Command line entry point: python -m resume_adapter"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

from . import __version__
from .detect import detect_language
from .grammar import GrammarError, check_text, format_issues
from .jobs import load_job
from .llm import DEFAULT_MODEL, LLMError, call_claude, parse_json_object
from .library import (DEFAULT_DIR, ENV_DIR, _lang_of, find_resumes, init_folder,
                      is_untouched_template, load_resume, resumes_dir)
from .pdfio import PDFError, write_pdf
from .prompts import LANGUAGES, SYSTEM_PROMPT, build_manual_prompt, build_user_prompt


def adapt(job: str, resume: str, lang: str, forced_title: str | None = None,
          model: str = DEFAULT_MODEL, llm=call_claude, same_language: bool = False) -> dict:
    """Return the adapted-resume result dict for one language."""
    raw = llm(SYSTEM_PROMPT, build_user_prompt(job, resume, lang, forced_title, same_language),
              model=model)
    result = parse_json_object(raw)
    for key in ("adapted_title", "resume"):
        if not isinstance(result.get(key), str) or not result[key].strip():
            raise LLMError(f"Model response is missing '{key}'.")
    for key in ("matched_keywords", "missing_keywords", "changes", "grammar_fixes"):
        if not isinstance(result.get(key), list):
            result[key] = []
    return result


def choose_languages(requested: str, job: str) -> tuple[list[str], str]:
    """Pick output languages. 'auto' follows the job posting's language."""
    if requested == "both":
        return list(LANGUAGES), "Languages: en and pt-BR (requested)."
    if requested in LANGUAGES:
        return [requested], f"Language: {requested} (requested)."
    detected = detect_language(job)
    if detected:
        return [detected], (f"Job posting language: {detected} (detected). "
                            f"Generating {detected} only. Use -l both for two versions.")
    return list(LANGUAGES), ("Could not tell the job posting's language (too short or mixed). "
                             "Generating both en and pt-BR; use -l en or -l pt-BR to choose.")


def grammar_report(text: str, lang: str, online: bool) -> str:
    """Grammar report; if the online service fails, fall back to offline checks."""
    try:
        return format_issues(check_text(text, lang, online), lang, online)
    except GrammarError as e:
        print(f"Warning: online grammar check unavailable ({e}). "
              "Showing offline checks only.", file=sys.stderr)
        return format_issues(check_text(text, lang, False), lang, False)


def extract_markdown(text: str) -> str:
    """Return the first fenced code block if the text has one (e.g. a pasted chat
    reply), otherwise the whole text."""
    m = re.search(r"```(?:markdown|md)?[ \t]*\n(.*?)\n```", text, re.S | re.I)
    return (m.group(1) if m else text).strip() + "\n"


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
        block("Grammar fixes made by the model:", result["grammar_fixes"]),
    ])


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="resume-adapter",
        description="Adapt your resume's title and wording to a job posting, ATS-friendly, "
                    "in English and/or Brazilian Portuguese.",
    )
    p.add_argument("--job", "-j",
                   help="Job posting: file path, URL, or '-' for stdin")
    p.add_argument("--resumes-dir", "-d",
                   help=f"Folder with resume_en.* and resume_pt-BR.* "
                        f"(default: ./{DEFAULT_DIR}, or ${ENV_DIR})")
    p.add_argument("--resume", "-r",
                   help="Use this single resume (.pdf, .md, .txt) for every language "
                        "instead of the folder; it gets translated as needed")
    p.add_argument("--prompt-only", action="store_true",
                   help="FREE MODE, step 1: no API key needed. Writes one prompt file per "
                        "language to paste into any chat assistant (e.g. free Claude.ai)")
    p.add_argument("--render", metavar="FILE",
                   help="FREE MODE, step 2: turn the assistant's reply (saved as a text/"
                        "Markdown file) into a clean ATS-friendly PDF")
    p.add_argument("--check", metavar="FILE",
                   help="Grammar-check an existing resume (.pdf, .md, .txt) and exit. "
                        "Use -l en or -l pt-BR (or name the file resume_en / resume_pt-BR)")
    p.add_argument("--grammar", action="store_true",
                   help="Also run the grammar check on each generated resume (offline "
                        "basic checks)")
    p.add_argument("--online-grammar", action="store_true",
                   help="Like --grammar, plus a full grammar/spelling check with the free "
                        "LanguageTool API. Sends the resume text to languagetool.org")
    p.add_argument("--init", action="store_true",
                   help="Create the resumes folder with template files and exit")
    p.add_argument("--lang", "-l", choices=["auto", "en", "pt-BR", "both"], default="auto",
                   help="Output language. auto (default) = the job posting's language, "
                        "one resume only; en / pt-BR force one; both makes two")
    p.add_argument("--title", "-t", help="Force a specific position title instead of letting the model choose")
    p.add_argument("--format", "-f", choices=["auto", "pdf", "md", "both"], default="auto",
                   help="Output format. auto = same as the resume input (default)")
    p.add_argument("--out", "-o", default="output", help="Output directory (default: output)")
    p.add_argument("--model", default=DEFAULT_MODEL, help=f"Model name (default: {DEFAULT_MODEL})")
    p.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    return p


def _resolve_sources(args, langs: list[str]) -> tuple[dict, list[str]]:
    """Map each language to (resume path, same_language). Returns (sources, warnings)."""
    if args.resume:
        return {lang: (Path(args.resume), False) for lang in langs}, []
    folder = resumes_dir(args.resumes_dir)
    found = find_resumes(folder)
    if not found:
        raise FileNotFoundError(
            f"No resumes found in '{folder}'. Run `python -m resume_adapter --init` "
            "to create it, then put resume_en.* and resume_pt-BR.* inside."
        )
    sources, warnings = {}, []
    for lang in langs:
        if lang in found:
            sources[lang] = (found[lang], True)
        else:
            other = next(iter(found))
            warnings.append(
                f"No {lang} resume in '{folder}'; translating from {found[other].name}. "
                f"Add resume_{lang}.* for a better result."
            )
            sources[lang] = (found[other], False)
    return sources, warnings


def main(argv: list[str] | None = None, llm=call_claude) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.init:
        folder = resumes_dir(args.resumes_dir)
        created = init_folder(folder)
        for path in created:
            print(f"Created {path}")
        print(f"Edit the files in '{folder}' with your real resumes "
              "(or replace them with PDFs named resume_en.pdf / resume_pt-BR.pdf).")
        return 0
    if args.check:
        src = Path(args.check)
        lang = args.lang if args.lang in ("en", "pt-BR") else _lang_of(src.stem)
        if lang not in ("en", "pt-BR"):
            print("Error: say which language to check with -l en or -l pt-BR.", file=sys.stderr)
            return 2
        try:
            text = load_resume(src)
        except (OSError, PDFError) as e:
            print(f"Error: {e}", file=sys.stderr)
            return 2
        print(grammar_report(text, lang, args.online_grammar))
        return 0
    if args.render:
        src = Path(args.render)
        try:
            md = extract_markdown(src.read_text(encoding="utf-8"))
            out_dir = Path(args.out)
            out_dir.mkdir(parents=True, exist_ok=True)
            pdf = out_dir / f"{src.stem}.pdf"
            write_pdf(md, pdf, title=src.stem)
        except (OSError, PDFError) as e:
            print(f"Error: {e}", file=sys.stderr)
            return 2
        print(f"Wrote {pdf}")
        if (args.grammar or args.online_grammar) and args.lang in ("en", "pt-BR"):
            print(grammar_report(md, args.lang, args.online_grammar))
        elif args.grammar or args.online_grammar:
            print("Grammar check skipped: add -l en or -l pt-BR to check a rendered reply.",
                  file=sys.stderr)
        return 0
    if not args.job:
        parser.error("--job/-j is required (unless you use --init or --render)")

    try:
        job = load_job(args.job)
    except (OSError, ValueError, PDFError) as e:
        print(f"Error reading input: {e}", file=sys.stderr)
        return 2
    if not job.strip():
        print("Error: the job posting is empty.", file=sys.stderr)
        return 2

    langs, lang_note = choose_languages(args.lang, job)
    print(lang_note)
    try:
        sources, warnings = _resolve_sources(args, langs)
        texts = {}
        for path, _ in sources.values():
            if path not in texts:
                texts[path] = load_resume(path)
                if is_untouched_template(texts[path]):
                    raise ValueError(f"'{path}' is still the template. Replace it with your real resume.")
    except (OSError, ValueError, PDFError) as e:
        print(f"Error reading input: {e}", file=sys.stderr)
        return 2
    for w in warnings:
        print(f"Warning: {w}", file=sys.stderr)

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    if args.prompt_only:
        for lang in langs:
            resume_path, same_language = sources[lang]
            path = out_dir / f"prompt_{lang}.txt"
            path.write_text(build_manual_prompt(job, texts[resume_path], lang, args.title,
                                                same_language), encoding="utf-8")
            print(f"Wrote {path}")
        print("\nNext: open each prompt file, paste its whole content into a chat assistant "
              "(free Claude.ai works), save the reply as a text file, then run:\n"
              "  python -m resume_adapter --render reply.txt")
        return 0

    for lang in langs:
        resume_path, same_language = sources[lang]
        fmt = args.format
        if fmt == "auto":
            fmt = "pdf" if resume_path.suffix.lower() == ".pdf" else "md"
        print(f"[{lang}] base resume: {resume_path}")
        try:
            result = adapt(job, texts[resume_path], lang, args.title, args.model,
                           llm=llm, same_language=same_language)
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
        if args.grammar or args.online_grammar:
            print(grammar_report(result["resume"], lang, args.online_grammar))
        print()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
