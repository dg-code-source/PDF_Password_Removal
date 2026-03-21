"""Stress / edge-case tests for pdf_unlock (python tests/test_hard_pdf_unlock.py)."""

# SPDX-License-Identifier: MIT

from __future__ import annotations

import contextlib
import io
import sys
import tempfile
from pathlib import Path
from unittest import mock

_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

import pdf_unlock
from pypdf import PdfWriter
from pdf_unlock import EncryptionStatus, analyze_pdf, unlock_pdf


def _assert(cond: bool, msg: str) -> None:
    if not cond:
        raise AssertionError(msg)


def _write_pdf(
    path: Path,
    *,
    encrypt_user: str | None = None,
    encrypt_owner: str | None = None,
    algorithm: str | None = None,
) -> None:
    w = PdfWriter()
    w.add_blank_page(width=72, height=72)
    if encrypt_user is not None:
        if algorithm:
            w.encrypt(encrypt_user, encrypt_owner, algorithm=algorithm)
        else:
            w.encrypt(encrypt_user, encrypt_owner)
    with open(path, "wb") as f:
        w.write(f)


def main() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        t = Path(tmp)

        # Empty file (pypdf may print to stderr; keep test output clean)
        empty = t / "empty.pdf"
        empty.write_bytes(b"")
        buf = io.StringIO()
        with contextlib.redirect_stderr(buf):
            ae = analyze_pdf(empty)
        _assert(ae.error is not None and ae.status is None, "empty file should fail analyze")

        # Garbage bytes
        bad = t / "bad.pdf"
        bad.write_bytes(b"%PDF-1.4\nnot a real pdf")
        buf2 = io.StringIO()
        with contextlib.redirect_stderr(buf2):
            ab = analyze_pdf(bad)
        _assert(ab.error is not None, "garbage should fail analyze")

        # Unicode path (common Windows / OneDrive scenario)
        uni = t / "тест_файл.pdf"
        _write_pdf(uni)
        au = analyze_pdf(uni)
        _assert(au.status == EncryptionStatus.NOT_ENCRYPTED, "unicode path analyze")
        ru = unlock_pdf(uni, "", au.status)
        _assert(ru.success and ru.output_path and ru.output_path.exists(), f"unicode unlock {ru}")

        # AES-256 encrypted
        aes = t / "aes.pdf"
        _write_pdf(aes, encrypt_user="pw", encrypt_owner="ow", algorithm="AES-256")
        aa = analyze_pdf(aes)
        _assert(aa.status == EncryptionStatus.OPEN_PASSWORD_REQUIRED, "aes analyze")
        ra = unlock_pdf(aes, "pw", aa.status)
        _assert(ra.success, f"aes unlock {ra}")

        # Collision: primary output missing but (1) exists — must not reuse slot incorrectly
        col = t / "c.pdf"
        _write_pdf(col)
        first = t / "c_no_pw.pdf"
        first.write_text("not a pdf", encoding="utf-8")
        alt = t / "c_no_pw (1).pdf"
        _write_pdf(alt)  # exists as file
        rc = unlock_pdf(col, "", EncryptionStatus.NOT_ENCRYPTED)
        _assert(rc.success, "collision unlock")
        _assert(rc.output_path.name == "c_no_pw (2).pdf", f"expected c_no_pw (2).pdf got {rc.output_path}")

        # Output path is an existing directory (Windows: name clash)
        dircol = t / "d.pdf"
        _write_pdf(dircol)
        dir_block = t / "d_no_pw.pdf"
        dir_block.mkdir()
        rd = unlock_pdf(dircol, "", EncryptionStatus.NOT_ENCRYPTED)
        _assert(rd.success and rd.output_path.name == "d_no_pw (1).pdf", f"dir block {rd}")

        # Obstructed primary output name: existing file forces numbered suffix (Windows chmod is unreliable for "cannot write").
        obs = t / "o.pdf"
        _write_pdf(obs)
        block = t / "o_no_pw.pdf"
        block.write_bytes(b"block")
        robs = unlock_pdf(obs, "", EncryptionStatus.NOT_ENCRYPTED)
        _assert(robs.success and robs.output_path.name == "o_no_pw (1).pdf", f"obstructed {robs}")

        # Password with Unicode (UTF-8 user password)
        up = t / "unicode_pw.pdf"
        pwd = "パスワード"
        _write_pdf(up, encrypt_user=pwd, encrypt_owner="o")
        ap = analyze_pdf(up)
        _assert(ap.status == EncryptionStatus.OPEN_PASSWORD_REQUIRED, "unicode pw analyze")
        rp = unlock_pdf(up, pwd, ap.status)
        _assert(rp.success, f"unicode password unlock {rp}")

        # Encrypted PDF where decrypt("") raises (e.g. unsupported handler) must not crash analyze
        stub = t / "stub_enc.pdf"
        stub.write_bytes(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
        mreader = mock.MagicMock()
        mreader.is_encrypted = True
        mreader.decrypt.side_effect = NotImplementedError("encryption handler not supported")
        with mock.patch("pdf_unlock.PdfReader", return_value=mreader):
            astub = analyze_pdf(stub)
        _assert(
            astub.status is None and astub.error and "not supported" in astub.error,
            f"analyze should absorb decrypt errors: {astub}",
        )

        # Exhausted output collision slots
        plain = t / "slot.pdf"
        _write_pdf(plain)
        with mock.patch.object(pdf_unlock, "_next_output_path", return_value=None):
            rslot = unlock_pdf(plain, "", EncryptionStatus.NOT_ENCRYPTED)
        _assert(rslot.read_error and "Too many" in rslot.read_error, f"slot exhaustion {rslot}")

    print("test_hard_pdf_unlock: OK")


if __name__ == "__main__":
    main()
