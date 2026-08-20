import hashlib
import re

_WHITESPACE = re.compile(r"\s+")


def normalize_text(text: str) -> str:
    return _WHITESPACE.sub(" ", text or "").strip().lower()


def content_hash(*parts: str | None) -> str:
    """SHA-256 over the normalized concatenation of the document content."""
    digest = hashlib.sha256()
    for part in parts:
        digest.update(normalize_text(part or "").encode("utf-8"))
        digest.update(b"\x1f")
    return digest.hexdigest()


def hash_identifier(value: str) -> str:
    """One-way hash for values that must never be stored raw (e.g. IP)."""
    return hashlib.sha256(value.encode("utf-8")).hexdigest()[:32]
