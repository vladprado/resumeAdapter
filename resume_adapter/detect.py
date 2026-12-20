"""Offline language detection for job postings: English vs Brazilian Portuguese.

Counts common function words that are distinctive for each language (words
spelled the same in both, like "a", "e", "no", are left out). No network, no AI.
"""

from __future__ import annotations

import re

_EN = set("""
the and of to in for with you we our your is are will be that this have has
from or by at an it their they who what which about work team skills
experience requirements responsibilities ability strong including must
looking join role position years knowledge
""".split())

_PT = set("""
de da do dos das para com em os uma um que não nao você voce nós nos nossa
nosso seu sua são sao por mais ao aos pela pelo como ou se ser ter será
experiência experiencia vaga requisitos responsabilidades conhecimento
conhecimentos empresa equipe habilidades desejável diferencial atuação
atuacao área area anos sólida solida
""".split())

_PT_CHARS = re.compile(r"[ãõçáéíóúâêôà]", re.I)
_NOISE = re.compile(r"https?://\S+|\S+@\S+|\S+\.(?:com|org|net|io)\b\S*", re.I)
MIN_HITS = 5      # fewer function words than this = not enough text to decide
MIN_RATIO = 2.0   # the winner must beat the other language by this factor


def language_scores(text: str) -> tuple[float, float]:
    text = _NOISE.sub(" ", text)
    words = re.findall(r"[^\W\d_]+", text.lower(), re.U)
    en = sum(1 for w in words if w in _EN)
    pt = sum(1 for w in words if w in _PT)
    pt += 0.3 * len(_PT_CHARS.findall(text))  # accents are a strong pt-BR signal
    return float(en), pt


def detect_language(text: str) -> str | None:
    """Return 'en', 'pt-BR', or None when the text is too short or mixed to tell."""
    en, pt = language_scores(text)
    if max(en, pt) < MIN_HITS:
        return None
    if en >= MIN_RATIO * pt:
        return "en"
    if pt >= MIN_RATIO * en:
        return "pt-BR"
    return None
