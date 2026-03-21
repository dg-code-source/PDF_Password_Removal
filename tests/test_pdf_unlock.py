"""Non-interactive regression checks for pdf_unlock (run: python tests/test_pdf_unlock.py)."""

# SPDX-License-Identifier: MIT

from __future__ import annotations

import sys
import tempfile
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from pypdf import PdfWriter

from pdf_unlock import EncryptionStatus, analyze_pdf, unlock_pdf


def _write_simple_pdf(path: Path, encrypt_user: str | None = None, encrypt_owner: str | None = None) -> None:
    w = PdfWriter()
    w.add_blank_page(width=72, height=72)
    if encrypt_user is not None:
        w.encrypt(encrypt_user, encrypt_owner)
    with open(path, "wb") as f:
        w.write(f)


def _assert(cond: bool, msg: str) -> None:
    if not cond:
        raise AssertionError(msg)


def main() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        t = Path(tmp)

        # 1) Not encrypted -> copy
        p1 = t / "plain.pdf"
        _write_simple_pdf(p1)
        a1 = analyze_pdf(p1)
        _assert(a1.status == EncryptionStatus.NOT_ENCRYPTED and not a1.error, "plain analyze")
        r1 = unlock_pdf(p1, "", a1.status)
        _assert(r1.success and r1.output_path == t / "plain_no_pw.pdf", f"plain unlock {r1}")

        # 2) Open password
        p2 = t / "open.pdf"
        _write_simple_pdf(p2, encrypt_user="secret", encrypt_owner="own")
        a2 = analyze_pdf(p2)
        _assert(a2.status == EncryptionStatus.OPEN_PASSWORD_REQUIRED, "open analyze")
        rw = unlock_pdf(p2, "nope", a2.status)
        _assert(rw.wrong_password and not rw.success, "wrong pw")
        rok = unlock_pdf(p2, "secret", a2.status)
        _assert(rok.success and rok.output_path.name == "open_no_pw.pdf", f"open ok {rok}")

        # 3) Permissions-only: stray password in field must not break unlock
        p3 = t / "perm.pdf"
        _write_simple_pdf(p3, encrypt_user="", encrypt_owner="o")
        a3 = analyze_pdf(p3)
        _assert(a3.status == EncryptionStatus.PERMISSIONS_ONLY, "perm analyze")
        r3 = unlock_pdf(p3, "GARBAGE_TYPING", a3.status)
        _assert(r3.success, f"perm with garbage password should unlock: {r3}")

        # 4) Race: analyzed NOT_ENCRYPTED but file is encrypted — still unlock with password
        p4 = t / "race.pdf"
        _write_simple_pdf(p4, encrypt_user="x", encrypt_owner="y")
        r4 = unlock_pdf(p4, "x", EncryptionStatus.NOT_ENCRYPTED)
        _assert(r4.success, f"race unlock {r4}")

        r4b = unlock_pdf(p4, "", EncryptionStatus.NOT_ENCRYPTED)
        _assert(r4b.wrong_password, "race empty should fail")

        # 5) Collision naming
        p5 = t / "x.pdf"
        _write_simple_pdf(p5)
        unlock_pdf(p5, "", EncryptionStatus.NOT_ENCRYPTED)
        r5b = unlock_pdf(p5, "", EncryptionStatus.NOT_ENCRYPTED)
        _assert(r5b.output_path.name == "x_no_pw (1).pdf", f"collision {r5b.output_path}")

        # 6) Open password required + empty -> validation, not wrong_password
        r6 = unlock_pdf(p2, "", EncryptionStatus.OPEN_PASSWORD_REQUIRED)
        _assert(
            not r6.wrong_password and r6.validation_message,
            "empty open should validate not count wrong",
        )

        r6b = unlock_pdf(p2, "   \t  ", EncryptionStatus.OPEN_PASSWORD_REQUIRED)
        _assert(
            not r6b.wrong_password and r6b.validation_message,
            "whitespace-only open password should validate not count wrong",
        )

        # 7) Missing / non-file path
        missing = t / "nope.pdf"
        a7 = analyze_pdf(missing)
        _assert(a7.error and a7.status is None, "missing file analyze")
        r7 = unlock_pdf(missing, "", EncryptionStatus.NOT_ENCRYPTED)
        _assert(r7.read_error, "missing file unlock")
        r7b = unlock_pdf(missing, "", EncryptionStatus.OPEN_PASSWORD_REQUIRED)
        _assert(
            r7b.read_error and not r7b.validation_message,
            "missing file should not masquerade as empty-password validation",
        )

    print("test_pdf_unlock: OK")


if __name__ == "__main__":
    main()
