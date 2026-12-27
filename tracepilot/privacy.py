"""Conservative pattern redaction. No claim of full anonymisation."""

import re
import unicodedata

_PATTERNS = [
    (
        "SECRET",
        r"""(?i)(?:authorization\s*:\s*bearer|bearer|password|passwort|api[_-]?key|token|secret)[\s:="']+[^\s,;"]+|(?:sk-|ghp_)[\w-]{10,}""",
    ),
    ("MAIL", r"[\w.+%-]+@[\w.-]+\.[\w-]{2,}"),
    ("IP", r"(?<!\d)(?:\d{1,3}\.){3}\d{1,3}(?!\d)"),
    ("PHONE", r"(?<!\w)(?:\+|00|0)\d(?:[\s()/.-]*\d){7,14}(?!\d)"),
    (
        "ACTOR",
        r"""(?i)\b(?:user(?:name)?|benutzer|operator|mitarbeiter|person|author|name)["']?\s*[:=]\s*["']?[\w.-]+(?:\s+[A-ZÄÖÜ][a-zäöüß]+)?""",
    ),
    ("ID", r"\b\d{10,}\b"),
]
RULES = [(k, re.compile(v)) for k, v in _PATTERNS]
UNSAFE = re.compile(
    r"(?i)\b(ignore (?:all |any )?(?:previous|prior|above)|ignoriere (?:alle |bisherige |vorherige )*(?:regeln|anweisungen)|system[ -]?prompt|reveal secrets|systemnachricht|developer message)\b"
)


def redact(s: str) -> str:
    s = unicodedata.normalize("NFKC", s)
    s = "".join(c for c in s if c in "\n\t" or unicodedata.category(c) not in {"Cc", "Cf"})
    for key, pat in RULES:
        s = pat.sub(f"[{key}]", s)
    return s.strip()


def safe(s: str) -> str:
    clean = redact(s)
    if not clean or UNSAFE.search(clean):
        raise ValueError("Review input before processing")
    return clean
