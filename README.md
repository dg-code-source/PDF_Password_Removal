# PDF password removal

Small **Python 3.13** GUI that reads a PDF and saves an **unencrypted** copy beside the original, using the suffix `_no_pw.pdf` (or `_no_pw (1).pdf`, etc. if that name exists).

`cryptography` is required so **pypdf** can handle modern PDF encryption (e.g. AES-256); it is listed in `requirements.txt`.

## Setup

```text
python -m venv .venv
```

Activate the venv, then install dependencies:

- **Windows (PowerShell):** `.\.venv\Scripts\Activate.ps1`
- **Windows (cmd):** `.\.venv\Scripts\activate.bat`
- **Linux / macOS:** `source .venv/bin/activate`

```text
pip install -r requirements.txt
```

## Run

```text
python main.py
```

## Self-check (non-GUI)

```text
python tests/test_pdf_unlock.py
python tests/test_hard_pdf_unlock.py
```

## Exit codes

| Code | Meaning |
|------|--------|
| 0 | Unlocked file written successfully |
| 1 | Closed without a successful unlock |
| 2 | Wrong open password after 5 attempts |
| 3 | Error while processing PDF |
| 4 | Error while writing the output file |

Use only on PDFs you own or are allowed to modify.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) for setup, tests, and guidelines.

## License

This project is licensed under the [MIT License](LICENSE). Replace the copyright line in `LICENSE` with your name or organization if you publish it.
