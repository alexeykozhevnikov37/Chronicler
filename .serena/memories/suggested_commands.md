# Commands (Windows; shell is PowerShell/Git Bash)
- Setup: `python -m venv .venv; .venv\\Scripts\\activate; pip install -e ".[dev]"`
- Run app: `chronicler` or `python -m chronicler` (needs `ANTHROPIC_API_KEY`; PowerShell: `$env:ANTHROPIC_API_KEY="..."`).
- Tests: `python -m pytest tests -q`. Full suite takes ~17 min; UI tests run offscreen. Prefer running only the touched test files (`python -m pytest tests/test_x.py -q`) while iterating, and `-n auto` (xdist) for the full run.
- Git Bash accepts POSIX syntax; PowerShell 5.1 has no `&&`.
