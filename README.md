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

**The resume follows the job posting's language.** A Portuguese posting gives one pt-BR resume, an English posting gives one English resume; the language is detected offline from the posting text. If the posting is too short or mixed to tell, both versions are generated. Use `-l en`, `-l pt-BR` or `-l both` to override. The resume is adapted from your resume in that same language, so nothing is translated and your wording stays yours. If only one language exists in the folder, the other is translated from it (with a warning). The output format follows each resume (PDF in, PDF out) unless you pass `-f`.

The `resumes/` folder is git-ignored (except its README), so your personal data is not pushed to GitHub by accident. To keep the folder elsewhere, use `-d /path/to/folder` or set `RESUME_ADAPTER_DIR`.

You can still pass a single file with `-r my_resume.pdf` to use it for every language (translated as needed).

## Free mode (no API key)

1. Generate the prompts (one per language, using your `resumes/` folder):

   ```bash
   python -m resume_adapter -j job_posting.pdf --prompt-only
   ```

   This writes one prompt in the posting's language, e.g. `output/prompt_pt-BR.txt` (or both prompts if the language can't be detected or you pass `-l both`).

2. Open a prompt file, copy **all** of it, and paste it into a chat assistant (free Claude.ai, or any other). If you have two prompt files, use a **new chat for each**.
3. Copy the assistant's reply into a text file, e.g. `reply_en.txt`. It can be the whole reply; the tool picks out the resume from the code block.
4. Make the PDF:

   ```bash
   python -m resume_adapter --render reply_en.txt
   ```

The prompt tells the assistant never to invent experience, and the reply also lists which keywords your resume is missing. Always read the result before sending it.

## Grammar check (English and Brazilian Portuguese)

Grammar is handled in three layers, from always-on to opt-in:

1. **Built into the AI step (always on, free mode included).** The prompt tells the assistant to proofread the result in the target language: US spelling and consistent tenses for English; Brazilian usage, accents, crase, agreement and the current orthographic agreement for pt-BR. In automatic mode the report lists every fix under "Grammar fixes made by the model"; in free mode the reply has a "Grammar fixes:" section.
2. **Offline checks (no network, no cost).** Catches repeated words ("the the", "de de"), double spaces, spaces before or missing after punctuation, and unbalanced brackets or quotes.
3. **LanguageTool (optional, free).** A real grammar and spelling checker for `en-US` and `pt-BR`. It uses the free public API at languagetool.org, so it **sends your resume text to that service**. It only runs when you pass `--online-grammar`. If the service is unreachable or rate limited, you still get the offline results.

```bash
# Check any existing resume (language comes from -l, or from the file name)
python -m resume_adapter --check resumes/resume_en.pdf
python -m resume_adapter --check resumes/resume_pt-BR.pdf --online-grammar

# Check the generated resumes as part of a normal run
python -m resume_adapter -j job_posting.pdf --grammar
python -m resume_adapter -j job_posting.pdf --online-grammar

# Check a free-mode reply while rendering it (needs -l)
python -m resume_adapter --render reply_en.txt -l en --grammar
```

The checkers only report; they never rewrite your text. Review each suggestion yourself, since names, technologies and job titles can look like errors to a spell checker.

## Usage

```bash
# PDF job posting; the resume comes out in the posting's language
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
| `--check FILE` | Grammar-check an existing resume and exit |
| `--grammar` | Also grammar-check each generated resume (offline checks) |
| `--online-grammar` | Same, plus LanguageTool (sends text to languagetool.org) |
| `--init` | Create the resumes folder with templates and exit |
| `-j, --job` | Job posting: file path (`.pdf`, `.txt`, `.md`), URL, or `-` for stdin |
| `-l, --lang` | `auto` (default: the job posting's language), `en`, `pt-BR` or `both` |
| `-f, --format` | `auto` (same as the input, default), `pdf`, `md` or `both` |
| `-t, --title` | Force a specific position title |
| `-o, --out` | Output folder (default `output/`) |
| `--model` | Model name (default `claude-sonnet-5-5`) |

Each run writes one file per language (e.g. `output/resume_backend-engineer_en.pdf`) and prints a report with the chosen title, matched keywords, missing keywords and a list of changes.

Install as a command (optional): `pip install -e .` then run `resume-adapter ...`.

## Your resume format

Use your own resume as the base file: a text-based PDF, Markdown or plain text. PDFs are read as text and the structure is rebuilt by the model, so scanned/image-only PDFs will not work (ATS systems cannot read those either). The output PDF is a clean single-column, text-based layout (Helvetica, no tables or images), so it reproduces your content and ordering, not the visual design of your original PDF. The tool keeps your structure and only adjusts the headline title, section headings (translated to the target language), and the wording of bullets so they use the posting's terminology where it is truthful. Keep your resume free of tables, columns and images for best ATS results.

## Troubleshooting

**`CERTIFICATE_VERIFY_FAILED` / "self-signed certificate in certificate chain"** when `-j` is a URL (macOS)

The tool never turns certificate checking off. Pick the cause that matches:

1. *Python has no root certificates* (python.org installs): double-click `Install Certificates.command` in `/Applications/Python 3.x/`, or run `pip install --upgrade certifi` (already in `requirements.txt`).
2. *A VPN, antivirus or company proxy re-signs HTTPS traffic* (this is what "self-signed certificate in certificate chain" usually means). Export the certificates your Mac already trusts and point Python at them:

   ```bash
   security find-certificate -a -p /System/Library/Keychains/SystemRootCertificates.keychain /Library/Keychains/System.keychain > ~/ca-bundle.pem
   export SSL_CERT_FILE=~/ca-bundle.pem
   ```

   Or set `SSL_CERT_FILE` to the `.pem` root certificate your IT department gives you. Add `export SSL_CERT_FILE=...` to `~/.zshrc` to keep it.
3. *Quick workaround:* open the posting in your browser, save it as PDF (or copy it into a `.txt`), and pass the file: `-j posting.pdf`.

This also applies to the API and LanguageTool calls.

## Tests

```bash
python -m unittest discover -s tests
```

Tests use a mocked model, so they run offline and need no API key.

## Tip

Always review the output before applying. ATS-friendly wording helps, but the facts must be yours.
