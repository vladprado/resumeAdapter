import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from resume_adapter.cli import choose_languages, main
from resume_adapter.detect import detect_language

PT_JOB = """Desenvolvedor Backend Pleno
Estamos em busca de uma pessoa desenvolvedora para atuar na construção de APIs REST.
Requisitos: experiência sólida com Python, Django, PostgreSQL, Docker e AWS.
Conhecimento em CI/CD, Git, Kubernetes e metodologias ágeis. Diferencial: Terraform.
Você vai trabalhar com a nossa equipe de engenharia em um ambiente remoto."""

EN_JOB = """Backend Engineer
We are looking for a Backend Engineer to design and maintain REST APIs.
Requirements:
- 5+ years of experience with Python
- Strong SQL skills and familiarity with CI/CD pipelines
You will work with our team to build the platform."""

BILINGUAL = """Backend Engineer / Engenheiro Backend
We are looking for an engineer with experience in Python. Estamos buscando uma pessoa com experiência em Python.
Requirements / Requisitos: knowledge of APIs, conhecimento de APIs."""

EN_RESUME = "# Jane Doe\n\nSoftware Developer\n\n## Experience\n- Built APIs\n"
PT_RESUME = "# Jane Doe\n\nDesenvolvedora de Software\n\n## Experiência Profissional\n- Criei APIs\n"


class Detect(unittest.TestCase):
    def test_clear_cases(self):
        self.assertEqual(detect_language(PT_JOB), "pt-BR")
        self.assertEqual(detect_language(EN_JOB), "en")

    def test_english_posting_from_brazilian_company(self):
        text = ("Senior Data Engineer at Acme Brasil, Sao Paulo (remote). You will be "
                "responsible for building data pipelines. We value ownership and strong "
                "communication. Requirements: experience with Spark, Airflow and SQL.")
        self.assertEqual(detect_language(text), "en")

    def test_undecidable_cases_return_none(self):
        self.assertIsNone(detect_language("Backend Engineer"))
        self.assertIsNone(detect_language(""))
        self.assertIsNone(detect_language(BILINGUAL))

    def test_urls_and_emails_do_not_count(self):
        self.assertIsNone(detect_language("Contact jobs@empresa.com.br https://empresa.com/vagas Python"))


class ChooseLanguages(unittest.TestCase):
    def test_modes(self):
        self.assertEqual(choose_languages("auto", PT_JOB)[0], ["pt-BR"])
        self.assertEqual(choose_languages("auto", EN_JOB)[0], ["en"])
        self.assertEqual(choose_languages("auto", "Backend Engineer")[0], ["en", "pt-BR"])
        self.assertEqual(choose_languages("auto", BILINGUAL)[0], ["en", "pt-BR"])
        self.assertEqual(choose_languages("en", PT_JOB)[0], ["en"])       # explicit wins
        self.assertEqual(choose_languages("pt-BR", EN_JOB)[0], ["pt-BR"])
        self.assertEqual(choose_languages("both", EN_JOB)[0], ["en", "pt-BR"])


def make_llm(calls):
    def llm(system, user, model=None):
        calls.append(user)
        pt = "Brazilian Portuguese" in user
        return json.dumps({"adapted_title": "Backend", "resume": PT_RESUME if pt else EN_RESUME,
                           "matched_keywords": [], "missing_keywords": [], "changes": [],
                           "grammar_fixes": []})
    return llm


class EndToEnd(unittest.TestCase):
    def run_cli(self, job_text, extra=()):
        calls = []
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            (d / "resumes").mkdir()
            (d / "resumes" / "resume_en.md").write_text(EN_RESUME)
            (d / "resumes" / "resume_pt-BR.md").write_text(PT_RESUME)
            (d / "job.txt").write_text(job_text, encoding="utf-8")
            out = io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
                rc = main(["-j", str(d / "job.txt"), "-d", str(d / "resumes"),
                           "-o", str(d / "out"), *extra], llm=make_llm(calls))
            files = sorted(p.name for p in (d / "out").iterdir())
        return rc, files, calls, out.getvalue()

    def test_portuguese_posting_makes_only_portuguese_from_pt_resume(self):
        rc, files, calls, out = self.run_cli(PT_JOB)
        self.assertEqual(rc, 0)
        self.assertEqual(files, ["resume_backend_pt-BR.md"])
        self.assertEqual(len(calls), 1)
        self.assertIn("Desenvolvedora de Software", calls[0])
        self.assertIn("ALREADY written in the target language", calls[0])
        self.assertIn("detected", out)

    def test_english_posting_makes_only_english(self):
        rc, files, calls, _ = self.run_cli(EN_JOB)
        self.assertEqual(files, ["resume_backend_en.md"])
        self.assertEqual(len(calls), 1)

    def test_both_flag_still_makes_two(self):
        _, files, calls, _ = self.run_cli(EN_JOB, ["-l", "both"])
        self.assertEqual(files, ["resume_backend_en.md", "resume_backend_pt-BR.md"])

    def test_explicit_language_overrides_detection(self):
        _, files, _, _ = self.run_cli(EN_JOB, ["-l", "pt-BR"])
        self.assertEqual(files, ["resume_backend_pt-BR.md"])

    def test_unclear_posting_falls_back_to_both(self):
        rc, files, _, out = self.run_cli("Backend Engineer")
        self.assertEqual(files, ["resume_backend_en.md", "resume_backend_pt-BR.md"])
        self.assertIn("Could not tell", out)

    def test_prompt_only_follows_posting_language(self):
        _, files, _, _ = self.run_cli(PT_JOB, ["--prompt-only"])
        self.assertEqual(files, ["prompt_pt-BR.txt"])


if __name__ == "__main__":
    unittest.main()
