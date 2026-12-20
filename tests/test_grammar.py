import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from resume_adapter.cli import main
from resume_adapter.grammar import (GrammarError, _chunks, basic_checks, check_text,
                                    languagetool_check, strip_markdown)
from resume_adapter.pdfio import write_pdf
from resume_adapter.prompts import JSON_OUTPUT, MANUAL_OUTPUT, build_manual_prompt, SYSTEM_PROMPT


def run(argv, llm=None):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        rc = main(argv, llm=llm) if llm else main(argv)
    return rc, out.getvalue(), err.getvalue()


class BasicChecks(unittest.TestCase):
    def kinds(self, text):
        return [i.message for i in basic_checks(text)]

    def test_english_problems(self):
        msgs = self.kinds("Built the the API ,with Python,SQL (and Git.\nDone  twice.")
        joined = " | ".join(msgs)
        for expected in ["Repeated word: 'the'", "Space before punctuation",
                         "Missing space after punctuation", "Unbalanced '()'",
                         "More than one space"]:
            self.assertIn(expected, joined)

    def test_portuguese_problems_and_accents(self):
        msgs = self.kinds("Desenvolvi de de APIs em Python,SQL .\nAção  rápida")
        joined = " | ".join(msgs)
        self.assertIn("Repeated word: 'de'", joined)
        self.assertIn("Missing space after punctuation", joined)
        self.assertIn("More than one space", joined)

    def test_clean_text_has_no_issues(self):
        text = ("# Jane Doe\n\nBackend Engineer\njane@example.com | linkedin.com/in/jane\n\n"
                "- Cut costs by 1,000 USD, and improved uptime.\n- Redução de 40%, com Python e SQL.\n"
                "- That that is fine; he had had enough.\n")
        self.assertEqual(basic_checks(strip_markdown(text)), [])

    def test_no_false_positive_across_lines(self):
        self.assertEqual(basic_checks("Python\nPython"), [])

    def test_line_numbers_match_markdown_source(self):
        issues = check_text("# Title\n\n## Exp\n- Built the the API\n", "en")
        self.assertEqual(issues[0].line, 4)


class LanguageToolTests(unittest.TestCase):
    def test_parses_matches_and_sends_right_language(self):
        sent = []

        def fake_post(url, data):
            sent.append(data)
            return {"matches": [{"message": "Possible spelling mistake", "offset": 6,
                                 "length": 6, "replacements": [{"value": "receive"}]}]}

        for lang, code in (("en", "en-US"), ("pt-BR", "pt-BR")):
            issues = languagetool_check("I recieve it", lang, post=fake_post)
            self.assertEqual(sent[-1]["language"], code)
            self.assertEqual(issues[0].suggestions, ["receive"])
            self.assertEqual(issues[0].line, 1)

    def test_online_merges_without_duplicates_and_chunks(self):
        text = "line\n" * 6000  # > 15k chars -> 2 chunks
        self.assertEqual(len(list(_chunks(text))), 2)
        offs = [o for o, _ in _chunks(text)]
        self.assertEqual(offs[0], 0)
        self.assertEqual("".join(c for _, c in _chunks(text)), text)

    def test_unsupported_language(self):
        with self.assertRaises(GrammarError):
            languagetool_check("x", "fr")


class PromptTests(unittest.TestCase):
    def test_prompts_ask_for_proofreading_in_both_languages(self):
        self.assertIn("Proofread", SYSTEM_PROMPT)
        self.assertIn("orthographic agreement", SYSTEM_PROMPT)
        self.assertIn("US spelling", SYSTEM_PROMPT)
        self.assertIn("grammar_fixes", JSON_OUTPUT)
        self.assertIn("Grammar fixes:", MANUAL_OUTPUT)
        manual = build_manual_prompt("job", "resume", "pt-BR", None)
        self.assertIn("Proofread", manual)
        self.assertIn("Grammar fixes:", manual)
        self.assertNotIn("JSON", manual)


def fake_llm(system, user, model=None):
    return json.dumps({"adapted_title": "Backend Engineer",
                       "resume": "# Jane\n\nBackend Engineer\n- Built the the API\n",
                       "matched_keywords": [], "missing_keywords": [], "changes": [],
                       "grammar_fixes": ["Fixed 'recieve' to 'receive'"]})


class CLITests(unittest.TestCase):
    def test_check_command_pdf_and_language_from_filename(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            write_pdf("# Maria\n\n- Desenvolvi de de APIs\n", d / "resume_pt-BR.pdf")
            rc, out, _ = run(["--check", str(d / "resume_pt-BR.pdf")])
            self.assertEqual(rc, 0)
            self.assertIn("[pt-BR]", out)
            self.assertIn("Repeated word: 'de'", out)

    def test_check_needs_a_language(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "cv.md"
            f.write_text("hello")
            rc, _, err = run(["--check", str(f)])
            self.assertEqual(rc, 2)
            self.assertIn("-l en or -l pt-BR", err)

    def test_clean_file_reports_no_issues(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "resume_en.md"
            f.write_text("# Jane\n\n- Built APIs in Python.\n")
            rc, out, _ = run(["--check", str(f)])
            self.assertEqual(rc, 0)
            self.assertIn("no issues found", out)

    def test_grammar_flag_on_a_run_and_model_fixes_in_report(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            (d / "r.md").write_text("# Jane\n\nDeveloper\n")
            (d / "job.txt").write_text("Backend Engineer")
            rc, out, _ = run(["-r", str(d / "r.md"), "-j", str(d / "job.txt"), "-l", "en",
                              "-o", str(d / "out"), "--grammar"], llm=fake_llm)
            self.assertEqual(rc, 0)
            self.assertIn("Grammar fixes made by the model", out)
            self.assertIn("Fixed 'recieve'", out)
            self.assertIn("Repeated word: 'the'", out)

    def test_render_with_grammar_needs_language(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            (d / "reply.txt").write_text("```markdown\n# Jane\n- Built the the API\n```\n")
            rc, out, err = run(["--render", str(d / "reply.txt"), "-o", str(d / "o"), "--grammar"])
            self.assertEqual(rc, 0)
            self.assertIn("add -l en or -l pt-BR", err)
            rc, out, _ = run(["--render", str(d / "reply.txt"), "-o", str(d / "o"),
                              "--grammar", "-l", "en"])
            self.assertIn("Repeated word: 'the'", out)


if __name__ == "__main__":
    unittest.main()


class OnlineFallback(unittest.TestCase):
    def test_unreachable_service_falls_back_to_offline(self):
        from unittest import mock
        from resume_adapter import cli
        from resume_adapter.grammar import GrammarError

        real = cli.check_text

        def flaky(text, lang, online=False, **kw):
            if online:
                raise GrammarError("Could not reach LanguageTool")
            return real(text, lang, False)

        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "resume_en.md"
            f.write_text("# Jane\n\n- Built the the API\n")
            with mock.patch.object(cli, "check_text", flaky):
                rc, out, err = run(["--check", str(f), "--online-grammar"])
            self.assertEqual(rc, 0)
            self.assertIn("unavailable", err)
            self.assertIn("Repeated word: 'the'", out)
            self.assertIn("basic checks only", out)
