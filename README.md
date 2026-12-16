# resumeAdapter

A small Python CLI that reads a job posting and your base resume, then produces a version of the resume whose **position title and wording are adapted to the posting** and formatted to be ATS-friendly. Output is generated in **English** and/or **Brazilian Portuguese (pt-BR)**.

It never invents experience. Skills the posting asks for that your resume does not support are reported as "missing" instead of being added.

## Setup

Requires Python 3.10+ and an Anthropic API key.

```bash
pip install -r requirements.txt     # pypdf (read PDFs) + reportlab (write PDFs)
export ANTHROPIC_API_KEY="your-key"
```

The two PDF libraries are only needed when you read or write PDFs; Markdown/text input and output work with the standard library alone.

## Usage

```bash
# PDF in, PDF out (English + Brazilian Portuguese)
python -m resume_adapter -r my_resume.pdf -j job_posting.pdf

# Markdown in, both .md and .pdf out, English only, job from a URL
python -m resume_adapter -r examples/base_resume.md -j https://example.com/job -l en -f both
```

Options:

| Flag | Meaning |
|------|---------|
| `-r, --resume` | Your base resume (`.pdf`, `.md` or `.txt`) |
| `-j, --job` | Job posting: file path (`.pdf`, `.txt`, `.md`), URL, or `-` for stdin |
| `-l, --lang` | `en`, `pt-BR` or `both` (default `both`) |
| `-f, --format` | `auto` (same as the input, default), `pdf`, `md` or `both` |
| `-t, --title` | Force a specific position title |
| `-o, --out` | Output folder (default `output/`) |
| `--model` | Model name (default `claude-sonnet-5-5`) |

Each run writes one file per language (e.g. `output/resume_backend-engineer_en.pdf`) and prints a report with the chosen title, matched keywords, missing keywords and a list of changes.

Install as a command (optional): `pip install -e .` then run `resume-adapter ...`.

## Your resume format

Use your own resume as the base file: a text-based PDF, Markdown or plain text. PDFs are read as text and the structure is rebuilt by the model, so scanned/image-only PDFs will not work (ATS systems cannot read those either). The output PDF is a clean single-column, text-based layout (Helvetica, no tables or images), so it reproduces your content and ordering, not the visual design of your original PDF. The tool keeps your structure and only adjusts the headline title, section headings (translated to the target language), and the wording of bullets so they use the posting's terminology where it is truthful. Keep your resume free of tables, columns and images for best ATS results.

## Tests

```bash
python -m unittest discover -s tests
```

Tests use a mocked model, so they run offline and need no API key.

## Tip

Always review the output before applying. ATS-friendly wording helps, but the facts must be yours.
