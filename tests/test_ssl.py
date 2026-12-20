import http.server
import os
import shutil
import ssl
import subprocess
import tempfile
import threading
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

from resume_adapter import net
from resume_adapter.cli import main
from resume_adapter.grammar import GrammarError, _default_post
from resume_adapter.jobs import load_job
from resume_adapter.llm import LLMError, call_claude

JOB_HTML = (b"<html><body><h1>Backend Engineer</h1><p>We are looking for Python "
            b"and REST API experience.</p></body></html>")


class Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()
        self.wfile.write(JOB_HTML)

    def log_message(self, *a):
        pass


@unittest.skipUnless(shutil.which("openssl"), "openssl not installed")
class SelfSignedServer(unittest.TestCase):
    """Reproduces: CERTIFICATE_VERIFY_FAILED ... self-signed certificate."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        d = Path(cls.tmp.name)
        cls.cert, key = d / "cert.pem", d / "key.pem"
        subprocess.run(
            ["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-keyout", str(key),
             "-out", str(cls.cert), "-days", "2", "-subj", "/CN=localhost",
             "-addext", "subjectAltName=DNS:localhost,IP:127.0.0.1"],
            check=True, capture_output=True)
        cls.server = http.server.HTTPServer(("127.0.0.1", 0), Handler)
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.load_cert_chain(str(cls.cert), str(key))
        cls.server.socket = ctx.wrap_socket(cls.server.socket, server_side=True)
        cls.url = f"https://localhost:{cls.server.server_address[1]}/job"
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.tmp.cleanup()

    def setUp(self):
        self._env = mock.patch.dict(os.environ)
        self._env.start()
        os.environ.pop("SSL_CERT_FILE", None)

    def tearDown(self):
        self._env.stop()

    def test_untrusted_certificate_gives_friendly_error_not_a_bypass(self):
        with self.assertRaises(ValueError) as cm:
            load_job(self.url)
        msg = str(cm.exception)
        self.assertIn("SSL certificate verification failed for localhost", msg)
        self.assertIn("Install Certificates.command", msg)
        self.assertIn("SSL_CERT_FILE", msg)

    def test_ssl_cert_file_makes_it_work(self):
        os.environ["SSL_CERT_FILE"] = str(self.cert)
        text = load_job(self.url)
        self.assertIn("Backend Engineer", text)

    def test_cli_returns_2_with_help(self):
        import contextlib, io
        err = io.StringIO()
        with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
            rc = main(["-j", self.url, "--prompt-only", "-r", __file__.replace("test_ssl.py", "../examples/base_resume.md")])
        self.assertEqual(rc, 2)
        self.assertIn("SSL certificate verification failed", err.getvalue())

    def test_llm_and_grammar_get_the_same_help(self):
        cert_err = urllib.error.URLError(ssl.SSLCertVerificationError("self-signed certificate in certificate chain"))
        with mock.patch.object(net, "urlopen", side_effect=cert_err):
            with mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": "x"}):
                with self.assertRaises(LLMError) as c1:
                    call_claude("s", "u")
            with self.assertRaises(GrammarError) as c2:
                _default_post("https://api.languagetool.org/v2/check", {"text": "x"})
        for c in (c1, c2):
            self.assertIn("SSL certificate verification failed for", str(c.exception))


class ContextTests(unittest.TestCase):
    def test_verification_is_never_disabled(self):
        ctx = net.ssl_context()
        self.assertEqual(ctx.verify_mode, ssl.CERT_REQUIRED)
        self.assertTrue(ctx.check_hostname)

    def test_env_var_wins_over_certifi(self):
        with tempfile.NamedTemporaryFile(suffix=".pem") as f:
            with mock.patch.dict(os.environ, {"SSL_CERT_FILE": f.name}):
                with mock.patch("ssl.create_default_context") as m:
                    net.ssl_context()
                    m.assert_called_once_with(cafile=f.name)

    def test_certifi_used_when_available(self):
        try:
            import certifi
        except ImportError:
            self.skipTest("certifi not installed")
        with mock.patch.dict(os.environ):
            os.environ.pop("SSL_CERT_FILE", None)
            with mock.patch("ssl.create_default_context") as m:
                net.ssl_context()
                m.assert_called_once_with(cafile=certifi.where())


if __name__ == "__main__":
    unittest.main()
