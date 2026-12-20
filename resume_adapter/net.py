"""Shared HTTPS helper: sane certificate handling and a readable SSL error.

Certificate verification is NEVER disabled. The tool picks its trusted
certificates in this order:

1. the file named by the SSL_CERT_FILE environment variable (use this behind a
   company proxy or antivirus that re-signs HTTPS traffic)
2. the certifi bundle, if certifi is installed (fixes python.org Python on macOS)
3. Python's own defaults
"""

from __future__ import annotations

import os
import ssl
import urllib.error
import urllib.request
from urllib.parse import urlparse

SSL_HELP = """SSL certificate verification failed for {host}.

On a Mac this almost always has one of two causes:

1. Python has no root certificates (common with python.org Python).
   Fix: open Finder > Applications > "Python 3.x" and double-click
   "Install Certificates.command", or run:  pip install --upgrade certifi

2. A VPN, antivirus or company proxy re-signs HTTPS traffic with its own
   certificate. "self-signed certificate in certificate chain" points to this.
   Fix: export the Mac's trusted certificates and tell Python to use them:
     security find-certificate -a -p /System/Library/Keychains/SystemRootCertificates.keychain /Library/Keychains/System.keychain > ~/ca-bundle.pem
     export SSL_CERT_FILE=~/ca-bundle.pem
   (If your IT department gave you a .pem file for the company root certificate, set SSL_CERT_FILE to that instead.
   If the certificate was installed only for your user, also add ~/Library/Keychains/login.keychain-db to the security command.)

Quick workaround: open the page in your browser, save it as PDF or text, and pass
that file with -j. This tool never turns certificate checking off."""


def ssl_context() -> ssl.SSLContext:
    cafile = os.environ.get("SSL_CERT_FILE")
    if cafile and os.path.isfile(os.path.expanduser(cafile)):
        return ssl.create_default_context(cafile=os.path.expanduser(cafile))
    try:
        import certifi
        return ssl.create_default_context(cafile=certifi.where())
    except ImportError:
        return ssl.create_default_context()


def is_cert_error(exc: BaseException) -> bool:
    reason = getattr(exc, "reason", exc)
    return isinstance(reason, ssl.SSLCertVerificationError) or isinstance(exc, ssl.SSLCertVerificationError)


def urlopen(req: urllib.request.Request, timeout: int = 30):
    return urllib.request.urlopen(req, timeout=timeout, context=ssl_context())


def friendly_ssl_message(req_or_url) -> str:
    url = req_or_url.full_url if hasattr(req_or_url, "full_url") else str(req_or_url)
    return SSL_HELP.format(host=urlparse(url).hostname or url)
