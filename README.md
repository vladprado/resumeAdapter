# resumeAdapter

A small Python CLI that reads a job posting and your base resume, then produces a version of the resume whose **position title and wording are adapted to the posting** and formatted to be ATS-friendly. Output is generated in **English** and/or **Brazilian Portuguese (pt-BR)**.

It never invents experience. Skills the posting asks for that your resume does not support are reported as "missing" instead of being added.

## Setup

Requires Python 3.10+.

```bash
pip install -r requirements.txt     # pypdf (read PDFs) + reportlab (write PDFs)
```

There are two ways to run the AI step:

- **Free mode (no API key, no cost):** the tool writes a prompt, you paste it into any chat assistant (the free Claude.ai works), and the tool turns the reply into a PDF. See "Free mode" below.
- **Automatic mode (paid):** the tool calls the Anthropic API itself. This needs an API key and credit in the Claude Console, billed separately from any claude.ai subscription (usually cents per resume). `export ANTHROPIC_API_KEY="your-key"`

The two PDF libraries are only needed when you read or write PDFs; Markdown/text input and output work with the standard library alone.

## Quick start

1. Create the resumes folder (once):

   ```bash
   python -m resume_adapter --init
   ```

2. Put your two resumes in `resumes/`, keeping these names (`.pdf`, `.md` or `.txt`):

   ```
   resumes/resume_en.pdf       <- English
   resumes/resume_pt-BR.pdf    <- Brazilian Portuguese
   ```

3. For each job, just give the posting:

   ```bash
   python -m resume_adapter -j job_posting.pdf
   python -m resume_adapter -j https://example.com/job -l en     # English only
   ```

Each language is adapted from its own resume, so nothing is translated and your wording stays yours. If only one language exists in the folder, the other is translated from it (with a warning). The output format follows each resume (PDF in, PDF out) unless you pass `-f`.

The `resumes/` folder is git-ignored (except its README), so your personal data is not pushed to GitHub by accident. To keep the folder elsewhere, use `-d /path/to/folder` or set `RESUME_ADAPTER_DIR`.

You can still pass a single file with `-r my_resume.pdf` to use it for every language (translated as needed).

## Free mode (no API key)

1. Generate the prompts (one per language, using your `resumes/` folder):

   ```bash
   python -m resume_adapter -j job_posting.pdf --prompt-only
   ```

   This writes `output/prompt_en.txt` and `output/prompt_pt-BR.txt`.

2. Open a prompt file, copy **all** of it, and paste it into a chat assistant (free Claude.ai, or any other). Do this in a **new chat for each language**.
3. Copy the assistant's reply into a text file, e.g. `reply_en.txt`. It can be the whole reply; the tool picks out the resume from the code block.
4. Make the PDF:

   ```bash
   python -m resume_adapter --render reply_en.txt
   ```

The prompt tells the assistant never to invent experience, and the reply also lists which keywords your resume is missing. Always read the result before sending it.

## Usage

```bash
# PDF job posting, both languages, resumes from ./resumes
python -m resume_adapter -j job_posting.pdf

# Single resume file, both .md and .pdf output, English only
python -m resume_adapter -r examples/base_resume.md -j examples/job_posting.txt -l en -f both
```

Options:

| Flag | Meaning |
|------|---------|
| `-d, --resumes-dir` | Folder with `resume_en.*` and `resume_pt-BR.*` (default `./resumes`) |
| `-r, --resume` | One resume for all languages instead of the folder |
| `--prompt-only` | Free mode, step 1: write prompts to paste into a chat assistant (no API key) |
| `--render FILE` | Free mode, step 2: turn the assistant's reply into a PDF |
| `--init` | Create the resumes folder with templates and exit |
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
