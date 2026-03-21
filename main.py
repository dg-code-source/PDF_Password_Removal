"""Tkinter GUI: unlock PDFs and save an unencrypted copy next to the original."""

# SPDX-License-Identifier: MIT

from __future__ import annotations

import sys
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from typing import TYPE_CHECKING

from pdf_unlock import (
    EncryptionStatus,
    _fmt_err,
    analyze_pdf,
    status_display_text,
    unlock_pdf,
)

if TYPE_CHECKING:
    from pdf_unlock import AnalyzeOutcome


def _tk_safe(s: object) -> str:
    """Tcl/Tk cannot handle NUL in strings; strip them from user-visible text."""
    try:
        t = str(s)
    except Exception:
        try:
            t = repr(s)
        except Exception:
            t = ""
    return t.replace("\x00", "")


class App:
    def __init__(self) -> None:
        try:
            from tkinterdnd2 import DND_FILES, TkinterDnD
        except ImportError as e:
            raise RuntimeError(
                "The tkinterdnd2 package is required. Install it with: pip install tkinterdnd2"
            ) from e

        self.root = TkinterDnD.Tk()
        self.root.title("PDF password removal")
        self.root.minsize(420, 280)

        self._exit_code = 1
        self._path: Path | None = None
        self._status: EncryptionStatus | None = None
        self._bad_attempts = 0

        self._pwd = tk.StringVar()

        main = ttk.Frame(self.root, padding=12)
        main.pack(fill=tk.BOTH, expand=True)

        ttk.Label(main, text="Input PDF").grid(row=0, column=0, sticky=tk.W)
        self._path_lbl = ttk.Label(main, text="(none)", wraplength=380)
        self._path_lbl.grid(row=1, column=0, columnspan=2, sticky=tk.W)

        btn_row = ttk.Frame(main)
        btn_row.grid(row=2, column=0, columnspan=2, sticky=tk.W, pady=(8, 0))
        ttk.Button(btn_row, text="Browse…", command=self._browse).pack(side=tk.LEFT)

        drop_box = tk.Label(
            main,
            text="Drop PDF here",
            relief=tk.SUNKEN,
            padx=12,
            pady=24,
        )
        drop_box.grid(row=3, column=0, columnspan=2, sticky=tk.EW, pady=(12, 0))
        drop_box.drop_target_register(DND_FILES)
        drop_box.dnd_bind("<<Drop>>", self._on_drop)

        ttk.Label(main, text="Status").grid(row=4, column=0, sticky=tk.W, pady=(12, 0))
        self._status_lbl = ttk.Label(main, text="Choose a PDF file.", wraplength=380)
        self._status_lbl.grid(row=5, column=0, columnspan=2, sticky=tk.W)

        ttk.Label(main, text="Password (if required)").grid(
            row=6, column=0, sticky=tk.W, pady=(12, 0)
        )
        pwd_entry = ttk.Entry(main, textvariable=self._pwd, show="*", width=36)
        pwd_entry.grid(row=7, column=0, columnspan=2, sticky=tk.EW)

        self._unlock_btn = ttk.Button(main, text="Unlock", command=self._unlock, state=tk.DISABLED)
        self._unlock_btn.grid(row=8, column=0, columnspan=2, pady=(16, 0))

        main.columnconfigure(0, weight=1)
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

    def run(self) -> int:
        self.root.mainloop()
        return self._exit_code

    def _quit(self, code: int) -> None:
        self._exit_code = code
        self.root.quit()

    def _on_close(self) -> None:
        # Do not overwrite a terminal code from success (0) or fatal unlock paths (2–4).
        if self._exit_code != 1:
            self.root.quit()
            return
        self._quit(1)

    def _browse(self) -> None:
        p = filedialog.askopenfilename(
            title="Select PDF",
            filetypes=[("PDF files", "*.pdf"), ("All files", "*.*")],
        )
        if p:
            self._set_path(Path(p).expanduser())

    def _on_drop(self, event) -> None:
        data = getattr(event, "data", None)
        if data is None:
            return
        if isinstance(data, bytes):
            data = data.decode(sys.getfilesystemencoding() or "utf-8", errors="surrogateescape")
        elif not isinstance(data, str):
            try:
                data = str(data)
            except Exception:
                return
        try:
            paths = self.root.tk.splitlist(data)
        except tk.TclError:
            paths = []
        if not paths:
            return
        try:
            raw = str(paths[0]).strip()
        except Exception:
            return
        # Tcl / Windows often wraps paths with spaces in { ... }; Path must not include those braces.
        if len(raw) >= 2 and raw[0] == "{" and raw[-1] == "}":
            raw = raw[1:-1]
        self._set_path(Path(raw).expanduser())

    def _set_path(self, path: Path) -> None:
        self._path = path
        self._bad_attempts = 0
        self._pwd.set("")
        self._path_lbl.configure(text=_tk_safe(path))

        outcome = analyze_pdf(path)
        self._apply_analysis(outcome)

    def _apply_analysis(self, outcome: AnalyzeOutcome) -> None:
        if outcome.error:
            self._status = None
            self._status_lbl.configure(
                text=f"Could not open this PDF:\n{_tk_safe(outcome.error)}",
            )
            self._unlock_btn.configure(state=tk.DISABLED)
            return

        if outcome.status is None:
            self._status = None
            self._status_lbl.configure(text="Could not classify this PDF.")
            self._unlock_btn.configure(state=tk.DISABLED)
            return

        self._status = outcome.status
        self._status_lbl.configure(text=status_display_text(outcome.status))
        self._unlock_btn.configure(state=tk.NORMAL)

    def _unlock(self) -> None:
        if self._path is None or self._status is None:
            return

        password = self._pwd.get()
        try:
            result = unlock_pdf(self._path, password, self._status)
        except Exception as e:
            messagebox.showerror(
                "Unlock",
                _tk_safe(f"Unexpected error:\n{_fmt_err(e)}"),
            )
            self._quit(3)
            return

        if result.validation_message:
            messagebox.showerror("Unlock", _tk_safe(result.validation_message))
            return

        if result.wrong_password:
            self._bad_attempts += 1
            if self._bad_attempts >= 5:
                messagebox.showerror("Unlock", "Wrong password (5 attempts).")
                self._quit(2)
            else:
                messagebox.showerror(
                    "Unlock",
                    f"Wrong password ({self._bad_attempts}/5).",
                )
            return

        if result.read_error:
            messagebox.showerror(
                "Unlock",
                f"Could not process PDF:\n{_tk_safe(result.read_error)}",
            )
            self._quit(3)
            return

        if result.write_error:
            messagebox.showerror(
                "Unlock",
                f"Could not save file:\n{_tk_safe(result.write_error)}",
            )
            self._quit(4)
            return

        if result.success and result.output_path is not None:
            self._pwd.set("")
            messagebox.showinfo("Unlock", f"Saved:\n{_tk_safe(result.output_path)}")
            if result.warnings:
                clipped = []
                for w in result.warnings[:20]:
                    try:
                        sw = str(w)
                    except Exception:
                        try:
                            sw = repr(w)
                        except Exception:
                            sw = "<unprintable warning>"
                    clipped.append(_tk_safe(sw[:500] + ("…" if len(sw) > 500 else "")))
                messagebox.showwarning(
                    "Unlock",
                    "Saved with warnings:\n\n" + "\n".join(clipped),
                )
            self._quit(0)
            return

        messagebox.showerror(
            "Unlock",
            "Unexpected internal result from unlock (no success, error, or password state).",
        )
        self._quit(3)


def main() -> None:
    try:
        app = App()
        code = app.run()
    except tk.TclError as e:
        print(f"Could not start the GUI: {_fmt_err(e)}", file=sys.stderr)
        sys.exit(1)
    except Exception as e:
        print(f"Could not start the application: {_fmt_err(e)}", file=sys.stderr)
        sys.exit(1)
    sys.exit(code)


if __name__ == "__main__":
    main()
