import json
import tempfile
import unittest
from pathlib import Path

from resume_adapter.cli import main
from resume_adapter.library import _lang_of, find_resumes, init_folder
from resume_adapter.pdfio import write_pdf

EN = "# Jane Doe\n\nSoftware Developer\n\n## Experience\n- Built APIs\n"
PT = "# Jane Doe\n\nDesenvolvedora de Software\n\n## Experiência Profissional\n- Criei APIs\n"


def recording_llm(calls):
    def llm(system, user, model=None):
        calls.append(user)
        pt = "Brazilian Portuguese" in user
        return json.dumps({
            "adapted_title": "Backend Engineer",
            "resume": PT if pt else EN,
            "matched_keywords": [], "missing_keywords": [], "changes": [],
        })
    return llm


class LibraryTests(unittest.TestCase):
    def test_name_aliases(self):
        for stem in ["resume_en", "Resume-EN", "cv_english", "en"]:
            self.assertEqual(_lang_of(stem), "en", stem)
        for stem in ["resume_pt-BR", "resume_pt_br", "Resume-PTBR", "curriculo_pt", "pt-BR"]:
            self.assertEqual(_lang_of(stem), "pt-BR", stem)
        for stem in ["README", "notes", "resume"]:
            self.assertIsNone(_lang_of(stem), stem)

    def test_pdf_preferred_over_md(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            (d / "resume_en.md").write_text(EN)
            write_pdf(EN, d / "resume_en.pdf")
            self.assertEqual(find_resumes(d)["en"].suffix, ".pdf")

    def test_init_creates_templates_and_never_overwrites(self):
        with tempfile.TemporaryDirectory() as d:
            folder = Path(d) / "resumes"
            self.assertEqual(len(init_folder(folder)), 3)
            (folder / "resume_en.md").write_text("MY REAL RESUME")
            self.assertEqual(init_folder(folder), [])
            self.assertEqual((folder / "resume_en.md").read_text(), "MY REAL RESUME")

    def test_init_skips_language_user_already_has_as_pdf(self):
        with tempfile.TemporaryDirectory() as d:
            folder = Path(d)
            write_pdf(EN, folder / "resume_en.pdf")
            created = [p.name for p in init_folder(folder)]
            self.assertNotIn("resume_en.md", created)
            self.assertIn("resume_pt-BR.md", created)

    def test_each_language_uses_its_own_resume(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            (d / "resumes").mkdir()
            (d / "resumes" / "resume_en.md").write_text(EN)
            write_pdf(PT, d / "resumes" / "resume_pt-BR.pdf")
            (d / "job.txt").write_text("Backend Engineer")
            calls = []
            rc = main(["-j", str(d / "job.txt"), "-d", str(d / "resumes"),
                       "-o", str(d / "out")], llm=recording_llm(calls))
            self.assertEqual(rc, 0)
            en_call = next(c for c in calls if "English" in c)
            pt_call = next(c for c in calls if "Brazilian Portuguese" in c)
            self.assertIn("Software Developer", en_call)
            self.assertNotIn("Desenvolvedora", en_call)
            self.assertIn("Desenvolvedora de Software", pt_call)
            self.assertIn("ALREADY written in the target language", pt_call)
            # format follows each source: md for en, pdf for pt-BR
            self.assertEqual(sorted(p.name for p in (d / "out").iterdir()),
                             ["resume_backend-engineer_en.md",
                              "resume_backend-engineer_pt-BR.pdf"])

    def test_missing_language_falls_back_with_translation(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            (d / "resumes").mkdir()
            (d / "resumes" / "resume_en.md").write_text(EN)
            (d / "job.txt").write_text("Backend Engineer")
            calls = []
            rc = main(["-j", str(d / "job.txt"), "-d", str(d / "resumes"),
                       "-o", str(d / "out")], llm=recording_llm(calls))
            self.assertEqual(rc, 0)
            pt_call = next(c for c in calls if "Brazilian Portuguese" in c)
            self.assertIn("Software Developer", pt_call)
            self.assertIn("translate", pt_call)
            self.assertNotIn("ALREADY written", pt_call)

    def test_empty_folder_and_untouched_template_are_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            (d / "job.txt").write_text("Backend Engineer")
            self.assertEqual(main(["-j", str(d / "job.txt"), "-d", str(d / "none")],
                                  llm=recording_llm([])), 2)
            init_folder(d / "resumes")
            self.assertEqual(main(["-j", str(d / "job.txt"), "-d", str(d / "resumes")],
                                  llm=recording_llm([])), 2)

    def test_init_command_and_env_var(self):
        import os
        with tempfile.TemporaryDirectory() as d:
            folder = Path(d) / "mine"
            os.environ["RESUME_ADAPTER_DIR"] = str(folder)
            try:
                self.assertEqual(main(["--init"]), 0)
            finally:
                del os.environ["RESUME_ADAPTER_DIR"]
            self.assertTrue((folder / "resume_pt-BR.md").exists())


if __name__ == "__main__":
    unittest.main()
