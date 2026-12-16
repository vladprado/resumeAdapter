import json
import tempfile
import unittest
from pathlib import Path

from resume_adapter.cli import main
from resume_adapter.pdfio import PDFError, read_pdf_text, write_pdf

MD = """# Jane Doe

Software Developer

## Experiência Profissional

### Desenvolvedora, Example Corp (2019 - Presente)
- Criei **APIs REST** em Python para 20+ equipes.
- Automação de implantação & redução de 40% no tempo.

## Formação Acadêmica

Tecnologia em Informática, UPIS (2002)
"""


def fake_llm(system, user, model=None):
    return json.dumps({
        "adapted_title": "Backend Engineer",
        "resume": MD,
        "matched_keywords": ["Python"],
        "missing_keywords": [],
        "changes": ["x"],
    })


class PDFTests(unittest.TestCase):
    def test_roundtrip_text_and_accents(self):
        with tempfile.TemporaryDirectory() as d:
            pdf = Path(d) / "r.pdf"
            write_pdf(MD, pdf, title="Jane")
            text = read_pdf_text(pdf)
            for needle in ["Jane Doe", "Experiência Profissional", "Formação Acadêmica",
                           "APIs REST", "implantação & redução"]:
                self.assertIn(needle, text)

    def test_empty_pdf_raises(self):
        with tempfile.TemporaryDirectory() as d:
            pdf = Path(d) / "blank.pdf"
            write_pdf("", pdf)
            with self.assertRaises(PDFError):
                read_pdf_text(pdf)

    def test_cli_pdf_in_pdf_out(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            write_pdf(MD, d / "resume.pdf")
            (d / "job.txt").write_text("Backend Engineer, Python", encoding="utf-8")
            rc = main(["-r", str(d / "resume.pdf"), "-j", str(d / "job.txt"),
                       "-l", "en", "-o", str(d / "out")], llm=fake_llm)
            self.assertEqual(rc, 0)
            names = [p.name for p in (d / "out").iterdir()]
            self.assertEqual(names, ["resume_backend-engineer_en.pdf"])

    def test_cli_both_formats_and_pdf_job(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            (d / "resume.md").write_text(MD, encoding="utf-8")
            write_pdf("# Backend Engineer\n\nPython and REST APIs", d / "job.pdf")
            rc = main(["-r", str(d / "resume.md"), "-j", str(d / "job.pdf"),
                       "-l", "en", "-f", "both", "-o", str(d / "out")], llm=fake_llm)
            self.assertEqual(rc, 0)
            names = sorted(p.name for p in (d / "out").iterdir())
            self.assertEqual(names, ["resume_backend-engineer_en.md",
                                     "resume_backend-engineer_en.pdf"])


if __name__ == "__main__":
    unittest.main()
