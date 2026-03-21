"""PDF analysis and unlock/write logic using pypdf."""

# SPDX-License-Identifier: MIT

from __future__ import annotations

import warnings
from dataclasses import dataclass, field
from enum import Enum, auto
from pathlib import Path

from pypdf import PasswordType, PdfReader, PdfWriter
from pypdf.errors import PdfReadError


def _fmt_err(e: Exception) -> str:
    try:
        s = str(e).strip()
        return s if s else type(e).__name__
    except Exception:
        return type(e).__name__


def _warning_text(w: object) -> str:
    try:
        return str(getattr(w, "message", w))
    except Exception:
        try:
            return repr(w)
        except Exception:
            return "<unprintable warning>"


# Max numbered suffixes scanned for `name_no_pw (n).pdf` before giving up (pathological dirs).
_OUTPUT_COLLISION_LIMIT = 100_000


class EncryptionStatus(Enum):
    NOT_ENCRYPTED = auto()
    PERMISSIONS_ONLY = auto()
    OPEN_PASSWORD_REQUIRED = auto()


@dataclass
class AnalyzeOutcome:
    """Result of opening and inspecting a PDF."""

    status: EncryptionStatus | None
    error: str | None = None


@dataclass
class UnlockResult:
    success: bool = False
    output_path: Path | None = None
    warnings: list[str] = field(default_factory=list)
    wrong_password: bool = False
    validation_message: str | None = None
    read_error: str | None = None
    write_error: str | None = None


def analyze_pdf(path: Path) -> AnalyzeOutcome:
    path = path.expanduser()
    if not path.is_file():
        return AnalyzeOutcome(status=None, error="Not a file or file does not exist.")

    try:
        reader = PdfReader(str(path), strict=False)
    except Exception as e:
        return AnalyzeOutcome(status=None, error=_fmt_err(e))

    if not reader.is_encrypted:
        return AnalyzeOutcome(EncryptionStatus.NOT_ENCRYPTED)

    try:
        empty_decrypt = reader.decrypt("")
    except Exception as e:
        return AnalyzeOutcome(status=None, error=_fmt_err(e))

    if empty_decrypt != PasswordType.NOT_DECRYPTED:
        return AnalyzeOutcome(EncryptionStatus.PERMISSIONS_ONLY)

    return AnalyzeOutcome(EncryptionStatus.OPEN_PASSWORD_REQUIRED)


def status_display_text(status: EncryptionStatus) -> str:
    if status is EncryptionStatus.NOT_ENCRYPTED:
        return "Not encrypted — a copy will be saved with the _no_pw suffix."
    if status is EncryptionStatus.PERMISSIONS_ONLY:
        return (
            "Permissions / encryption present; no open password — "
            "leave the password field empty and click Unlock."
        )
    return "Open password required — enter your password and click Unlock."


def _next_output_path(input_path: Path) -> Path | None:
    parent = input_path.parent
    stem = input_path.stem
    candidate = parent / f"{stem}_no_pw.pdf"
    if not candidate.exists():
        return candidate
    n = 1
    while n <= _OUTPUT_COLLISION_LIMIT:
        p = parent / f"{stem}_no_pw ({n}).pdf"
        if not p.exists():
            return p
        n += 1
    return None


def unlock_pdf(input_path: Path, password: str, status: EncryptionStatus) -> UnlockResult:
    """
    Write an unencrypted copy next to input_path using the given password when required.
    Caller must pass the same ``status`` from a prior successful analyze_pdf on this file.
    """
    input_path = input_path.expanduser()
    if not input_path.is_file():
        return UnlockResult(read_error="Not a file or file does not exist.")

    if status is EncryptionStatus.OPEN_PASSWORD_REQUIRED and not (password or "").strip():
        return UnlockResult(validation_message="This PDF requires an open password.")

    try:
        reader = PdfReader(str(input_path), strict=False)
    except Exception as e:
        return UnlockResult(read_error=_fmt_err(e))

    out_path: Path | None = None
    try:
        if reader.is_encrypted:
            decrypt_failed: bool
            if status is EncryptionStatus.PERMISSIONS_ONLY:
                # Ignore the password field: open password is empty; stray typing must not fail unlock.
                decrypt_failed = reader.decrypt("") == PasswordType.NOT_DECRYPTED
            elif status is EncryptionStatus.OPEN_PASSWORD_REQUIRED:
                decrypt_failed = reader.decrypt(password) == PasswordType.NOT_DECRYPTED
            else:
                # Analyzed as not encrypted but file was replaced with an encrypted one.
                decrypt_failed = reader.decrypt(password or "") == PasswordType.NOT_DECRYPTED
            if decrypt_failed:
                return UnlockResult(wrong_password=True)

        out_path = _next_output_path(input_path)
        if out_path is None:
            return UnlockResult(
                read_error="Too many numbered copies already exist beside this file; remove or rename some.",
            )

        writer = PdfWriter()
        caught: list[str] = []
        try:
            with warnings.catch_warnings(record=True) as wrec:
                warnings.simplefilter("always")
                writer.append(reader, import_outline=True)
            caught = [_warning_text(w) for w in wrec]
        except Exception as e_outline:
            writer = PdfWriter()
            try:
                with warnings.catch_warnings(record=True) as wrec:
                    warnings.simplefilter("always")
                    writer.append(reader, import_outline=False)
                caught = [_warning_text(w) for w in wrec]
                caught.append(
                    "Bookmarks/outline were not imported (outline merge failed; saved without outline).",
                )
            except Exception:
                raise e_outline

        with warnings.catch_warnings(record=True) as wrec2:
            warnings.simplefilter("always")
            with open(out_path, "wb") as f:
                writer.write(f)
            caught.extend(_warning_text(w) for w in wrec2)

        return UnlockResult(success=True, output_path=out_path, warnings=caught)
    except PdfReadError as e:
        if out_path is not None and out_path.exists():
            try:
                out_path.unlink()
            except OSError:
                pass
        return UnlockResult(read_error=_fmt_err(e))
    except OSError as e:
        if out_path is not None and out_path.exists():
            try:
                out_path.unlink()
            except OSError:
                pass
        return UnlockResult(write_error=_fmt_err(e))
    except Exception as e:
        if out_path is not None and out_path.exists():
            try:
                out_path.unlink()
            except OSError:
                pass
        return UnlockResult(read_error=_fmt_err(e))
