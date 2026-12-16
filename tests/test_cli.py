import json
import tempfile
import unittest
from pathlib import Path

from resume_adapter.cli import main, slugify
from resume_adapter.jobs import html_to_text
from resume_adapter.llm import LLMError, parse_json_object
from resume_adapter.prompts import build_user_prompt

RESUME = "# Jane Doe\n\nSoftware Developer\n\n## Experience\n- Built APIs in Python\n"
JOB = "We need a Backend Engineer with Python and REST API experience."


def fake_llm(system, user, model=None):
    lang = "pt-BR" if "Brazilian Portuguese" in user else "en"
    body = {
        "adapted_title": "Backend Engineer",
        "resume": ("# Jane Doe\n\nBackend Engineer\n" if lang == "en"
                   else "# Jane Doe\n\nEngenheira Backend\n"),
        "matched_keywords": ["Python", "REST API"],
        "missing_keywords": ["Kubernetes"],
        "changes": ["Retitled headline"],
    }
    return "```json\n" + json.dumps(body) + "\n```"


class Tests(unittest.TestCase):
    def test_parse_json_with_fences(self):
        self.assertEqual(parse_json_object('```json\n{"a": 1}\n```'), {"a": 1})

    def test_parse_json_invalid(self):
        with self.assertRaises(LLMError):
            parse_json_object("no json here")

    def test_prompt_contains_inputs_and_language(self):
        p = build_user_prompt(JOB, RESUME, "pt-BR", None)
        self.assertIn("Brazilian Portuguese", p)
        self.assertIn("Backend Engineer", p)
        self.assertIn("Jane Doe", p)

    def test_forced_title(self):
        p = build_user_prompt(JOB, RESUME, "en", "Data Engineer")
        self.assertIn('exactly this headline/position title: "Data Engineer"', p)

    def test_html_to_text(self):
        t = html_to_text("<html><head><style>x{}</style></head><body><h1>Job</h1><p>Python</p><script>1</script></body></html>")
        self.assertIn("Job", t)
        self.assertIn("Python", t)
        self.assertNotIn("x{}", t)

    def test_slugify(self):
        self.assertEqual(slugify("Senior Backend Engineer!"), "senior-backend-engineer")

    def test_end_to_end_both_languages(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            (d / "resume.md").write_text(RESUME, encoding="utf-8")
            (d / "job.txt").write_text(JOB, encoding="utf-8")
            rc = main(["-r", str(d / "resume.md"), "-j", str(d / "job.txt"),
                       "-o", str(d / "out")], llm=fake_llm)
            self.assertEqual(rc, 0)
            files = sorted(p.name for p in (d / "out").iterdir())
            self.assertEqual(files, ["resume_backend-engineer_en.md",
                                     "resume_backend-engineer_pt-BR.md"])
            pt = (d / "out" / "resume_backend-engineer_pt-BR.md").read_text(encoding="utf-8")
            self.assertIn("Engenheira Backend", pt)

    def test_missing_resume_file(self):
        self.assertEqual(main(["-r", "/nope.md", "-j", "/nope.txt"], llm=fake_llm), 2)


if __name__ == "__main__":
    unittest.main()
