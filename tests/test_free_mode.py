import tempfile
import unittest
from pathlib import Path

from resume_adapter.cli import extract_markdown, main
from resume_adapter.pdfio import read_pdf_text, write_pdf
from resume_adapter.prompts import SYSTEM_PROMPT, build_manual_prompt

RESUME = "# Jane Doe\n\nSoftware Developer\n\n## Experience\n- Built APIs in Python\n"
REPLY = """Here is your resume:

```markdown
# Jane Doe

Backend Engineer

## Experiência Profissional
- Criei APIs REST em Python
```

Title: Backend Engineer
Missing keywords: Kubernetes
"""


class FreeModeTests(unittest.TestCase):
    def test_manual_prompt_has_no_json_and_has_content(self):
        p = build_manual_prompt("Backend Engineer job", RESUME, "pt-BR", None)
        self.assertNotIn("JSON", p)
        self.assertNotIn("missing_keywords", p)
        self.assertIn("```markdown", p)
        self.assertIn("Backend Engineer job", p)
        self.assertIn("Jane Doe", p)
        self.assertIn("Never invent", p)
        self.assertIn("JSON", SYSTEM_PROMPT)  # API mode unchanged

    def test_extract_markdown(self):
        md = extract_markdown(REPLY)
        self.assertTrue(md.startswith("# Jane Doe"))
        self.assertNotIn("Title:", md)
        self.assertEqual(extract_markdown("# plain\ntext"), "# plain\ntext\n")

    def test_prompt_only_needs_no_api_key_and_makes_no_call(self):
        import os
        os.environ.pop("ANTHROPIC_API_KEY", None)

        def boom(*a, **k):
            raise AssertionError("LLM must not be called in prompt-only mode")

        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            (d / "resumes").mkdir()
            (d / "resumes" / "resume_en.md").write_text(RESUME)
            (d / "resumes" / "resume_pt-BR.md").write_text(RESUME.replace("Developer", "Desenvolvedora"))
            (d / "job.txt").write_text("Backend Engineer, Python")
            rc = main(["-j", str(d / "job.txt"), "-d", str(d / "resumes"),
                       "-o", str(d / "out"), "--prompt-only"], llm=boom)
            self.assertEqual(rc, 0)
            self.assertEqual(sorted(p.name for p in (d / "out").iterdir()),
                             ["prompt_en.txt", "prompt_pt-BR.txt"])
            self.assertIn("Desenvolvedora", (d / "out" / "prompt_pt-BR.txt").read_text())

    def test_render_reply_to_pdf(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            (d / "reply.txt").write_text(REPLY, encoding="utf-8")
            rc = main(["--render", str(d / "reply.txt"), "-o", str(d / "out")])
            self.assertEqual(rc, 0)
            text = read_pdf_text(d / "out" / "reply.pdf")
            self.assertIn("Experiência Profissional", text)
            self.assertNotIn("Missing keywords", text)


if __name__ == "__main__":
    unittest.main()
