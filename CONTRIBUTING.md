# Contributing

Thanks for helping improve this project.

## Before you start

Use this tool only on PDFs you are allowed to read and modify. Do not use it to bypass restrictions on documents you do not own or are not authorized to handle.

## Development setup

- **Python 3.13** (see `README.md` for venv and `pip install -r requirements.txt`).

## Checks before a pull request

From the repository root, with dependencies installed:

```text
python tests/test_pdf_unlock.py
python tests/test_hard_pdf_unlock.py
```

Both should print `OK`.

## Code style

Match the existing modules: naming, typing, and structure. Keep changes focused on one concern per pull request when possible.

## Reporting issues

Open a GitHub issue with steps to reproduce, expected vs actual behavior, and your OS/Python version if relevant.

## License

By contributing, you agree your contributions are licensed under the same [MIT License](LICENSE) as the project.
