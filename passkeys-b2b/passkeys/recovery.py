"""Single-use recovery codes: shown once, stored only as hashes, each usable once."""

from __future__ import annotations

import hashlib
import hmac
import secrets


def new_codes(n: int = 10) -> tuple[list[str], set[str]]:
    """Return the codes to show the user once, and the hashes to store."""
    codes = [f"{secrets.token_hex(4)}-{secrets.token_hex(4)}" for _ in range(n)]
    return codes, {_hash(c) for c in codes}


def redeem(code: str, stored: set[str]) -> bool:
    """Use a code: True once, then it is gone."""
    digest = _hash(code.strip().lower())
    match = next((h for h in stored if hmac.compare_digest(h, digest)), None)
    if match is None:
        return False
    stored.discard(match)
    return True


def _hash(code: str) -> str:
    # The codes carry 64 random bits each, so a fast hash is enough; low-entropy secrets
    # (passwords) would need a slow one.
    return hashlib.sha256(code.encode()).hexdigest()
