"""Verify the original selection records without loading photographs or models."""

from hashlib import sha256
from pathlib import Path

ROOT = Path(__file__).parent
LOCK = {
    name: digest
    for digest, name in (
        line.split("  ", 1)
        for line in (ROOT / "frozen.sha256").read_text(encoding="ascii").splitlines()
    )
}


def read(name: str) -> bytes:
    """Fail closed on missing or changed records, including valid-looking edits."""
    if name not in LOCK:
        raise ValueError(f"No frozen selection record named {name}.")
    data = (ROOT / name).read_bytes().replace(b"\r\n", b"\n")
    if sha256(data).hexdigest() != LOCK[name]:
        raise ValueError(
            f"Frozen selection record changed: {name}. "
            "Restore the original before replaying. Save new experiments separately."
        )
    return data


def verify() -> None:
    for name in LOCK:
        read(name)


if __name__ == "__main__":
    verify()
    print(f"Verified {len(LOCK)} frozen records. No photographs or models loaded.")
