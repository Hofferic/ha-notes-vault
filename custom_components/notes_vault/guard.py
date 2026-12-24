"""Keeping passwords and keys out of the notes.

A note is in every backup, in the log of changes, in Obsidian, and in the context of any
assistant that reads it. This catches what looks like a secret by its form. It can't
know them all, so it doesn't replace telling an assistant not to write any. Imports
nothing from Home Assistant.
"""

from __future__ import annotations

import re

from .vault import VaultError


class SecretError(VaultError):
    """The text has something in it that looks like a secret. Says what kind."""


_FORMS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("a private key", re.compile(r"-----BEGIN (?:[A-Z0-9]+ )*PRIVATE KEY-----")),
    (
        "an access token (JWT)",
        re.compile(r"\beyJ[\w-]{10,}\.[\w-]{10,}\.[\w-]{10,}"),
    ),
    (
        "an API key or token",
        re.compile(
            r"\b(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_\w{30,}|glpat-[\w-]{20,}"
            r"|sk-[\w-]{20,}|xox[abposr]-[\w-]{10,}|AKIA[0-9A-Z]{16}"
            r"|AIza[\w-]{35}|hf_[A-Za-z0-9]{30,}|tskey-[\w-]{20,})"
        ),
    ),
    (
        "a login in an address",
        re.compile(
            r"\b[a-z][a-z0-9+.-]*://[^\s/:@]+:(?![<{$*])[^\s/@]+@", re.IGNORECASE
        ),
    ),
    (
        "a webhook address",
        re.compile(r"/api/webhook/(?![<{$])[\w-]{16,}"),
    ),
)

#: "password: x", also in a table, a list or bold, and in German.
_NAMED = re.compile(
    r"""(?ix)
    (?:^|[\s|*_`"'-])
    (?:pass(?:wor[dt]|code|phrase)|kennwort|pwd|psk|pin(?:[- ]?code)?|alarmcode
       |(?:api|setup|auth|access|secret|wifi|wlan|netzwerk)?[-_ ]?
        (?:key|token|secret|schlüssel|passwort)
       |client[-_ ]?secret)
    [*_`"']*\s*(?:[:=]|\|)\s*[*_`"']*
    (?P<value>[^\s|]+)
    [*_`"']*\s*(?:\||$)
    """
)
_DIGITS = re.compile(r"\d{4,}$")


def _is_value(value: str, name: str) -> bool:
    """Tell a secret from where it's kept, or from a placeholder."""
    value = value.strip("*_`\"'.,;")
    if len(value) < 4 or re.match(r"[\[<{$/(!#]|https?:|\.{1,2}/", value):
        return False
    if value.casefold().startswith(("secrets.", "!secret")) or set(value) <= set(
        "*xX.•…"
    ):
        return False
    if _DIGITS.match(value):
        return bool(re.search(r"(?i)pin|code|pass|kennwort", name))
    kinds = sum(
        bool(re.search(form, value)) for form in ("[a-z]", "[A-Z]", r"\d", r"[^\w]")
    )
    return len(value) >= 6 and bool(re.search(r"\d|[^\w.\-/]", value)) and kinds >= 2


def find_secrets(text: str) -> set[tuple[str, str]]:
    """Return what looks like a secret, as its kind and the text itself."""
    found = {(kind, m[0]) for kind, form in _FORMS for m in form.finditer(text)}
    for line in text.splitlines():
        for match in _NAMED.finditer(line):
            if _is_value(match["value"], match[0]):
                found.add(("a password, code or key", match["value"]))
    return found


def check_secrets(old: str, new: str) -> None:
    """Refuse a new text with a secret in it that the old one didn't have.

    The error never repeats the secret, as it ends up in logs and in chats.
    """
    if fresh := find_secrets(new) - find_secrets(old):
        raise SecretError(" and ".join(sorted({kind for kind, _ in fresh})))
