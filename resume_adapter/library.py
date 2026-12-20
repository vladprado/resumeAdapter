"""A folder of base resumes, one per language, so you never pass them by hand.

Put your resumes in the folder (default ./resumes) named like:

    resume_en.pdf        resume_pt-BR.pdf       (.pdf, .md or .txt)

Common spellings are accepted: resume_pt_br, resume-ptbr, pt-BR, en, english...
"""

from __future__ import annotations

import os
import re
from pathlib import Path

from .pdfio import read_pdf_text

EXTENSIONS = (".pdf", ".md", ".txt")  # preference order when several exist
DEFAULT_DIR = "resumes"
ENV_DIR = "RESUME_ADAPTER_DIR"

_ALIASES = {
    "en": "en", "eng": "en", "english": "en", "enus": "en", "ingles": "en",
    "ptbr": "pt-BR", "pt": "pt-BR", "portuguese": "pt-BR", "portugues": "pt-BR",
}

TEMPLATES = {
    "en": """# Your Name

Your Current Position Title
email@example.com | +1 555 0100 | City, Country | linkedin.com/in/you

## Summary

Two or three sentences about your experience.

## Experience

### Job Title, Company (Start - End)
- What you did, with results and numbers when you have them.

## Education

Degree, Institution (Year)

## Skills

Skill 1, Skill 2, Skill 3
""",
    "pt-BR": """# Seu Nome

Cargo Atual
email@exemplo.com | +55 11 90000-0000 | Cidade, Brasil | linkedin.com/in/voce

## Resumo Profissional

Duas ou três frases sobre sua experiência.

## Experiência Profissional

### Cargo, Empresa (Início - Fim)
- O que você fez, com resultados e números quando houver.

## Formação Acadêmica

Curso, Instituição (Ano)

## Competências

Competência 1, Competência 2, Competência 3
""",
}

FOLDER_README = """# Your base resumes

Replace the two template files with your real resumes (keep the names):

- `resume_en.md` or `resume_en.pdf`      -> English version
- `resume_pt-BR.md` or `resume_pt-BR.pdf` -> Brazilian Portuguese version

`.pdf`, `.md` and `.txt` are accepted. If both a PDF and a Markdown file exist for
a language, the PDF is used first. The tool adapts each resume to the job posting
in its own language, with no translation needed.

This folder is git-ignored (except this file) so your personal data is not pushed
to GitHub by accident.
"""


def resumes_dir(explicit: str | None = None) -> Path:
    return Path(explicit or os.environ.get(ENV_DIR) or DEFAULT_DIR)


def _lang_of(stem: str) -> str | None:
    """Map a file stem like 'resume_pt_br' or 'CV-EN' to 'en' / 'pt-BR'."""
    s = stem.lower()
    s = re.sub(r"^(resume|resumo|curriculo|currículo|cv)[\s_\-.]*", "", s)
    s = re.sub(r"[\s_\-.]+", "", s)
    return _ALIASES.get(s)


def find_resumes(folder: Path) -> dict[str, Path]:
    """Return {'en': path, 'pt-BR': path} for the resumes found in folder."""
    found: dict[str, Path] = {}
    if not folder.is_dir():
        return found
    for lang in ("en", "pt-BR"):
        candidates = [p for p in folder.iterdir()
                      if p.is_file() and p.suffix.lower() in EXTENSIONS
                      and _lang_of(p.stem) == lang]
        if candidates:
            candidates.sort(key=lambda p: (EXTENSIONS.index(p.suffix.lower()), p.name))
            found[lang] = candidates[0]
    return found


def load_resume(path: Path) -> str:
    if path.suffix.lower() == ".pdf":
        return read_pdf_text(path)
    return path.read_text(encoding="utf-8")


def init_folder(folder: Path) -> list[Path]:
    """Create the folder with template resumes. Never overwrites existing files."""
    folder.mkdir(parents=True, exist_ok=True)
    created = []
    files = {
        folder / "resume_en.md": TEMPLATES["en"],
        folder / "resume_pt-BR.md": TEMPLATES["pt-BR"],
        folder / "README.md": FOLDER_README,
    }
    existing = find_resumes(folder)
    for path, content in files.items():
        lang = _lang_of(path.stem)
        if path.exists() or (lang and lang in existing):
            continue  # user already has a resume for this language
        path.write_text(content, encoding="utf-8")
        created.append(path)
    return created


def is_untouched_template(text: str) -> bool:
    return text.strip() in {t.strip() for t in TEMPLATES.values()}
